
import sys
import os
import io
import asyncio
from contextlib import asynccontextmanager

# Patch SSL certs BEFORE any network library imports.
# Fixes "certificate verify failed" on Windows for Supabase, Redis, HuggingFace.
try:
    import ssl
    import certifi
    os.environ.setdefault("SSL_CERT_FILE", certifi.where())
    os.environ.setdefault("REQUESTS_CA_BUNDLE", certifi.where())
    # Global SSL patch — makes httpx, requests, and aiohttp all trust certifi's CA bundle
    _orig_ctx = ssl.create_default_context
    def _patched_ctx(*args, **kwargs):
        if not args and "cafile" not in kwargs:
            kwargs["cafile"] = certifi.where()
        return _orig_ctx(*args, **kwargs)
    ssl.create_default_context = _patched_ctx
except ImportError:
    pass

# Force UTF-8 for Windows console
if sys.platform == 'win32':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Header, Depends, BackgroundTasks, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import List, Optional, Dict, Any
import base64
import logging
import uuid
import time as _time_module
from prometheus_client import generate_latest, CONTENT_TYPE_LATEST

logger = logging.getLogger("resonance_server")

# Add parent directory to path to import resoencoder
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from resoencoder.core.engine import create_resonance_engine, ResonanceEngine
from resoencoder.core.redis_cache import RedisCache
from resoencoder.agents.student_agent import StudentAgent
from resoencoder.core.content_refiner import RegexContentRefiner
import json

# Global Engine & Redis Instances
engine: Optional[ResonanceEngine] = None
redis_cache = RedisCache()

# Singleton StudentAgent — shared across the process
student_agent = StudentAgent()
_agent_loop_task: Optional[asyncio.Task] = None

# Singleton MasteryManager — shared across the process
from resoencoder.core.mastery_manager import MasteryManager
mastery_manager = MasteryManager()

@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Life-span event handler to load the heavy ML models and connect Redis on startup.
    """
    global engine, redis_cache
    print("🚀 Initializing Resonance Engine (Web Backend)...")
    try:
        await redis_cache.connect()
    except Exception as r_err:
        print(f"⚠️ Redis connection failed ({r_err}) — falling back to offline cache mode.")
        
    engine = create_resonance_engine()
    await engine.initialize()
    # ── Restore persisted graph state ─────────────────────────────────────────
    graph_save_dir = engine.graph.config.save_dir
    try:
        loaded = engine.load(graph_save_dir)
        if loaded:
            print(f"📂 Graph state restored from '{graph_save_dir}' ({len(engine.graph.embeddings)} nodes)")
        else:
            print(f"⚠️  No saved graph found at '{graph_save_dir}' — starting fresh.")
    except Exception as load_err:
        print(f"⚠️  Graph load failed ({load_err}) — starting with empty graph.")
    # ─────────────────────────────────────────────────────────────────────────
    # ── Start StudentAgent background command consumer ────────────────────────
    global _agent_loop_task
    if redis_cache.available:
        _agent_loop_task = asyncio.create_task(student_agent.run_loop(redis_cache))
        print("🤖 StudentAgent background loop started (consuming teacher:commands from Redis)")
    else:
        print("⚠️  Redis unavailable — StudentAgent loop NOT started (commands will execute synchronously)")
    # ─────────────────────────────────────────────────────────────────────────
    print("✨ Engine Ready — 768d Nomic Embedding Active")
    yield
    print("🛑 Shutting down Resonance Engine...")
    # ── Cancel StudentAgent loop ──────────────────────────────────────────────
    if _agent_loop_task and not _agent_loop_task.done():
        _agent_loop_task.cancel()
        try:
            await _agent_loop_task
        except asyncio.CancelledError:
            pass
        print("🤖 StudentAgent background loop stopped.")
    # ─────────────────────────────────────────────────────────────────────────
    try:
        await redis_cache.close()
    except Exception as r_close_err:
        print(f"⚠️ Redis close failed ({r_close_err})")
    engine = None

app = FastAPI(
    title="Resonance Engine API",
    description="API for the Cognitive Resonance Engine",
    version="2.0.0",
    lifespan=lifespan
)

# Mount the new Agent Loop routers
from resoencoder.server.api import teacher, student
app.include_router(teacher.router)
app.include_router(student.router)

# --- JULES AUTH ---
JULES_API_KEY = os.getenv("JULES_API_KEY", "")

async def verify_jules_token(x_jules_token: Optional[str] = Header(None)):
    """Security dependency for system-level operations."""
    if not JULES_API_KEY:
        return # Skip if not configured in environment
    if x_jules_token != JULES_API_KEY:
        raise HTTPException(status_code=403, detail="Invalid Resonance Authentication")

# CORS Configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# =============================================================================
# Request/Response Models
# =============================================================================

class ContentResponse(BaseModel):
    id: int
    message: str
    node_data: Dict[str, Any]

class IngestRequest(BaseModel):
    text: str
    content_type: str = "theory"
    title: str = ""
    subject: str = ""  # e.g. "anatomy", "python", "physics" — isolates cross-domain edges

class MasteryUpdateRequest(BaseModel):
    student_id: str
    node_id: str
    score: float

class ChatRequest(BaseModel):
    message: str
    user_id: Optional[str] = None
    room_id: Optional[str] = None
    node_ids: Optional[str] = None

class RoomCreateRequest(BaseModel):
    name: str
    description: str = ""
    teacher_id: str = "default-teacher"

class RoomJoinRequest(BaseModel):
    invite_code: str
    student_id: str = "anonymous"

class EdgeRequest(BaseModel):
    source: int
    target: int
    weight: float = 0.5

class FeedbackRequest(BaseModel):
    content_type: str  # 'quiz' or 'exercise'
    node_id: int
    rating: int  # 1 (thumbs up) or -1 (thumbs down)
    user_id: str = "anonymous"
    comment: str = ""

class GraphPublishRequest(BaseModel):
    node_ids: List[int]
    room_id: str

class StageCommitRequest(BaseModel):
    stage_ids: List[str]
    room_id: Optional[str] = None

class ContentRefineRequest(BaseModel):
    mode: str                       # "quiz" | "exercises"
    instruction: str                # teacher's edit, e.g. "remove question 3"
    content: Dict[str, Any]         # current generated quiz/exercise JSON

# =============================================================================
# In-Memory Stores (dev mode — production should use Supabase)
# =============================================================================

_rooms: Dict[str, Dict[str, Any]] = {}
ROOMS_FILE = ".rooms_persist.json"

def _save_rooms():
    """Persist rooms (classes, invite codes, enrolments) so they survive restarts."""
    try:
        with open(ROOMS_FILE, "w", encoding="utf-8") as f:
            json.dump(_rooms, f)
    except Exception as e:
        logger.error(f"Failed to save rooms: {e}")

def _load_rooms():
    global _rooms
    if os.path.exists(ROOMS_FILE):
        try:
            with open(ROOMS_FILE, "r", encoding="utf-8") as f:
                _rooms = json.load(f)
        except Exception:
            _rooms = {}

_load_rooms()

_feedback_store: List[Dict[str, Any]] = []
_progress_history: Dict[str, List[Dict[str, Any]]] = {}  # student_id -> [{timestamp, node_id, score}]

# Staging store: files uploaded but NOT yet ingested into the graph.
# Teacher reviews staged files, selects which ones, then commits to build the graph.
# stage_id -> { stage_id, filename, content_type, room_id, text, section_count, section_titles, staged_at }
_staged_files: Dict[str, Dict[str, Any]] = {}
STAGING_FILE = ".staged_files_persist.json"

def _save_staged():
    try:
        with open(STAGING_FILE, "w", encoding="utf-8") as f:
            json.dump(_staged_files, f)
    except Exception as e:
        logger.error(f"Failed to save staged files: {e}")

def _load_staged():
    global _staged_files
    if os.path.exists(STAGING_FILE):
        try:
            with open(STAGING_FILE, "r", encoding="utf-8") as f:
                _staged_files = json.load(f)
        except Exception:
            _staged_files = {}

_load_staged()

# =============================================================================
# Health & Status
# =============================================================================

@app.get("/favicon.ico", include_in_schema=False)
async def favicon():
    return Response(status_code=204)

@app.get("/")
async def root():
    """Health check with engine status and graph stats."""
    import time
    t0 = time.monotonic()
    if engine is None:
        return {"status": "online", "engine": "inactive", "nodes": 0, "edges": 0, "latency_ms": 0}

    G = engine.graph.graph
    latency_ms = round((time.monotonic() - t0) * 1000, 2)
    return {
        "status": "online",
        "engine": "active",
        "model": engine.text_model_name,
        "embedding_dim": engine.encoder.embedding_dim,
        "nodes": G.number_of_nodes(),
        "edges": G.number_of_edges(),
        "band_anchors": engine.band_anchors is not None,
        "latency_ms": latency_ms,
    }

# =============================================================================
# Mastery & Progress Tracking
# =============================================================================

# =============================================================================
# OCR Budget Tracking
# =============================================================================

_ocr_usage = {"pages_this_hour": 0, "hour_start": 0.0}
MAX_OCR_PAGES_PER_HOUR = int(os.getenv("MAX_OCR_PAGES_PER_HOUR", "20"))

# =============================================================================
# Content Ingestion
# =============================================================================

async def _ocr_pdf_with_vision(content_bytes: bytes) -> str:
    """Use LLM Vision to OCR a PDF that has no extractable text."""
    try:
        import pypdfium2
        from PIL import Image
        import time as _time
        
        # Budget enforcement
        now = _time.time()
        if now - _ocr_usage["hour_start"] > 3600:
            _ocr_usage["pages_this_hour"] = 0
            _ocr_usage["hour_start"] = now
        
        pdf = pypdfium2.PdfDocument(content_bytes)
        num_pages = min(len(pdf), 5)
        
        remaining_budget = MAX_OCR_PAGES_PER_HOUR - _ocr_usage["pages_this_hour"]
        if remaining_budget <= 0:
            logger.warning(f"OCR budget exhausted ({MAX_OCR_PAGES_PER_HOUR} pages/hour). Skipping vision OCR.")
            return ""
        
        # Clamp to remaining budget
        num_pages = min(num_pages, remaining_budget)
        logger.info(f"Vision OCR: processing {num_pages} pages (budget: {remaining_budget} remaining)")
        _ocr_usage["pages_this_hour"] += num_pages
        
        import asyncio
        
        # Safety check for engine initialization
        if not engine:
            logger.error("OCR Failed: Resonance Engine not initialized.")
            return ""

        # Use the active provider from the generator
        provider_name = engine.generator._primary_provider
        provider = engine.generator._providers.get(provider_name)
        
        if not provider:
            logger.error(f"OCR Failed: No provider found for {provider_name}")
            return ""
            
        async def _process_page(i: int) -> str:
            try:
                page = pdf[i]
                bitmap = page.render(scale=2) # 2x scale for better OCR
                pil_image = bitmap.to_pil()
                
                # Convert to base64 JPEG
                img_byte_arr = io.BytesIO()
                pil_image.save(img_byte_arr, format='JPEG', quality=85)
                base64_image = base64.b64encode(img_byte_arr.getvalue()).decode('utf-8')
                
                # Send to LLM
                prompt = "Please transcribe the educational content in this image. Focus on capturing all technical definitions, formulas, and pedagogical structure. Return only the transcribed text."
                
                # Construct multimodal message
                messages = [
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "image",
                                "source": {
                                    "type": "base64",
                                    "media_type": "image/jpeg",
                                    "data": base64_image
                                }
                            },
                            {
                                "type": "text",
                                "text": prompt
                            }
                        ]
                    }
                ]
                response = await provider.generate(messages)
                return response.get('content', '')
            except Exception as e:
                logger.error(f"OCR failed for page {i}: {e}")
                return ""

        # Process all pages concurrently to speed up OCR by ~5x
        tasks = [_process_page(i) for i in range(num_pages)]
        transcriptions = await asyncio.gather(*tasks)
            
        return "\n\n--- Page Break ---\n\n".join([t for t in transcriptions if t])
    except Exception as e:
        logger.error(f"Vision OCR failed: {e}")
        return ""

async def _extract_text_from_file(filename: str, content_bytes: bytes) -> str:
    """Extract text from PDF, DOCX, PPTX, or plain text files with OCR fallback."""
    ext = os.path.splitext(filename)[1].lower()
    
    if ext == ".pdf":
        try:
            from pypdf import PdfReader
            reader = PdfReader(io.BytesIO(content_bytes))
            pages = []
            for page in reader.pages:
                text = page.extract_text()
                if text:
                    pages.append(text.strip())
            
            full_text = "\n\n".join(pages)
            
            # OCR Fallback for image-based PDFs
            if len(full_text.strip()) < 50:
                logger.info(f"PDF '{filename}' appears to be image-based. Falling back to Vision OCR...")
                full_text = await _ocr_pdf_with_vision(content_bytes)
                
            return full_text
        except Exception as e:
            raise ValueError(f"Failed to parse PDF: {e}")
    
    elif ext == ".docx":
        try:
            from docx import Document
            doc = Document(io.BytesIO(content_bytes))
            return "\n\n".join(p.text for p in doc.paragraphs if p.text.strip())
        except Exception as e:
            raise ValueError(f"Failed to parse DOCX: {e}")
    
    elif ext == ".pptx":
        try:
            from pptx import Presentation
            prs = Presentation(io.BytesIO(content_bytes))
            slides_text = []
            for slide in prs.slides:
                slide_parts = []
                for shape in slide.shapes:
                    if hasattr(shape, "text") and shape.text.strip():
                        slide_parts.append(shape.text.strip())
                if slide_parts:
                    slides_text.append("\n".join(slide_parts))
            return "\n\n---\n\n".join(slides_text)
        except Exception as e:
            raise ValueError(f"Failed to parse PPTX: {e}")
    
    elif ext in (".txt", ".md", ".csv", ".json", ".py", ".r", ".tex"):
        # Plain text files — try UTF-8 first, fallback to latin-1
        try:
            return content_bytes.decode("utf-8")
        except UnicodeDecodeError:
            return content_bytes.decode("latin-1")
    
    else:
        # Unknown format — try as plain text
        try:
            return content_bytes.decode("utf-8")
        except UnicodeDecodeError:
            try:
                return content_bytes.decode("latin-1")
            except:
                logger.warning(f"Could not decode file {filename} with extension {ext}. Ingesting as binary (empty text).")
                return ""


@app.post("/upload", response_model=ContentResponse)
async def upload_content(
    file: UploadFile = File(...),
    content_type: str = "theory",
    room_id: Optional[str] = None,
    background_tasks: BackgroundTasks = BackgroundTasks(),
):
    """Upload a file (PDF, DOCX, PPTX, TXT) and ingest it into the graph.

    Upgraded pipeline (Phase-3):
      1. Extract full text from the file (with Vision-OCR fallback for image PDFs).
      2. Split text into labelled sections using parse_sections_from_text.
      3. Ingest EACH section as an independent node into engine.graph + engine.vector_db
         so the Neural-Map shows fine-grained structure instead of one flat blob.
      4. Tag all new nodes to room_id if provided.
      5. Persist graph state in a BackgroundTask (non-blocking).

    Returns the id of the FIRST ingested node (for API compat) plus a section_count.
    """
    if not engine:
        raise HTTPException(status_code=503, detail="Engine not initialized")

    try:
        content_bytes = await file.read()
        filename = file.filename or "unknown_file"
        text_content = await _extract_text_from_file(filename, content_bytes)

        if not text_content or len(text_content.strip()) < 50:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"File '{filename}' contains too little extractable text "
                    f"({len(text_content.strip())} chars). Minimum 50 chars required."
                ),
            )

        # ── Section-based parsing ──────────────────────────────────────────────
        # Import the pure, standalone parser utility (no Celery/Neo4j dependencies).
        from resoencoder.utils.document_parser import parse_sections_from_text

        sections = parse_sections_from_text(text_content)
        logger.info(
            f"upload_content: '{filename}' split into {len(sections)} sections."
        )

        # ── Ingest every section as its own node (offloaded to thread pool) ─────
        # process_educational_content() is CPU-bound + blocking — must not run
        # on the asyncio event loop or it freezes all other requests.
        def _ingest_sections() -> List[int]:
            ids: List[int] = []
            for sec in sections:
                sec_text = f"{sec['title']}\n\n{sec['body']}"
                sec_meta = {
                    "filename": filename,
                    "content_type": content_type,
                    "node_type": "section",
                    "section_title": sec["title"],
                    "source_type": sec.get("source_type", "text"),
                }
                result = engine.process_educational_content(
                    content=sec_text,
                    content_type=content_type,
                    metadata=sec_meta,
                )
                if result.get("success"):
                    ids.append(result["node_id"])
                else:
                    logger.warning(
                        f"Section '{sec['title']}' ingestion failed: {result.get('error')}"
                    )
            return ids

        node_ids: List[int] = await asyncio.to_thread(_ingest_sections)

        if not node_ids:
            raise HTTPException(
                status_code=500,
                detail="All sections failed to ingest. Check server logs.",
            )

        first_node_id = node_ids[0]

        # ── Room tagging (all ingested nodes) ──────────────────────────────────
        if room_id:
            try:
                engine.tag_nodes([str(nid) for nid in node_ids], room_id)
                logger.info(
                    f"{len(node_ids)} nodes from '{filename}' tagged to room {room_id}"
                )
            except Exception as tag_err:
                logger.warning(
                    f"Room tagging failed for '{filename}': {tag_err}"
                )

        # ── Persist graph in a background task (non-blocking) ──────────────────
        def _save_graph() -> None:
            try:
                engine.save(engine.graph.config.save_dir)
                logger.info(
                    f"Graph saved after ingesting {len(node_ids)} nodes from '{filename}'"
                )
            except Exception as save_err:
                logger.warning(f"Graph auto-save failed: {save_err}")

        background_tasks.add_task(_save_graph)

        return {
            "id": first_node_id,
            "message": (
                f"'{filename}' ingested as {len(node_ids)} section nodes "
                f"({len(text_content)} chars extracted)"
            ),
            "node_data": {
                "type": content_type,
                "filename": filename,
                "chars_extracted": len(text_content),
                "sections_ingested": len(node_ids),
                "node_ids": node_ids,
                "room_id": room_id,
            },
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"upload_content failed for '{getattr(file, 'filename', '?')}': {e}")
        raise HTTPException(status_code=500, detail=str(e))


# =============================================================================
# File Staging — upload without ingesting; teacher selects then commits to graph
# =============================================================================

@app.post("/upload/stage")
async def stage_upload(
    file: UploadFile = File(...),
    content_type: str = Form("theory"),
    room_id: Optional[str] = Form(None),
):
    """Stage a file: extract & preview its sections WITHOUT building the graph.

    The teacher reviews staged files, selects which ones to keep, then calls
    /stage/commit to actually ingest the selected files into the graph.
    """
    try:
        content_bytes = await file.read()
        filename = file.filename or "unknown_file"
        text_content = await _extract_text_from_file(filename, content_bytes)

        if not text_content or len(text_content.strip()) < 50:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"File '{filename}' contains too little extractable text "
                    f"({len(text_content.strip())} chars). Minimum 50 chars required."
                ),
            )

        from resoencoder.utils.document_parser import parse_sections_from_text
        sections = parse_sections_from_text(text_content)

        stage_id = str(uuid.uuid4())[:12]
        _staged_files[stage_id] = {
            "stage_id": stage_id,
            "filename": filename,
            "content_type": content_type,
            "room_id": room_id,
            "text": text_content,
            "section_count": len(sections),
            "section_titles": [s.get("title", f"Section {i+1}") for i, s in enumerate(sections)],
            "chars": len(text_content),
            "staged_at": _time_module.time(),
        }
        _save_staged()

        return {
            "stage_id": stage_id,
            "filename": filename,
            "section_count": len(sections),
            "section_titles": _staged_files[stage_id]["section_titles"],
            "chars": len(text_content),
            "status": "staged",
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"stage_upload failed for '{getattr(file, 'filename', '?')}': {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/stage")
async def list_staged(room_id: Optional[str] = None):
    """List staged (not-yet-committed) files, optionally filtered by room."""
    items = []
    for sid, data in _staged_files.items():
        if room_id and data.get("room_id") != room_id:
            continue
        # Don't ship the full text in the list view
        items.append({
            "stage_id": sid,
            "filename": data["filename"],
            "content_type": data["content_type"],
            "room_id": data.get("room_id"),
            "section_count": data["section_count"],
            "section_titles": data["section_titles"],
            "chars": data["chars"],
            "staged_at": data["staged_at"],
        })
    items.sort(key=lambda x: x["staged_at"], reverse=True)
    return {"staged": items}


@app.delete("/stage/{stage_id}")
async def discard_staged(stage_id: str):
    """Discard a staged file without ingesting it."""
    if stage_id in _staged_files:
        removed = _staged_files.pop(stage_id)
        _save_staged()
        return {"status": "discarded", "stage_id": stage_id, "filename": removed["filename"]}
    raise HTTPException(status_code=404, detail="Staged file not found")


@app.post("/stage/commit")
async def commit_staged(
    request: StageCommitRequest,
    background_tasks: BackgroundTasks = BackgroundTasks(),
):
    """Ingest selected staged files into the graph, then remove them from staging."""
    if not engine:
        raise HTTPException(status_code=503, detail="Engine not initialized")

    valid = [sid for sid in request.stage_ids if sid in _staged_files]
    if not valid:
        raise HTTPException(status_code=400, detail="No valid staged files in selection")

    from resoencoder.utils.document_parser import parse_sections_from_text

    def _ingest_staged() -> Dict[str, Any]:
        all_node_ids: List[int] = []
        per_file: List[Dict[str, Any]] = []
        for sid in valid:
            staged = _staged_files[sid]
            sections = parse_sections_from_text(staged["text"])
            file_node_ids: List[int] = []
            for sec in sections:
                sec_text = f"{sec['title']}\n\n{sec['body']}"
                sec_meta = {
                    "filename": staged["filename"],
                    "content_type": staged["content_type"],
                    "node_type": "section",
                    "section_title": sec["title"],
                    "source_type": sec.get("source_type", "text"),
                }
                result = engine.process_educational_content(
                    content=sec_text,
                    content_type=staged["content_type"],
                    metadata=sec_meta,
                )
                if result.get("success"):
                    file_node_ids.append(result["node_id"])
            all_node_ids.extend(file_node_ids)
            per_file.append({"filename": staged["filename"], "node_ids": file_node_ids})

            # Tag to room if this staged file (or the request) specifies one
            target_room = request.room_id or staged.get("room_id")
            if target_room and file_node_ids:
                try:
                    engine.tag_nodes([str(nid) for nid in file_node_ids], target_room)
                except Exception as tag_err:
                    logger.warning(f"Room tagging failed for '{staged['filename']}': {tag_err}")

        return {"all_node_ids": all_node_ids, "per_file": per_file}

    result = await asyncio.to_thread(_ingest_staged)

    # Remove committed files from staging
    for sid in valid:
        _staged_files.pop(sid, None)
    _save_staged()

    def _save_graph() -> None:
        try:
            engine.save(engine.graph.config.save_dir)
        except Exception as save_err:
            logger.warning(f"Graph auto-save failed after commit: {save_err}")
    background_tasks.add_task(_save_graph)

    return {
        "status": "committed",
        "committed_count": len(valid),
        "total_nodes_created": len(result["all_node_ids"]),
        "node_ids": result["all_node_ids"],
        "per_file": result["per_file"],
    }


@app.post("/ingest", dependencies=[Depends(verify_jules_token)])
async def ingest_text(
    request: IngestRequest,
    background_tasks: BackgroundTasks = BackgroundTasks(),
):
    """
    Ingest raw text content into the graph (no file upload needed).
    This is what the Teacher Dashboard uses for pasting content directly.
    Splits pasted text into fine-grained sections (Phase 3 upgrade).
    """
    if not engine:
        raise HTTPException(status_code=503, detail="Engine not initialized")
    
    try:
        # ── Section-based parsing ──────────────────────────────────────────────
        from resoencoder.utils.document_parser import parse_sections_from_text
        sections = parse_sections_from_text(request.text)
        logger.info(f"ingest_text: Pasted text split into {len(sections)} sections.")
        
        node_ids: List[int] = []
        for sec in sections:
            sec_text = f"{sec['title']}\n\n{sec['body']}"
            sec_title = sec["title"]
            if sec_title == "Introduction" and request.title:
                sec_title = request.title
                
            sec_meta = {
                "title": sec_title,
                "content_type": request.content_type,
                "node_type": "section",
                "section_title": sec["title"],
                "source_type": sec.get("source_type", "text"),
                "subject": request.subject.lower().strip() if request.subject else "",
            }
            result = engine.process_educational_content(
                content=sec_text,
                content_type=request.content_type,
                metadata=sec_meta,
            )
            if result.get("success"):
                node_ids.append(result["node_id"])
            else:
                logger.warning(f"Section '{sec['title']}' ingestion failed: {result.get('error')}")
                
        if not node_ids:
            raise HTTPException(
                status_code=500,
                detail="Failed to ingest any section from the provided text.",
            )
            
        first_node_id = node_ids[0]
        
        # ── Persist graph in a background task (non-blocking) ──────────────────
        def _save_graph() -> None:
            try:
                engine.save(engine.graph.config.save_dir)
                logger.info(f"Graph saved after ingesting {len(node_ids)} nodes from pasted text")
            except Exception as save_err:
                logger.warning(f"Graph auto-save failed: {save_err}")
                
        background_tasks.add_task(_save_graph)
        
        return {
            "success": True,
            "node_id": first_node_id,
            "message": f"Content ingested as {len(node_ids)} sections",
            "title": request.title or f"Node {first_node_id}"
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"ingest_text failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# =============================================================================
# Graph & Visualization
# =============================================================================

@app.get("/graph")
async def get_graph(room_id: Optional[str] = None, node_ids: Optional[str] = None):
    """
    Return the graph structure.
    If room_id is provided, filters for nodes shared with that room.
    If node_ids is provided (comma-separated), filters for those specific nodes.
    """
    if not engine:
        raise HTTPException(status_code=503, detail="Engine not initialized")
    
    G = engine.graph.graph
    
    nodes = []
    links = []
    
    # Track which nodes we're including to filter links
    included_nodes = set()
    
    for node_id in G.nodes():
        node_attr = G.nodes[node_id]
        metadata = node_attr.get('metadata', {})
        
        # Filtering: room_id is always the scope fence; node_ids further narrows within it.
        if room_id:
            allowed_rooms = [r.strip() for r in room_id.split(',')]
            shared_rooms = metadata.get('rooms', [])
            if not any(r in shared_rooms for r in allowed_rooms):
                continue
        if node_ids:
            allowed_ids = [n.strip() for n in node_ids.split(',')]
            if str(node_id) not in allowed_ids:
                continue
        
        content_type = node_attr.get('type', 'theory')
        group_map = {'theory': 1, 'exercise': 2, 'code': 3, 'example': 4, 'visual': 5}
        group = group_map.get(content_type, 1)

        band = metadata.get('resonance_band', 'unknown')

        # Pull primary_concept and confidence from the graph's parallel lists so the
        # frontend Lumina spectrum colours (nodeColor / nodeVal) work correctly.
        # Both lists are guaranteed to be populated by ResonanceGraph.add_nodes_batch.
        primary_concept = band  # sensible default
        confidence = 0.5
        g_obj = engine.graph  # ResonanceGraph instance
        nid = int(node_id)
        if hasattr(g_obj, 'primary_concepts') and nid < len(g_obj.primary_concepts):
            pc = g_obj.primary_concepts[nid]
            if pc:
                primary_concept = pc
        if hasattr(g_obj, 'confidences') and nid < len(g_obj.confidences):
            confidence = float(g_obj.confidences[nid])

        nodes.append({
            "id": nid,
            "type": content_type,
            "group": group,
            # val drives the sphere size — scale by confidence so high-quality
            # nodes appear larger in the 3-D field
            "val": max(5, confidence * 20),
            "label": metadata.get('section_title',
                     metadata.get('title',
                     metadata.get('filename', f"Node {nid}"))),
            "band": band,
            # These two fields are consumed directly by ResonanceField.tsx
            "primary_concept": primary_concept,
            "confidence": confidence,
        })
        included_nodes.add(node_id)
        
    for u, v, data in G.edges(data=True):
        if u in included_nodes and v in included_nodes:
            links.append({
                "source": int(u),
                "target": int(v),
                "value": float(data.get('weight', 0.5))
            })
    
    return {"nodes": nodes, "links": links}

@app.post("/graph/publish")
async def publish_to_room(request: GraphPublishRequest):
    """Tag specific nodes for a specific room."""
    if not engine:
        raise HTTPException(status_code=503, detail="Engine not initialized")
    
    try:
        # Convert int IDs to strings for the engine
        str_node_ids = [str(nid) for nid in request.node_ids]
        success = engine.tag_nodes(str_node_ids, request.room_id)
        
        if success:
            # Persist the change
            engine.save(engine.graph.config.save_dir)
            return {"status": "success", "message": f"Nodes {request.node_ids} shared with room {request.room_id}"}
        else:
            raise HTTPException(status_code=400, detail="Failed to tag nodes. Some nodes may not exist.")
            
    except Exception as e:
        logger.error(f"Publish failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/admin/reset", dependencies=[Depends(verify_jules_token)])
async def admin_reset(wipe_rooms: bool = False):
    """Wipe the graph (in-memory + persisted + vector DB) for a clean re-ingest.

    Clears staged files always. Rooms are preserved unless wipe_rooms=true.
    Protected by the Jules token so it can't be triggered casually.
    """
    if not engine:
        raise HTTPException(status_code=503, detail="Engine not initialized")

    import shutil
    from pathlib import Path as _Path

    # 1) In-memory graph
    try:
        engine.graph.reset()
    except Exception as e:
        logger.warning(f"Graph reset failed: {e}")

    # 2) Vector DB table
    try:
        await engine.vector_db.drop_table(engine.vector_db.table_name)
    except Exception as e:
        logger.warning(f"Vector DB drop failed (continuing): {e}")

    # 3) Persisted graph state on disk (so a restart doesn't reload stale nodes)
    for sub in ("active", "backup", "tmp_save"):
        d = _Path(engine.graph.config.save_dir) / sub
        if d.exists():
            shutil.rmtree(d, ignore_errors=True)

    # 4) Staged files (always) + rooms (only if explicitly requested)
    global _staged_files
    _staged_files = {}
    _save_staged()
    if wipe_rooms:
        global _rooms
        _rooms = {}
        _save_rooms()

    return {"status": "reset", "nodes": len(engine.graph.embeddings),
            "rooms_wiped": wipe_rooms}


@app.get("/assets")
async def get_assets(room_id: Optional[str] = None):
    """
    Return the list of uploaded file assets for a given room.
    Assets are graph nodes that have a 'filename' in their metadata
    and are tagged to the specified room_id.
    If no room_id is given, returns all nodes that have a filename.
    """
    if not engine:
        return {"assets": []}

    G = engine.graph.graph
    assets = []

    for node_id in G.nodes():
        node_attr = G.nodes[node_id]
        metadata = node_attr.get('metadata', {})
        filename = metadata.get('filename')

        if not filename:
            continue  # Not an uploaded file asset — skip

        if room_id:
            shared_rooms = metadata.get('rooms', [])
            allowed_rooms = [r.strip() for r in room_id.split(',')]
            if not any(r in shared_rooms for r in allowed_rooms):
                continue

        assets.append({
            "id": int(node_id),
            "filename": filename,
            "type": node_attr.get('type', 'theory'),
            "band": metadata.get('resonance_band', 'unknown'),
        })

    return {"assets": assets, "room_id": room_id, "count": len(assets)}



@app.get("/stats")
async def get_stats():
    """Return high-level engine statistics."""
    if not engine:
        return {"nodes": 0, "edges": 0, "status": "offline"}
    
    try:
        stats = engine.graph.stats()
        return {
            "nodes": stats["nodes"],
            "edges": stats["edges"],
            "avg_degree": stats["avg_degree"],
            "status": "active"
        }
    except Exception as e:
        logger.error(f"Stats retrieval failed: {e}")
        return {"nodes": 0, "edges": 0, "status": "error"}

# Persistent broadcast & published content stores
BROADCAST_FILE = ".broadcasts_persist.json"
PUBLISHED_CONTENT_FILE = ".published_content_persist.json"
_broadcast_store: List[Dict[str, Any]] = []
_published_content_store: Dict[str, Dict[str, Any]] = {} # room_id -> {quiz, exercise}

def _load_persistence():
    global _broadcast_store, _published_content_store
    if os.path.exists(BROADCAST_FILE):
        try:
            with open(BROADCAST_FILE, "r") as f:
                _broadcast_store = json.load(f)
        except: _broadcast_store = []
    if os.path.exists(PUBLISHED_CONTENT_FILE):
        try:
            with open(PUBLISHED_CONTENT_FILE, "r") as f:
                _published_content_store = json.load(f)
        except: _published_content_store = {}

def _save_broadcasts():
    try:
        with open(BROADCAST_FILE, "w") as f:
            json.dump(_broadcast_store, f)
    except Exception as e:
        logger.error(f"Failed to save broadcasts: {e}")

def _save_published_content():
    try:
        with open(PUBLISHED_CONTENT_FILE, "w") as f:
            json.dump(_published_content_store, f)
    except Exception as e:
        logger.error(f"Failed to save published content: {e}")

_load_persistence()

# =============================================================================
# Monitoring Endpoints (Silencing Frontend 404s)
# =============================================================================

@app.get("/api/webhooks/status")
async def webhooks_status():
    return {"status": "operational", "active_webhooks": 0, "engine_linked": engine is not None}

@app.get("/api/compliance/logs")
async def compliance_logs():
    return {"logs": [], "status": "compliant", "timestamp": os.getenv("DEPLOY_TS", "dev")}

@app.get("/api/fraud-alerts")
async def fraud_alerts():
    return {"alerts": [], "threat_level": "low", "last_sweep": "active"}

# =============================================================================
# Mastery & Broadcasts
# =============================================================================


@app.get("/broadcasts")
async def get_broadcasts(room_id: Optional[str] = None):
    """Get recent teacher broadcasts. Optionally filter by room."""
    if room_id:
        return [b for b in _broadcast_store if b.get('room_id') == room_id][-20:]
    return _broadcast_store[-10:]

@app.post("/broadcast")
async def post_broadcast(payload: Dict[str, Any]):
    """Store a teacher broadcast for student consumption."""
    _broadcast_store.append(payload)
    if len(_broadcast_store) > 100:
        _broadcast_store.pop(0)
    _save_broadcasts()
    return {"status": "stored", "total": len(_broadcast_store)}

@app.get("/published_content/{room_id}")
async def get_published_content(room_id: str):
    """Get content published by teacher for a specific room."""
    return _published_content_store.get(room_id, {"quiz": None, "exercise": None})

@app.post("/published_content/{room_id}")
async def post_published_content(room_id: str, payload: Dict[str, Any]):
    """Publish content (quizzes/exercises) to a room."""
    _published_content_store[room_id] = {
        "quiz": payload.get("quiz"),
        "exercise": payload.get("exercise"),
        "timestamp": payload.get("timestamp", 0)
    }
    _save_published_content()
    return {"status": "published", "room_id": room_id}

# =============================================================================
# Pedagogical Content Generation
# =============================================================================

def _parse_edge_ids(edge_ids: str) -> list[tuple]:
    """Parse 'source-target,source-target' into [(src, tgt), ...] integer pairs."""
    edges: list[tuple] = []
    for pair in edge_ids.split(','):
        pair = pair.strip()
        if '-' not in pair:
            continue
        try:
            s, t = pair.split('-', 1)
            edges.append((int(s.strip()), int(t.strip())))
        except ValueError:
            continue
    return edges


@app.get("/quiz/{node_id}")
async def get_quiz(node_id: str, num_questions: int = 5, node_ids: Optional[str] = None, edge_ids: Optional[str] = None):
    """Generate a quiz for content nodes OR relationships (edges).

    - node_ids="1,2,3"   → quiz about those concepts.
    - edge_ids="1-2,3-5" → quiz about the RELATIONSHIPS between connected concepts.
    edge_ids takes precedence when provided.
    """
    if not engine:
        raise HTTPException(status_code=503, detail="Engine not initialized")
    try:
        # Edge-based (relationship) generation takes precedence
        if edge_ids:
            edges = _parse_edge_ids(edge_ids)
            if not edges:
                return {"questions": [], "material_title": "No valid edges", "error": "No valid edge pairs provided"}
            return await engine.generate_quiz_from_edges(edges, num_questions=num_questions)

        target_ids: list[int] = []
        if node_ids:
            for nid in node_ids.split(','):
                try:
                    target_ids.append(int(nid.strip()))
                except ValueError:
                    pass  # skip non-integer IDs — graph nodes are always ints
        else:
            try:
                target_ids = [int(node_id)]
            except ValueError:
                raise HTTPException(status_code=400, detail=f"Invalid node_id '{node_id}': must be an integer")

        if not target_ids:
            return {"questions": [], "material_title": "No valid nodes", "error": "No valid integer node IDs provided"}

        quiz_data = await engine.generate_quiz(target_ids if len(target_ids) > 1 else target_ids[0], num_questions=num_questions)
        return quiz_data
    except Exception as e:
        # Graceful fallback: return empty quiz instead of 500
        print(f"Quiz generation failed for node {node_id}: {e}")
        return {
            "questions": [],
            "material_title": f"Node {node_id}",
            "error": str(e)
        }

@app.get("/qcm/{node_id}")
async def get_qcm(node_id: int):
    """Alias for quiz endpoint specifically for Multiple Choice Questions."""
    return await get_quiz(str(node_id), num_questions=5)

@app.get("/exercises/{node_id}")
async def get_exercises(node_id: str, num_exercises: int = 3, node_ids: Optional[str] = None, edge_ids: Optional[str] = None):
    """Generate exercises for content nodes OR relationships (edges).

    - node_ids="1,2,3"   → exercises about those concepts.
    - edge_ids="1-2,3-5" → exercises about the RELATIONSHIPS between concepts.
    edge_ids takes precedence when provided.
    """
    if not engine:
        raise HTTPException(status_code=503, detail="Engine not initialized")
    try:
        # Edge-based (relationship) generation takes precedence
        if edge_ids:
            edges = _parse_edge_ids(edge_ids)
            if not edges:
                return {"id": node_id, "exercises": [], "error": "No valid edge pairs provided"}
            exercises = await engine.generate_exercises_from_edges(edges, num_exercises=num_exercises)
            return {"id": node_id, "exercises": exercises, "mode": "relationship"}

        target_ids: list[int] = []
        if node_ids:
            for nid in node_ids.split(','):
                try:
                    target_ids.append(int(nid.strip()))
                except ValueError:
                    pass  # skip non-integer IDs — graph nodes are always ints
        else:
            try:
                target_ids = [int(node_id)]
            except ValueError:
                raise HTTPException(status_code=400, detail=f"Invalid node_id '{node_id}': must be an integer")

        if not target_ids:
            return {"id": node_id, "exercises": [], "error": "No valid integer node IDs provided"}

        exercises = await engine.generate_exercises(target_ids if len(target_ids) > 1 else target_ids[0], num_exercises=num_exercises)
        return {"id": node_id, "exercises": exercises}
    except Exception as e:
        print(f"Exercise generation failed for node {node_id}: {e}")
        return {"id": node_id, "exercises": [], "error": str(e)}

@app.get("/summary/{node_id}")
async def get_summary(node_id: str, num_sentences: int = 4, node_ids: Optional[str] = None):
    """Generate a study summary for one or more content nodes.

    - node_ids="1,2,3" → a section per concept plus a combined summary.
    Uses the LLM when reachable, and a content-grounded extractive fallback otherwise.
    """
    if not engine:
        raise HTTPException(status_code=503, detail="Engine not initialized")
    try:
        target_ids: list[int] = []
        if node_ids:
            for nid in node_ids.split(','):
                try:
                    target_ids.append(int(nid.strip()))
                except ValueError:
                    pass
        else:
            try:
                target_ids = [int(node_id)]
            except ValueError:
                raise HTTPException(status_code=400, detail=f"Invalid node_id '{node_id}': must be an integer")

        if not target_ids:
            return {"summaries": [], "combined": "", "error": "No valid integer node IDs provided"}

        sections = []
        for nid in target_ids:
            res = await engine.generate_summary(nid, num_sentences=num_sentences)
            sections.append({
                "node_id": nid,
                "title": res.get("title", f"Material {nid}"),
                "summary": res.get("summary", ""),
                "fallback": res.get("fallback", False),
            })
        combined = "\n\n".join(
            f"{s['title']}: {s['summary']}" for s in sections if s.get("summary")
        )
        return {"summaries": sections, "combined": combined}
    except HTTPException:
        raise
    except Exception as e:
        print(f"Summary generation failed for node {node_id}: {e}")
        return {"summaries": [], "combined": "", "error": str(e)}

@app.get("/insights/{node_id}")
async def get_node_insights(node_id: int):
    """Return detailed insights for a specific node (Resonance Analysis, Summary, etc.)."""
    if not engine:
        raise HTTPException(status_code=503, detail="Engine not initialized")
    
    try:
        # Use the engine's built-in insights method
        insights = engine.get_resonance_insights(node_id)
        
        if not insights.get('success'):
            return {
                "id": node_id,
                "label": f"Node {node_id}",
                "message": insights.get('error', "Could not retrieve insights.")
            }
        
        # Get material metadata
        material = engine.get_material(node_id)
        label = material.get('metadata', {}).get('filename',
                material.get('metadata', {}).get('title', f"Node {node_id}"))
        content_type = material.get('metadata', {}).get('content_type', 'theory')
        
        return {
            "id": node_id,
            "filename": label,
            "type": content_type,
            "analysis": insights.get('insights', {}),
            "summary": ""
        }
    except Exception as e:
        print(f"Error getting insights: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# =============================================================================
# Cognitive Band Classification
# =============================================================================

@app.post("/classify")
async def classify_text(request: Dict[str, str]):
    """Classify text into a cognitive band using zero-shot anchors."""
    if not engine:
        raise HTTPException(status_code=503, detail="Engine not initialized")
    
    text = request.get("text", "")
    if not text:
        raise HTTPException(status_code=400, detail="Text is required")
    
    try:
        result = engine.classify_band(text)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# =============================================================================
# Agentic Chat (Resonance Oracle)
# =============================================================================

@app.post("/chat")
async def chat(request: ChatRequest):
    """
    Agentic chat endpoint for pedagogical reasoning.
    engine.chat() is already async.
    """
    if not engine:
        raise HTTPException(status_code=503, detail="Engine not initialized")
    
    if not request.message:
        raise HTTPException(status_code=400, detail="Message is required")
        
    try:
        response = await engine.chat(request.message, student_id=request.user_id, room_id=request.room_id, node_ids=request.node_ids)
        return response
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# =============================================================================
# Content Refinement — FREE regex/keyword editor (no LLM API calls)
# =============================================================================

_content_refiner = RegexContentRefiner()

@app.post("/content/refine")
async def refine_content(request: ContentRefineRequest):
    """Apply a surgical, deterministic edit to generated quiz/exercise content.

    Uses the local regex refiner — ZERO LLM cost. The teacher's instruction
    (e.g. "remove question 3", "set question 2 answer to C") is parsed locally
    and applied in-place to the exact artifact. Returns the modified content
    plus an `applied` flag and a human-readable message.
    """
    mode = (request.mode or "").lower()
    if mode == "quiz":
        result = _content_refiner.refine_quiz(request.content, request.instruction)
    elif mode in ("exercise", "exercises"):
        result = _content_refiner.refine_exercises(request.content, request.instruction)
    else:
        raise HTTPException(status_code=400, detail="mode must be 'quiz' or 'exercises'")
    return result


# =============================================================================
# Quality Score Auditing & Prometheus Metrics
# =============================================================================

@app.get("/metrics")
def get_metrics():
    """Exposes standard Prometheus metrics generated by the prometheus-client."""
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)

@app.get("/graph/audit")
async def get_graph_audit():
    """Runs a quality audit on the active graph and returns the report."""
    if not engine:
        raise HTTPException(status_code=503, detail="Engine not initialized")
    try:
        report = engine.run_quality_audit()
        return report
    except Exception as e:
        logger.error(f"Failed to run graph audit: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/graph/audit")
async def post_graph_audit():
    """Runs a quality audit on the active graph and returns the report (POST wrapper)."""
    return await get_graph_audit()

# =============================================================================
# Student Mastery & Roadmap
# =============================================================================
# NOTE: The POST /mastery/update endpoint is defined below (with progress tracking).

@app.get("/mastery/{student_id}")
async def get_mastery(student_id: str):
    """Fetch all mastered concepts for a student to build a visual roadmap."""
    if not engine:
        raise HTTPException(status_code=503, detail="Engine not initialized")
    
    try:
        # Use the mastery manager from engine
        result = engine.mastery.get_student_roadmap(student_id)
        return result if result else {}
    except Exception as e:
        logger.error(f"Mastery lookup failed for {student_id}: {e}")
        return {}

@app.get("/roadmap/{student_id}")
async def get_roadmap(student_id: str):
    """Fetch a personalized learning roadmap for a student. engine.get_student_roadmap() is async."""
    if not engine:
        raise HTTPException(status_code=503, detail="Engine not initialized")
        
    try:
        response = await engine.get_student_roadmap(student_id)
        return response
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# =============================================================================
# Student Analysis
# =============================================================================

@app.post("/analyze/understanding")
async def analyze_understanding(request: Dict[str, Any]):
    """Analyze a student's understanding of a concept based on their answer."""
    if not engine:
        raise HTTPException(status_code=503, detail="Engine not initialized")
    
    student_answer = request.get("answer", "")
    # Default to None — 0 triggers the graph lookup path in the engine
    # even when no node was meant to be specified.
    node_id = request.get("node_id", None)
    # Accept both 'context_text' and 'context' keys for flexibility
    context_text = request.get("context_text") or request.get("context", "")

    if not student_answer:
        raise HTTPException(status_code=400, detail="Answer is required")

    try:
        result = engine.analyze_student_understanding(
            answer=student_answer,
            context=node_id,
            context_text=context_text
        )
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# =============================================================================
# Room System
# =============================================================================

@app.post("/room/create")
async def create_room(request: RoomCreateRequest):
    """Create a new Reso Room with an auto-generated invite code."""
    room_id = str(uuid.uuid4())[:8]
    invite_code = uuid.uuid4().hex[:6].upper()
    
    room = {
        "id": room_id,
        "name": request.name,
        "description": request.description,
        "teacher_id": request.teacher_id,
        "invite_code": invite_code,
        "students": [],
        "created_at": _time_module.time(),
        "node_ids": []  # which graph nodes are scoped to this room
    }
    _rooms[room_id] = room
    _save_rooms()
    logger.info(f"Room created: {request.name} (code: {invite_code})")
    return {"success": True, "room": room}

@app.post("/room/join")
async def join_room(request: RoomJoinRequest):
    """Join a Reso Room using an invite code."""
    # Find room by invite code
    target = None
    for rid, room in _rooms.items():
        if room["invite_code"] == request.invite_code.upper():
            target = room
            break
    
    if not target:
        raise HTTPException(status_code=404, detail="Room not found or access denied")
    
    if request.student_id not in target["students"]:
        target["students"].append(request.student_id)
        _save_rooms()

    return {"success": True, "room": {"id": target["id"], "name": target["name"]}, "room_id": target["id"], "room_name": target["name"]}

@app.get("/room/{room_id}")
async def get_room(room_id: str):
    """Get room details."""
    room = _rooms.get(room_id)
    if not room:
        raise HTTPException(status_code=404, detail="Room not found")
    return room

@app.get("/room/{room_id}/students")
async def get_room_students(room_id: str):
    """Get the student roster for a room."""
    room = _rooms.get(room_id)
    if not room:
        raise HTTPException(status_code=404, detail="Room not found")
    return {"room_id": room_id, "students": room["students"], "count": len(room["students"])}

@app.get("/rooms")
async def list_rooms(teacher_id: Optional[str] = None):
    """List all rooms, optionally filtered by teacher."""
    rooms = list(_rooms.values())
    if teacher_id:
        rooms = [r for r in rooms if r["teacher_id"] == teacher_id]
    return {"rooms": rooms, "count": len(rooms)}

# =============================================================================
# Graph Sculpting (Prune / Stitch)
# =============================================================================

@app.post("/graph/edge", dependencies=[Depends(verify_jules_token)])
async def add_edge(request: EdgeRequest):
    """Stitch: Add an edge between two nodes."""
    if not engine:
        raise HTTPException(status_code=503, detail="Engine not initialized")
    
    G = engine.graph.graph
    if request.source not in G.nodes or request.target not in G.nodes:
        raise HTTPException(status_code=404, detail="One or both nodes not found")
    
    G.add_edge(request.source, request.target, weight=request.weight)
    logger.info(f"Edge stitched: {request.source} -> {request.target} (w={request.weight})")
    return {"success": True, "action": "stitch", "source": request.source, "target": request.target}

@app.patch("/graph/edge", dependencies=[Depends(verify_jules_token)])
async def update_edge(request: EdgeRequest):
    """Update an existing edge weight (boost or reduce priority)."""
    if not engine:
        raise HTTPException(status_code=503, detail="Engine not initialized")
    
    G = engine.graph.graph
    if not G.has_edge(request.source, request.target):
        raise HTTPException(status_code=404, detail="Edge not found")
    
    G[request.source][request.target]["weight"] = request.weight
    logger.info(f"Edge updated: {request.source} -> {request.target} (w={request.weight})")
    return {"success": True, "action": "update", "weight": request.weight}

@app.delete("/graph/edge", dependencies=[Depends(verify_jules_token)])
async def delete_edge(source: int, target: int):
    """Prune: Remove an edge between two nodes."""
    if not engine:
        raise HTTPException(status_code=503, detail="Engine not initialized")
    
    G = engine.graph.graph
    if not G.has_edge(source, target):
        raise HTTPException(status_code=404, detail="Edge not found")
    
    G.remove_edge(source, target)
    logger.info(f"Edge pruned: {source} -> {target}")
    return {"success": True, "action": "prune", "source": source, "target": target}

# =============================================================================
# Feedback System
# =============================================================================

@app.post("/feedback")
async def submit_feedback(request: FeedbackRequest):
    """Store thumbs up/down feedback on generated content."""
    entry = {
        "id": str(uuid.uuid4())[:8],
        "content_type": request.content_type,
        "node_id": request.node_id,
        "rating": request.rating,
        "user_id": request.user_id,
        "comment": request.comment,
        "timestamp": _time_module.time()
    }
    _feedback_store.append(entry)
    logger.info(f"Feedback received: {request.rating} on {request.content_type} node={request.node_id}")
    return {"success": True, "feedback_id": entry["id"]}

@app.get("/feedback")
async def get_feedback(node_id: Optional[int] = None):
    """Get feedback entries, optionally filtered by node."""
    items = _feedback_store
    if node_id is not None:
        items = [f for f in items if f["node_id"] == node_id]
    return {"feedback": items[-50:], "count": len(items)}

# =============================================================================
# Analytics & Progress
# =============================================================================

@app.get("/analytics")
async def get_analytics():
    """Return a student x cognitive band matrix for the teacher heatmap."""
    if not engine:
        return {"matrix": [], "bands": [], "students": []}
    
    bands = ["Factual", "Procedural", "Analytical", "Evaluative", "Creative"]
    
    # Gather all students who have progress
    all_students = list(_progress_history.keys())
    if not all_students:
        # Try mastery manager
        try:
            all_students = list(engine.mastery._student_data.keys()) if hasattr(engine.mastery, '_student_data') else []
        except Exception:
            all_students = []
    
    matrix = []
    for student_id in all_students:
        row = {"student_id": student_id, "scores": {}}
        for band in bands:
            # Simulated score based on available progress data
            history = _progress_history.get(student_id, [])
            if history:
                avg = sum(h["score"] for h in history) / len(history)
                row["scores"][band] = round(avg * (0.8 + 0.4 * (bands.index(band) / len(bands))), 2)
            else:
                row["scores"][band] = 0.0
        matrix.append(row)
    
    return {"matrix": matrix, "bands": bands, "students": all_students}


@app.get("/analytics/classes")
async def analytics_classes():
    """Real per-class statistics aggregated from BKT student mastery (Phase 2.4).

    For each Resoclass (room): mean mastery of its enrolled students over the class's
    concept nodes = the true 'Resonance Score' / 'Class Sync' (no simulated values).
    """
    if not engine:
        raise HTTPException(status_code=503, detail="Engine not initialized")

    # node_id -> set(rooms) from the live graph metadata
    room_node_ids: Dict[str, list] = {}
    for nid, data in engine.graph.graph.nodes(data=True):
        for r in ((data.get("metadata", {}) or {}).get("rooms", []) or []):
            room_node_ids.setdefault(str(r), []).append(int(nid))

    classes = []
    all_vals: list = []
    for rid, room in _rooms.items():
        students = room.get("students", []) or []
        node_ids = room_node_ids.get(str(rid), [])
        vals: list = []
        for sid in students:
            mmap = engine.mastery.get_mastery_map(sid)
            for nid in node_ids:
                vals.append(mmap.get(str(nid), 0.0))  # untested concept counts as 0 mastery
        has_data = bool(vals)
        mean = sum(vals) / len(vals) if has_data else None
        mastered = sum(1 for v in vals if v >= engine.mastery.MASTERY_THRESHOLD)
        completion = (mastered / len(vals)) if has_data else None
        if has_data:
            all_vals.extend(vals)
        classes.append({
            "id": rid,
            "title": room.get("name") or room.get("title") or "Unnamed Class",
            "students": len(students),
            "node_count": len(node_ids),
            "resonance_score": round(mean * 100, 1) if mean is not None else None,
            "completion": round(completion * 100, 1) if completion is not None else None,
        })

    mean_sync = round(sum(all_vals) / len(all_vals) * 100, 1) if all_vals else None
    return {"classes": classes, "mean_class_sync": mean_sync, "has_data": bool(all_vals)}


@app.get("/progress/{student_id}")
async def get_progress(student_id: str):
    """Return time-series mastery data for a student."""
    history = _progress_history.get(student_id, [])
    
    # Also check the mastery manager
    try:
        if engine:
            roadmap = engine.mastery.get_student_roadmap(student_id)
            if roadmap and not history:
                # Convert roadmap to progress format
                for node_id, score in roadmap.items():
                    history.append({
                        "timestamp": _time_module.time(),
                        "node_id": node_id,
                        "score": float(score) if isinstance(score, (int, float)) else 0.0
                    })
    except Exception as e:
        logger.error(f"Progress lookup error: {e}")
    
    return {"student_id": student_id, "history": history, "total_entries": len(history)}

@app.post("/mastery/update")
async def update_mastery_with_tracking(request: MasteryUpdateRequest):
    """Wraps mastery update to also record progress history."""
    # Record in progress history
    if request.student_id not in _progress_history:
        _progress_history[request.student_id] = []
    _progress_history[request.student_id].append({
        "timestamp": _time_module.time(),
        "node_id": request.node_id,
        "score": request.score
    })
    # Keep bounded
    if len(_progress_history[request.student_id]) > 500:
        _progress_history[request.student_id] = _progress_history[request.student_id][-500:]
    
    # Delegate to engine — Bayesian Knowledge Tracing update (score in [0,1]).
    if not engine:
        raise HTTPException(status_code=503, detail="Engine not initialized")
    try:
        result = engine.mastery.update_with_bkt(
            student_id=request.student_id,
            node_id=request.node_id,
            score=request.score,
        )
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/student/{student_id}/gaps")
async def student_gaps(student_id: str, threshold: float = 0.5):
    """Concepts where the student's BKT mastery is below `threshold` (learning gaps).

    Serves Student UC7 (mastered vs review) and Teacher UC6 (monitor gaps).
    """
    if not engine:
        raise HTTPException(status_code=503, detail="Engine not initialized")
    try:
        return engine.mastery.get_gaps(student_id, threshold=threshold)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/student/{student_id}/recommended_path")
async def student_recommended_path(student_id: str):
    """Prerequisite-ordered list of concepts to review next (lowest Bloom band first).

    Implements the Student-Flow recommendation ("review primary keys first — mastery low"):
    unmastered concepts are ordered by cognitive band (fundamental -> creative) so
    foundational gaps are recommended before advanced ones.
    """
    if not engine:
        raise HTTPException(status_code=503, detail="Engine not initialized")
    try:
        gaps = engine.mastery.get_gaps(student_id, threshold=engine.mastery.GAP_THRESHOLD)
        gap_scores = {str(g["node_id"]): g["mastery_score"] for g in gaps.get("gaps", [])}

        band_rank = {"fundamental": 0, "foundational": 1, "applied": 2, "analytical": 3, "creative": 4}
        graph = engine.get_graph_data()
        recommended = []
        for n in graph.get("nodes", []):
            nid = str(n["id"])
            if nid not in gap_scores:
                continue
            band = (n.get("primary_concept") or n.get("band") or "fundamental")
            recommended.append({
                "node_id": nid,
                "concept": n.get("label") or n.get("name") or f"Node {nid}",
                "band": band,
                "mastery_score": gap_scores[nid],
            })
        # Foundational gaps first; within a band, weakest mastery first.
        recommended.sort(key=lambda r: (band_rank.get(r["band"], 1), r["mastery_score"]))
        return {"success": True, "student_id": student_id, "recommended_path": recommended}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


if __name__ == "__main__":
    import uvicorn
    # Hot reload enabled for dev
    uvicorn.run("resoencoder.server.main:app", host="0.0.0.0", port=8000, reload=True)
