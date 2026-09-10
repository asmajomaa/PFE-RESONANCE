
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

from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Header, Depends, BackgroundTasks, Response, Request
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
from resoencoder.core.sanitizer import sanitizer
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

# =============================================================================
# Per-user authentication & data isolation (Supabase JWT)
# =============================================================================
# The backend talks to Supabase with the service_role key, which BYPASSES RLS.
# Therefore per-user isolation must be enforced HERE: every data route derives
# the caller's identity from a verified Supabase access token (HS256, signed with
# the project's JWT secret) rather than trusting a client-supplied id.
import jwt as _jwt  # PyJWT

SUPABASE_JWT_SECRET = os.getenv("SUPABASE_JWT_SECRET", "")
# Secure by default. Set AUTH_ENABLED=false ONLY for isolated local dev.
AUTH_ENABLED = os.getenv("AUTH_ENABLED", "true").strip().lower() not in ("false", "0", "no", "off")


class AuthUser(BaseModel):
    uid: str
    email: Optional[str] = None
    role: str = "student"


async def get_current_user(authorization: Optional[str] = Header(None)) -> AuthUser:
    """Validate the Supabase bearer token and return the authenticated user.

    Identity (uid/role) comes from the cryptographically verified token — never
    from the URL or request body — so a caller cannot impersonate another user.
    """
    if not AUTH_ENABLED:
        # Local-dev escape hatch: treat the caller as a teacher so the UI still
        # works without tokens. NEVER deploy with AUTH_ENABLED=false.
        return AuthUser(uid="dev-user", email=None, role="teacher")
    if not SUPABASE_JWT_SECRET:
        raise HTTPException(status_code=500,
                            detail="Auth misconfigured: SUPABASE_JWT_SECRET is not set on the server")
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Missing or malformed Authorization header")
    token = authorization.split(" ", 1)[1].strip()
    try:
        payload = _jwt.decode(
            token, SUPABASE_JWT_SECRET, algorithms=["HS256"], audience="authenticated"
        )
    except Exception as e:
        raise HTTPException(status_code=401, detail=f"Invalid token: {e}")
    uid = payload.get("sub")
    if not uid:
        raise HTTPException(status_code=401, detail="Token missing subject (sub) claim")
    meta = payload.get("user_metadata") or {}
    role = (meta.get("role") or payload.get("role") or "student")
    # Supabase sets the top-level role to "authenticated"; map that to the app default.
    if role == "authenticated":
        role = meta.get("role") or "student"
    return AuthUser(uid=str(uid), email=payload.get("email"), role=str(role))


def require_self_or_teacher(user: AuthUser, target_student_id: str) -> None:
    """A student may only access their own records; a teacher may view any student."""
    if user.role == "teacher":
        return
    if str(target_student_id) != str(user.uid):
        raise HTTPException(status_code=403, detail="You may only access your own data")


def require_teacher(user: AuthUser) -> None:
    if user.role != "teacher":
        raise HTTPException(status_code=403, detail="Teacher role required")


# CORS Configuration — locked to explicit origins (no "*" with credentials).
# Set ALLOWED_ORIGINS as a comma-separated list in the environment for production.
_default_origins = "http://localhost:5173,http://127.0.0.1:5173"
ALLOWED_ORIGINS = [o.strip() for o in os.getenv("ALLOWED_ORIGINS", _default_origins).split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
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

class AttemptRequest(BaseModel):
    """One answered assessment question (right or wrong), per student and class."""
    student_id: str
    node_id: str
    correct: bool
    room_id: Optional[str] = None  # resoclass scope; None => global bucket

class ChatRequest(BaseModel):
    message: str
    user_id: Optional[str] = None
    room_id: Optional[str] = None
    node_ids: Optional[str] = None

class RoomCreateRequest(BaseModel):
    name: str
    description: str = ""
    teacher_id: str = "default-teacher"
    room_type: str = "resoclass"  # "resoclass" (teacher-led) | "resoroom" (student-private)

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
    guidance: Optional[str] = None  # verbatim advice (e.g. the agent's recommendation)
                                    # to follow precisely when regenerating

class AssetDeleteRequest(BaseModel):
    room_id: str
    node_ids: List[int]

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

# --- Per-class concept-performance status (teacher dashboard graph colouring) ---
# Every answered assessment question (right OR wrong) is recorded per student and
# per room (resoclass) via POST /attempt. A node's traffic-light `status` reflects
# the fraction of DISTINCT STUDENTS struggling with it (a student "struggles" when
# the majority of their attempts on that node were wrong) — matching "the majority
# of my students get this wrong", and scoped to the class so two classes sharing a
# concept don't pollute each other:
#   red    — >= RED_RATE of students struggling (the majority)
#   yellow — >= YELLOW_RATE of students struggling
#   green  — healthy / not enough students to flag
# NOTE: distinct from _progress_history (cumulative BKT mastery, sent only on success).
YELLOW_RATE = 0.30       # >=30% of students struggling -> yellow
RED_RATE = 0.50          # >=50% of students struggling (majority) -> red
MIN_STUDENTS = 2         # need this many distinct students before flagging (avoid noise)
GLOBAL_ROOM = "__global__"  # bucket for attempts with no room (direct/command-center)

# room_id -> node_id -> student_id -> {"attempts": int, "wrong": int}
_answer_attempts: Dict[str, Dict[int, Dict[str, Dict[str, int]]]] = {}
ATTEMPTS_FILE = ".answer_attempts_persist.json"


def _save_attempts():
    """Persist answer attempts so concept status survives a server restart."""
    try:
        out = {
            room: {str(nid): students for nid, students in nodes.items()}
            for room, nodes in _answer_attempts.items()
        }
        with open(ATTEMPTS_FILE, "w", encoding="utf-8") as f:
            json.dump(out, f)
    except Exception as e:
        logger.error(f"Failed to save answer attempts: {e}")


def _load_attempts():
    """Load attempts, migrating the legacy flat {node_id: {attempts,wrong}} shape."""
    global _answer_attempts
    _answer_attempts = {}
    if not os.path.exists(ATTEMPTS_FILE):
        return
    try:
        with open(ATTEMPTS_FILE, "r", encoding="utf-8") as f:
            raw = json.load(f)
    except Exception:
        return
    # Legacy flat format: top-level values look like {"attempts":..,"wrong":..}.
    is_legacy = bool(raw) and all(
        isinstance(v, dict) and "attempts" in v for v in raw.values()
    )
    if is_legacy:
        legacy_nodes: Dict[int, Dict[str, Dict[str, int]]] = {}
        for nid_s, rec in raw.items():
            try:
                nid = int(nid_s)
            except (ValueError, TypeError):
                continue
            legacy_nodes[nid] = {"__legacy__": {"attempts": rec.get("attempts", 0), "wrong": rec.get("wrong", 0)}}
        _answer_attempts = {GLOBAL_ROOM: legacy_nodes}
        return
    # New nested format.
    for room, nodes in raw.items():
        room_nodes = _answer_attempts.setdefault(room, {})
        for nid_s, students in (nodes or {}).items():
            try:
                nid = int(nid_s)
            except (ValueError, TypeError):
                continue
            room_nodes[nid] = {
                sid: {"attempts": rec.get("attempts", 0), "wrong": rec.get("wrong", 0)}
                for sid, rec in (students or {}).items()
            }


_load_attempts()


def _record_attempt(
    node_id: int,
    correct: bool,
    student_id: str = "__anon__",
    room_id: Optional[str] = None,
) -> None:
    """Record one answered question (right or wrong) for a student in a room."""
    room = room_id or GLOBAL_ROOM
    rec = (
        _answer_attempts
        .setdefault(room, {})
        .setdefault(node_id, {})
        .setdefault(student_id, {"attempts": 0, "wrong": 0})
    )
    rec["attempts"] += 1
    if not correct:
        rec["wrong"] += 1
    _save_attempts()


def _compute_node_performance(
    room_id: Optional[str] = None,
    node_id_filter: Optional[set] = None,
) -> Dict[int, Dict[str, Any]]:
    """Per-node traffic-light status from the fraction of DISTINCT STUDENTS struggling.

    A student "struggles" with a node when the majority of their attempts on it were
    wrong. `status` is driven by the share of struggling students (matching "the
    majority of my students get this wrong"). When `room_id` is given, only that
    class's attempts count; otherwise all rooms are merged (global teacher view).
    """
    rooms = [room_id] if room_id else list(_answer_attempts.keys())

    # Merge node -> student -> {attempts, wrong} across the selected rooms.
    merged: Dict[int, Dict[str, Dict[str, int]]] = {}
    for r in rooms:
        for nid, students in _answer_attempts.get(r, {}).items():
            if node_id_filter is not None and nid not in node_id_filter:
                continue
            node_students = merged.setdefault(nid, {})
            for sid, rec in students.items():
                ms = node_students.setdefault(sid, {"attempts": 0, "wrong": 0})
                ms["attempts"] += rec["attempts"]
                ms["wrong"] += rec["wrong"]

    result: Dict[int, Dict[str, Any]] = {}
    for nid, students in merged.items():
        total_students = len(students)
        struggling = sum(
            1 for rec in students.values()
            if rec["attempts"] > 0 and rec["wrong"] / rec["attempts"] > 0.5
        )
        total_attempts = sum(rec["attempts"] for rec in students.values())
        total_wrong = sum(rec["wrong"] for rec in students.values())
        student_wrong_rate = struggling / total_students if total_students else 0.0
        if total_students < MIN_STUDENTS:
            status = "green"  # insufficient evidence to flag
        elif student_wrong_rate >= RED_RATE:
            status = "red"
        elif student_wrong_rate >= YELLOW_RATE:
            status = "yellow"
        else:
            status = "green"
        result[nid] = {
            "attempts": total_attempts,
            "wrong": total_wrong,
            "students": total_students,
            "struggling_students": struggling,
            # wrong_rate now = fraction of students struggling (what the UI shows as %).
            "wrong_rate": round(student_wrong_rate, 3),
            "status": status,
        }
    return result

# Staging store: files uploaded but NOT yet ingested into the graph.
# Teacher reviews staged files, selects which ones, then commits to build the graph.
# stage_id -> { stage_id, filename, content_type, room_id, text, section_count, section_titles, staged_at }
_staged_files: Dict[str, Dict[str, Any]] = {}
STAGING_FILE = ".staged_files_persist.json"
# Raw uploaded bytes for staged files live in sidecar files (not the JSON, which
# would bloat) so /stage/commit can run visual ingestion on the original PDF.
STAGED_UPLOADS_DIR = ".staged_uploads"

def _staged_blob_path(stage_id: str) -> str:
    return os.path.join(STAGED_UPLOADS_DIR, f"{stage_id}.bin")

def _save_staged_blob(stage_id: str, content_bytes: bytes) -> bool:
    try:
        os.makedirs(STAGED_UPLOADS_DIR, exist_ok=True)
        with open(_staged_blob_path(stage_id), "wb") as f:
            f.write(content_bytes)
        return True
    except Exception as e:
        logger.warning(f"Failed to persist staged blob for {stage_id}: {e}")
        return False

def _read_staged_blob(stage_id: str) -> Optional[bytes]:
    path = _staged_blob_path(stage_id)
    if os.path.exists(path):
        try:
            with open(path, "rb") as f:
                return f.read()
        except Exception as e:
            logger.warning(f"Failed to read staged blob for {stage_id}: {e}")
    return None

def _delete_staged_blob(stage_id: str) -> None:
    path = _staged_blob_path(stage_id)
    if os.path.exists(path):
        try:
            os.unlink(path)
        except Exception as e:
            logger.warning(f"Failed to delete staged blob for {stage_id}: {e}")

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
            
            # OCR Fallback for image-based PDFs.
            # Stage 1: local PaddleOCR (zero cost). LLM Vision only if Paddle yields nothing.
            if len(full_text.strip()) < 50:
                logger.info(f"PDF '{filename}' appears to be image-based. Running local PaddleOCR...")
                try:
                    from resoencoder.server import paddle_ocr
                    if paddle_ocr.is_available():
                        # PaddleOCR is sync/CPU-bound; run off the event loop.
                        full_text = await asyncio.to_thread(paddle_ocr.ocr_pdf_bytes, content_bytes)
                except Exception as e:
                    logger.error(f"PaddleOCR path failed, will try Vision OCR: {e}")

                if len(full_text.strip()) < 50:
                    logger.info("PaddleOCR yielded no text. Falling back to LLM Vision OCR...")
                    full_text = await _ocr_pdf_with_vision(content_bytes)

            # Stage 1 completion: recover structured tables (text-based PDFs) as
            # Markdown so row/column relationships survive into the node text,
            # instead of collapsing into word-soup. Off the event loop; never fatal.
            try:
                from resoencoder.server import doc_structure
                tables_md = await asyncio.to_thread(doc_structure.extract_pdf_tables, content_bytes)
                if tables_md:
                    full_text = f"{full_text}\n\n{tables_md}" if full_text.strip() else tables_md
            except Exception as e:
                logger.warning(f"Table extraction failed for '{filename}': {e}")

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
    
    elif ext in (".png", ".jpg", ".jpeg", ".bmp", ".tiff", ".webp"):
        # Standalone image: OCR locally with PaddleOCR (Stage 1, zero cost).
        try:
            from resoencoder.server import paddle_ocr
            if paddle_ocr.is_available():
                return await asyncio.to_thread(paddle_ocr.ocr_image_bytes, content_bytes)
            logger.warning("PaddleOCR unavailable; cannot OCR image file.")
            return ""
        except Exception as e:
            logger.error(f"Image OCR failed for {filename}: {e}")
            return ""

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
    request: Request,
    file: UploadFile = File(...),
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
        # Extract room_id and content_type from form or query parameters
        form_data = await request.form()
        room_id = form_data.get("room_id") or request.query_params.get("room_id")
        if isinstance(room_id, str):
            room_id = room_id.strip()
        if room_id == "null" or room_id == "undefined" or not room_id:
            room_id = None

        content_type = form_data.get("content_type") or request.query_params.get("content_type") or "theory"
        if isinstance(content_type, str):
            content_type = content_type.strip()
        if not content_type:
            content_type = "theory"

        content_bytes = await file.read()
        filename = file.filename or "unknown_file"
        text_content = await _extract_text_from_file(filename, content_bytes)
        # Pre-cascade cleaning: repair mojibake, strip control chars / page-number
        # boilerplate, normalise whitespace — before sectioning & classification.
        text_content = sanitizer.clean(text_content)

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
        # Isolation scope is fixed AT CREATION (not via post-hoc tag_nodes), so
        # _connect_batch fences edges correctly: nodes only link within their own
        # resoclass (or command-center). Tagging after creation left nodes in the
        # command-center scope at edge-build time, which both leaked edges to
        # command-center material and missed intra-room links.
        scope = room_id or "__command_center__"

        def _ingest_sections() -> List[int]:
            # Collect all valid sections, then batch-ingest in one GPU pass
            texts: List[str] = []
            metas: List[dict] = []
            for sec in sections:
                sec_text = f"{sec['title']}\n\n{sec['body']}"
                if not sanitizer.is_valid(sec_text, min_length=15):
                    continue
                texts.append(sec_text)
                metas.append({
                    "filename": filename,
                    "content_type": content_type,
                    "node_type": "section",
                    "section_title": sec["title"],
                    "source_type": sec.get("source_type", "text"),
                    "scope": scope,
                })
            if not texts:
                return []
            try:
                return engine.ingest_text_batch(texts, metas)
            except Exception as e:
                logger.error(f"Batch ingestion failed, falling back to sequential: {e}")
                # Sequential fallback
                ids: List[int] = []
                for i, text in enumerate(texts):
                    metas[i]["content_type"] = content_type
                    try:
                        node_id = engine.ingest_text(text, metas[i])
                        ids.append(node_id)
                    except Exception as sec_err:
                        logger.warning(f"Section ingestion failed: {sec_err}")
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

        # ── Figure attachment (concept-centric) ───────────────────────────────
        # A node is a CONCEPT; figures/formulas are ATTRIBUTES of the concept they
        # belong to — never separate nodes. For PDFs we attach each image to its
        # most relevant section/concept node, in a background task so the build
        # response returns immediately (OCR captions first, VLM refine after).
        if filename.lower().endswith(".pdf"):
            try:
                from resoencoder.server import visual_ingest
                if visual_ingest.is_enabled():
                    _bg_content = content_bytes
                    _bg_meta = {"filename": filename, "content_type": content_type}
                    _bg_section_ids = list(node_ids)  # the concept nodes to attach to

                    def _bg_attach_figures():
                        """Background: attach figures to concept nodes + VLM upgrade."""
                        pending: list = []
                        n = visual_ingest.attach_pdf_figures_to_concepts(
                            engine, _bg_content, _bg_meta, _bg_section_ids,
                            defer_vlm=True, pending_out=pending,
                        )
                        if n:
                            logger.info(
                                f"{n} figure(s) attached to concept nodes from "
                                f"'{_bg_meta['filename']}' (background)."
                            )
                        if pending:
                            visual_ingest.upgrade_figure_captions_background(engine, pending)
                        try:
                            engine.save(engine.graph.config.save_dir)
                        except Exception as e:
                            logger.warning(f"Graph save after figure attach failed: {e}")

                    background_tasks.add_task(_bg_attach_figures)
            except Exception as vis_err:
                logger.warning(f"Visual ingestion failed for '{filename}': {vis_err}")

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
                "figures_attaching": filename.lower().endswith(".pdf"),  # attached to concepts in background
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
    request: Request,
    file: UploadFile = File(...),
):
    """Stage a file: extract & preview its sections WITHOUT building the graph.

    The teacher reviews staged files, selects which ones to keep, then calls
    /stage/commit to actually ingest the selected files into the graph.
    """
    try:
        # Extract room_id and content_type from form or query parameters
        form_data = await request.form()
        room_id = form_data.get("room_id") or request.query_params.get("room_id")
        if isinstance(room_id, str):
            room_id = room_id.strip()
        if room_id == "null" or room_id == "undefined" or not room_id:
            room_id = None

        content_type = form_data.get("content_type") or request.query_params.get("content_type") or "theory"
        if isinstance(content_type, str):
            content_type = content_type.strip()
        if not content_type:
            content_type = "theory"

        content_bytes = await file.read()
        filename = file.filename or "unknown_file"
        text_content = await _extract_text_from_file(filename, content_bytes)
        # Pre-cascade cleaning: repair mojibake, strip control chars / page-number
        # boilerplate, normalise whitespace — before sectioning & classification.
        text_content = sanitizer.clean(text_content)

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

        # De-dup: re-staging the same file into the same room replaces the prior
        # staged entry instead of piling up identical rows in the selection list.
        for _sid, _meta in list(_staged_files.items()):
            if _meta.get("filename") == filename and _meta.get("room_id") == room_id:
                _staged_files.pop(_sid, None)
                _delete_staged_blob(_sid)

        stage_id = str(uuid.uuid4())[:12]
        # Persist the raw bytes so /stage/commit can run visual ingestion on the
        # original PDF (the JSON record only keeps extracted text).
        has_raw = _save_staged_blob(stage_id, content_bytes)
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
            "has_raw": has_raw,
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
        _delete_staged_blob(stage_id)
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
        figure_jobs: List[Dict[str, Any]] = []  # deferred figure attach (kept off the request)
        for sid in valid:
            staged = _staged_files[sid]
            # Isolation scope is fixed at ingest time: a resoclass upload is scoped
            # to its room so its nodes only ever link within that resoclass; an
            # upload with no room is command-center material.
            target_room = request.room_id or staged.get("room_id")
            scope = target_room or "__command_center__"
            sections = parse_sections_from_text(staged["text"])
            file_node_ids: List[int] = []
            for sec in sections:
                sec_text = f"{sec['title']}\n\n{sec['body']}"
                if not sanitizer.is_valid(sec_text, min_length=15):
                    continue
                sec_meta = {
                    "filename": staged["filename"],
                    "content_type": staged["content_type"],
                    "node_type": "section",
                    "section_title": sec["title"],
                    "source_type": sec.get("source_type", "text"),
                    "scope": scope,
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

            # ── Figure attachment (concept-centric) ────────────────────────────
            # Read the original PDF bytes NOW (the staged blob is deleted right
            # after commit) but DEFER the whole attach to a background task. The
            # OCR pass is the ~30s bottleneck, so keeping it inline made the build
            # feel broken; the concept graph is complete without it. Figures
            # attach to THIS file's concept nodes a few seconds after the response.
            if staged["filename"].lower().endswith(".pdf") and file_node_ids:
                raw_bytes = _read_staged_blob(sid)
                if raw_bytes:
                    figure_jobs.append({
                        "filename": staged["filename"],
                        "content_type": staged["content_type"],
                        "file_node_ids": list(file_node_ids),
                        "raw_bytes": raw_bytes,
                    })

        return {"all_node_ids": all_node_ids, "per_file": per_file, "figure_jobs": figure_jobs}

    result = await asyncio.to_thread(_ingest_staged)

    # Remove committed files from staging (and their sidecar blobs)
    for sid in valid:
        _staged_files.pop(sid, None)
        _delete_staged_blob(sid)
    _save_staged()

    # Bridge chapters within the resoclass: a wider, gentler same-room re-link so
    # concepts across documents connect (the learning path spans all chapters,
    # not isolated per-file islands). Same-scope only — never crosses class isolation.
    if request.room_id and result.get("all_node_ids"):
        try:
            added = await asyncio.to_thread(engine.graph.reconnect_room, request.room_id)
            if added:
                logger.info(f"Room reconnect added {added} cross-chapter edge(s) in {request.room_id}.")
        except Exception as e:
            logger.warning(f"Room reconnect failed for {request.room_id}: {e}")

    def _save_graph() -> None:
        try:
            engine.save(engine.graph.config.save_dir)
        except Exception as save_err:
            logger.warning(f"Graph auto-save failed after commit: {save_err}")
    background_tasks.add_task(_save_graph)

    # Attach figures + refine captions AFTER responding so the commit is fast
    # (the concept graph is already built and saved above). The OCR fast-pass and
    # the VLM caption upgrade both run here, off the request — figures populate on
    # the concept nodes a few seconds later; the room is immediately usable.
    def _bg_commit_figures(jobs: List[Dict[str, Any]]) -> None:
        from resoencoder.server import visual_ingest
        if not visual_ingest.is_enabled():
            return
        pending: List[Any] = []
        total = 0
        for job in jobs:
            try:
                n = visual_ingest.attach_pdf_figures_to_concepts(
                    engine,
                    job["raw_bytes"],
                    {"filename": job["filename"], "content_type": job["content_type"]},
                    job["file_node_ids"],
                    defer_vlm=True,        # fast OCR pass; VLM refine after
                    pending_out=pending,
                )
                total += n or 0
                if n:
                    logger.info(f"{n} figure(s) attached (background) from '{job['filename']}'.")
            except Exception as e:
                logger.warning(f"Background figure attach failed for '{job['filename']}': {e}")
        if total:
            try:
                engine.save(engine.graph.config.save_dir)
            except Exception as e:
                logger.warning(f"Graph save after figure attach failed: {e}")
        if pending:
            try:
                visual_ingest.upgrade_figure_captions_background(engine, pending)
            except Exception as e:
                logger.warning(f"VLM caption upgrade failed: {e}")

    figure_jobs = result.get("figure_jobs") or []
    if figure_jobs:
        background_tasks.add_task(_bg_commit_figures, figure_jobs)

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
        cleaned_text = sanitizer.clean(request.text)
        sections = parse_sections_from_text(cleaned_text)
        logger.info(f"ingest_text: Pasted text split into {len(sections)} sections.")
        
        node_ids: List[int] = []
        for sec in sections:
            sec_text = f"{sec['title']}\n\n{sec['body']}"
            if not sanitizer.is_valid(sec_text, min_length=15):
                continue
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
                # Directly-fed command-center material — isolated from resoclasses.
                "scope": "__command_center__",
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
async def get_graph(room_id: Optional[str] = None, node_ids: Optional[str] = None, scope: Optional[str] = None):
    """
    Return the graph structure.
    If room_id is provided, filters for nodes shared with that room (a resoclass).
    If node_ids is provided (comma-separated), filters for those specific nodes.
    With no room_id, returns ONLY the command-center graph (material fed directly
    to the command center) — resoclass uploads are isolated and excluded. Pass
    scope=all to retrieve every node across all scopes (admin/global view).
    """
    if not engine:
        raise HTTPException(status_code=503, detail="Engine not initialized")
    
    G = engine.graph.graph
    
    nodes = []
    links = []

    # Track which nodes we're including to filter links
    included_nodes = set()

    # Concept-performance status for teacher-dashboard graph colouring — scoped to
    # the viewed resoclass when a room is given, else global across all classes.
    perf_room = room_id.split(',')[0].strip() if room_id else None
    perf = _compute_node_performance(room_id=perf_room)

    for node_id in G.nodes():
        node_attr = G.nodes[node_id]
        metadata = node_attr.get('metadata', {})
        
        # Filtering: room_id is always the scope fence; node_ids further narrows within it.
        if room_id:
            allowed_rooms = [r.strip() for r in room_id.split(',')]
            shared_rooms = metadata.get('rooms', [])
            if not any(r in shared_rooms for r in allowed_rooms):
                continue
        elif scope != "all":
            # No resoclass requested → command-center graph only. Resoclass-scoped
            # nodes are isolated and excluded unless scope=all is explicitly asked.
            if engine.graph._scope_of(metadata) != "__command_center__":
                continue
        if node_ids:
            allowed_ids = [n.strip() for n in node_ids.split(',')]
            if str(node_id) not in allowed_ids:
                continue
        
        # The nx node carries no top-level 'type'; visual nodes are identified by
        # their metadata (source_type/node_type == 'visual'). Derive the render
        # type so figures show up as their own group (5) in the 3-D field.
        content_type = node_attr.get('type') or metadata.get('content_type', 'theory')
        if metadata.get('source_type') == 'visual' or metadata.get('node_type') == 'visual':
            content_type = 'visual'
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

        node_perf = perf.get(nid, {"attempts": 0, "wrong": 0, "wrong_rate": 0.0,
                                   "mean_score": 0.0, "status": "green"})

        nodes.append({
            "id": nid,
            "type": content_type,
            "group": group,
            # Global student-performance traffic light (teacher dashboard):
            # red/yellow = high wrong-answer rate on this concept.
            "status": node_perf["status"],
            "wrong_rate": node_perf["wrong_rate"],
            "attempts": node_perf["attempts"],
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
            # Concept-centric: a node IS a concept; its images/formulas are
            # ATTRIBUTES (metadata['figures']), surfaced for NodeInfoPanel.
            "figures": metadata.get('figures') or [],
            "has_figures": bool(metadata.get('figures')),
        })
        included_nodes.add(node_id)
        
    for u, v, data in G.edges(data=True):
        if u in included_nodes and v in included_nodes:
            link = {
                "source": int(u),
                "target": int(v),
                "value": float(data.get('weight', 0.5)),
            }
            # Typed edges carry a relation (ILLUSTRATES / PREREQUISITE / RELATED);
            # surface it plus the prerequisite end so the frontend can style and
            # orient the links (e.g. draw a directional arrow for prerequisites).
            relation = data.get('relation')
            if relation:
                link["relation"] = relation
            prereq = data.get('prerequisite_node')
            if prereq is not None:
                link["prerequisite_node"] = int(prereq)
            links.append(link)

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

@app.post("/admin/reconnect/{room_id}", dependencies=[Depends(verify_jules_token)])
async def admin_reconnect_room(room_id: str):
    """Re-bridge concepts within an existing resoclass room (wider, gentler same-room
    pass) so chapters connect. One-off fix for rooms ingested before this existed."""
    if not engine:
        raise HTTPException(status_code=503, detail="Engine not initialized")
    try:
        added = await asyncio.to_thread(engine.graph.reconnect_room, room_id)
        if added:
            engine.save(engine.graph.config.save_dir)
        return {"room_id": room_id, "edges_added": added}
    except Exception as e:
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
    shutil.rmtree(STAGED_UPLOADS_DIR, ignore_errors=True)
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

    # Concept-centric: one uploaded file is parsed into MANY concept nodes, all
    # sharing the same 'filename'. The asset list represents FILES, not nodes, so
    # we group every concept node under its source file and return one row per
    # file — carrying all of that file's concept-node ids so the teacher can
    # select the whole document for generation.
    from collections import OrderedDict
    grouped: "OrderedDict[str, dict]" = OrderedDict()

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

        entry = grouped.get(filename)
        if entry is None:
            entry = {
                "id": int(node_id),          # representative node (first seen)
                "filename": filename,
                "type": node_attr.get('type', 'theory'),
                "band": metadata.get('resonance_band', 'unknown'),
                "node_ids": [],              # every concept node from this file
                "section_count": 0,
            }
            grouped[filename] = entry
        entry["node_ids"].append(int(node_id))
        entry["section_count"] = len(entry["node_ids"])

    assets = list(grouped.values())
    return {"assets": assets, "room_id": room_id, "count": len(assets)}


@app.post("/assets/delete")
async def delete_assets(
    request: AssetDeleteRequest,
    background_tasks: BackgroundTasks = BackgroundTasks(),
):
    """
    Untag nodes from a room. This removes the room_id from the node's 'rooms' list metadata.
    If the node ends up with no room tags and is not part of "__command_center__", it remains in
    the graph but is filtered out of this room.
    """
    if not engine:
        raise HTTPException(status_code=503, detail="Engine not initialized")

    G = engine.graph.graph
    untagged_count = 0

    for nid in request.node_ids:
        # Check if node exists in metadata list
        if 0 <= nid < len(engine.graph.metadata):
            meta = engine.graph.metadata[nid]
            if "rooms" in meta and request.room_id in meta["rooms"]:
                meta["rooms"].remove(request.room_id)
                # Sync networkx cache if node is loaded
                if nid in G.nodes:
                    G.nodes[nid]["metadata"] = meta
                untagged_count += 1

    # Persist the updated graph state
    def _save_graph() -> None:
        try:
            engine.save(engine.graph.config.save_dir)
        except Exception as save_err:
            logger.warning(f"Graph auto-save failed after asset deletion: {save_err}")

    background_tasks.add_task(_save_graph)

    return {"success": True, "untagged_count": untagged_count}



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
        edges = _parse_edge_ids(edge_ids) if edge_ids else []
        target_ids: list[int] = []
        if node_ids:
            for nid in node_ids.split(','):
                try:
                    target_ids.append(int(nid.strip()))
                except ValueError:
                    pass  # skip non-integer IDs — graph nodes are always ints
        elif not edges:
            try:
                target_ids = [int(node_id)]
            except ValueError:
                raise HTTPException(status_code=400, detail=f"Invalid node_id '{node_id}': must be an integer")

        # Combined: the teacher picked BOTH concepts and relationships → one quiz over both.
        if target_ids and edges:
            quiz_data = await engine.generate_quiz_from_nodes_and_edges(target_ids, edges, num_questions=num_questions)
            if isinstance(quiz_data, dict):
                quiz_data["node_ids"] = sorted(set(target_ids) | {n for pair in edges for n in pair})
            return quiz_data

        # Relationship-only
        if edges:
            edge_quiz = await engine.generate_quiz_from_edges(edges, num_questions=num_questions)
            edge_quiz["node_ids"] = sorted({n for pair in edges for n in pair})
            return edge_quiz

        # Concept-only
        if not target_ids:
            return {"questions": [], "material_title": "No valid nodes", "error": "No valid integer node IDs provided"}
        quiz_data = await engine.generate_quiz(target_ids if len(target_ids) > 1 else target_ids[0], num_questions=num_questions)
        # Echo the real graph node ids so the client attributes attempts correctly
        # (otherwise it falls back to node '0' and the dashboard never colours).
        if isinstance(quiz_data, dict):
            quiz_data["node_ids"] = target_ids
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
        edges = _parse_edge_ids(edge_ids) if edge_ids else []
        target_ids: list[int] = []
        if node_ids:
            for nid in node_ids.split(','):
                try:
                    target_ids.append(int(nid.strip()))
                except ValueError:
                    pass  # skip non-integer IDs — graph nodes are always ints
        elif not edges:
            try:
                target_ids = [int(node_id)]
            except ValueError:
                raise HTTPException(status_code=400, detail=f"Invalid node_id '{node_id}': must be an integer")

        # Combined: both concepts and relationships selected
        if target_ids and edges:
            exercises = await engine.generate_exercises_from_nodes_and_edges(target_ids, edges, num_exercises=num_exercises)
            return {"id": node_id, "exercises": exercises, "mode": "combined",
                    "node_ids": sorted(set(target_ids) | {n for pair in edges for n in pair})}

        # Relationship-only
        if edges:
            exercises = await engine.generate_exercises_from_edges(edges, num_exercises=num_exercises)
            return {"id": node_id, "exercises": exercises, "mode": "relationship",
                    "node_ids": sorted({n for pair in edges for n in pair})}

        # Concept-only
        if not target_ids:
            return {"id": node_id, "exercises": [], "error": "No valid integer node IDs provided"}
        exercises = await engine.generate_exercises(target_ids if len(target_ids) > 1 else target_ids[0], num_exercises=num_exercises)
        return {"id": node_id, "exercises": exercises, "node_ids": target_ids}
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
async def chat(request: ChatRequest, user: AuthUser = Depends(get_current_user)):
    """
    Agentic chat endpoint for pedagogical reasoning.
    engine.chat() is already async.
    """
    if not engine:
        raise HTTPException(status_code=503, detail="Engine not initialized")

    if not request.message:
        raise HTTPException(status_code=400, detail="Message is required")

    # Mastery updates from chat are attributed to the authenticated caller, not a
    # client-supplied user_id.
    effective_user_id = user.uid if user.role != "teacher" else (request.user_id or user.uid)
    try:
        response = await engine.chat(request.message, student_id=effective_user_id, room_id=request.room_id, node_ids=request.node_ids)
        return response
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# =============================================================================
# Content Refinement — FREE regex/keyword editor (no LLM API calls)
# =============================================================================

_content_refiner = RegexContentRefiner()

# --- Content-critique feedback log (so the agent learns from past exchanges) ---
_CONTENT_FEEDBACK_FILE = ".content_feedback_persist.json"
_content_feedback: List[Dict[str, Any]] = []

def _load_content_feedback():
    global _content_feedback
    if os.path.exists(_CONTENT_FEEDBACK_FILE):
        try:
            with open(_CONTENT_FEEDBACK_FILE, "r", encoding="utf-8") as f:
                _content_feedback = json.load(f)
        except Exception:
            _content_feedback = []

_load_content_feedback()

def _record_content_feedback(mode: str, content: Dict[str, Any], instruction: str, argued: Dict[str, Any]) -> None:
    """Persist a teacher critique + the agent's reasoned position, so future
    generations/arguments for the same concept can take it into account."""
    try:
        entry = {
            "node_ids": (content or {}).get("node_ids") or [],
            "mode": mode,
            "instruction": instruction,
            "position": argued.get("position"),
            "rationale": argued.get("rationale"),
            "ts": _time_module.time(),
        }
        _content_feedback.append(entry)
        del _content_feedback[:-500]  # keep the last 500
        with open(_CONTENT_FEEDBACK_FILE, "w", encoding="utf-8") as f:
            json.dump(_content_feedback, f)
    except Exception as e:
        logger.warning(f"Content feedback persist failed: {e}")

def _recent_content_critique(node_ids: List[int]) -> Optional[str]:
    """Most recent prior teacher critique touching any of these nodes."""
    nid_set = {int(n) for n in node_ids if str(n).strip().lstrip("-").isdigit()}
    for e in reversed(_content_feedback):
        if nid_set & {int(n) for n in (e.get("node_ids") or []) if str(n).strip().lstrip("-").isdigit()}:
            return e.get("instruction")
    return None


async def _agent_argue_content(mode: str, instruction: str, content: Dict[str, Any]) -> Dict[str, Any]:
    """The agent DEFENDS its work: given a teacher's free-form critique, it argues
    — with evidence from the cognitive band and the source material — whether the
    requested change is pedagogically justified, instead of silently editing.
    Returns a structured {position, rationale, recommendation} so the teacher can
    accept or insist (and the exchange is logged for future learning)."""
    node_ids = (content or {}).get("node_ids") or []
    node_ids = [int(n) for n in node_ids if str(n).strip().lstrip("-").isdigit()]
    source_text, band = "", "unknown"
    if node_ids and engine:
        try:
            node = engine.graph.get_node(node_ids[0])
            meta = (node or {}).get("metadata", {}) or {}
            source_text = (meta.get("_raw_text") or meta.get("content") or "")[:1500]
            band = meta.get("resonance_band", band)
        except Exception:
            pass
    items = (content or {}).get("questions" if mode == "quiz" else "exercises", []) or []
    prior = _recent_content_critique(node_ids)
    prior_line = (
        f"\nA teacher PREVIOUSLY raised this about the same concept: \"{prior}\" — "
        "factor that history into your reasoning.\n" if prior else ""
    )
    prompt = (
        "You are an expert pedagogical content designer reviewing your OWN generated "
        f"{mode}. You designed it at cognitive band '{band}' from this source material:\n"
        f'"""\n{source_text}\n"""\n\n'
        f"It currently has {len(items)} item(s). A teacher asks for this change:\n"
        f'"{instruction}"\n'
        f"{prior_line}\n"
        "Act like a professional who can defend good work AND concede when the teacher "
        "is right. Decide whether the change is pedagogically justified, citing the "
        "cognitive band and the source as evidence. Respond ONLY as compact JSON:\n"
        '{"position": "agree" | "push_back", '
        '"rationale": "1-3 sentences arguing WHY, grounded in the band and source", '
        '"recommendation": "what you will do, or what you suggest instead"}'
    )
    try:
        raw = await engine.generator.generate_reasoning(prompt)
    except Exception as e:
        logger.error(f"Agent argue generation failed: {e}")
        return {"applied": False, "argued": False, "message": "Reasoning model unavailable."}

    import json as _json
    import re as _re
    parsed = None
    try:
        m = _re.search(r"\{.*\}", raw or "", _re.DOTALL)
        if m:
            parsed = _json.loads(m.group(0))
    except Exception:
        parsed = None
    if not isinstance(parsed, dict):
        parsed = {"position": "push_back", "rationale": (raw or "").strip()[:600], "recommendation": ""}

    rationale = str(parsed.get("rationale", "")).strip()
    return {
        "applied": False,
        "argued": True,
        "mode": mode,
        "position": str(parsed.get("position", "push_back")),
        "rationale": rationale,
        "recommendation": str(parsed.get("recommendation", "")).strip(),
        "message": rationale or "The agent reviewed your request.",
    }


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

    # If no surgical edit matched, the teacher may be asking for an open-ended
    # change ("make it harder / more profound / add questions"). Detect that
    # intent and REGENERATE the content from the same source nodes with adjusted
    # difficulty / quantity, rather than failing with the rigid-command help.
    if not result.get("applied") and engine:
        content = request.content or {}
        node_ids = content.get("node_ids") or []
        node_ids = [int(n) for n in node_ids if str(n).strip().lstrip("-").isdigit()]
        if node_ids:
            is_quiz = mode == "quiz"
            current_count = len(content.get("questions" if is_quiz else "exercises", []) or [])
            intent = _content_refiner.parse_regen_intent(request.instruction, current_count or (5 if is_quiz else 3))
            guidance = (request.guidance or "").strip() or None
            # Regenerate when there's a recognised intent ("make it harder") OR when
            # explicit guidance was supplied (e.g. the teacher clicked "apply suggestion"
            # and we must carry out the agent's exact recommendation).
            if intent or guidance:
                num = intent["num"] if intent else (current_count or (5 if is_quiz else 3))
                band_override = intent["band_override"] if intent else None
                summary = (intent["summary"] if intent else "Regenerated to follow the agent's recommendation.")
                try:
                    target = node_ids if len(node_ids) > 1 else node_ids[0]
                    if is_quiz:
                        regen = await engine.generate_quiz(
                            target, num_questions=num, band_override=band_override, guidance=guidance
                        )
                        if isinstance(regen, dict) and regen.get("questions"):
                            regen["node_ids"] = node_ids
                            return {"content": regen, "applied": True, "regenerated": True, "message": summary}
                    else:
                        exercises = await engine.generate_exercises(
                            target, num_exercises=num, band_override=band_override, guidance=guidance
                        )
                        if exercises:
                            new_content = {**content, "exercises": exercises, "node_ids": node_ids}
                            return {"content": new_content, "applied": True, "regenerated": True, "message": summary}
                    # Regeneration produced nothing usable — fall through to the
                    # original (unapplied) result so the teacher still gets feedback.
                except Exception as e:
                    logger.error(f"Refine-regeneration failed: {e}")

    # Not a surgical edit and not a recognized regen-intent → treat it as a
    # free-form critique and let the agent DEFEND its work (argue, with evidence,
    # whether the change is justified) instead of returning rigid help text.
    if not result.get("applied") and engine:
        try:
            argued = await _agent_argue_content(mode, request.instruction, request.content or {})
            if argued.get("argued"):
                _record_content_feedback(mode, request.content or {}, request.instruction, argued)
                return argued
        except Exception as e:
            logger.error(f"Agent argue failed: {e}")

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
async def get_mastery(student_id: str, user: AuthUser = Depends(get_current_user)):
    """Fetch all mastered concepts for a student to build a visual roadmap."""
    require_self_or_teacher(user, student_id)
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
async def get_roadmap(student_id: str, user: AuthUser = Depends(get_current_user)):
    """Fetch a personalized learning roadmap for a student. engine.get_student_roadmap() is async."""
    require_self_or_teacher(user, student_id)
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
    """Create a new Reso Room with an auto-generated invite code.

    Idempotent per (teacher, name): if this teacher already has a room with the
    same name, return it instead of creating a duplicate. This stops the "5 empty
    hadoop rooms" problem where each create click (or a double-submit) spawned a
    fresh empty room and scattered the teacher's uploads."""
    norm = (request.name or "").strip().lower()
    for room in _rooms.values():
        if room.get("teacher_id") == request.teacher_id and (room.get("name") or "").strip().lower() == norm:
            logger.info(f"Room reuse: '{request.name}' already exists for teacher → returning existing ({room['id']}).")
            return {"success": True, "room": room, "reused": True}

    room_id = str(uuid.uuid4())[:8]
    invite_code = uuid.uuid4().hex[:6].upper()
    
    room = {
        "id": room_id,
        "name": request.name,
        "description": request.description,
        "teacher_id": request.teacher_id,
        "room_type": request.room_type,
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
async def list_rooms(
    teacher_id: Optional[str] = None,
    student_id: Optional[str] = None,
    room_type: Optional[str] = None,
):
    """List rooms, optionally filtered by teacher, enrolled student, or type."""
    rooms = list(_rooms.values())
    if teacher_id:
        rooms = [r for r in rooms if r.get("teacher_id") == teacher_id]
    if student_id:
        rooms = [r for r in rooms if student_id in r.get("students", [])]
    if room_type:
        rooms = [r for r in rooms if r.get("room_type") == room_type]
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

    # Learning signal: a thumbs-down prunes any cached agent answer that leaned on
    # this node, so a poor answer is never served from memory again.
    pruned = 0
    if request.rating < 0 and engine and getattr(engine, "query_cache", None) is not None:
        try:
            pruned = engine.query_cache.prune_nodes([request.node_id])
        except Exception as e:
            logger.warning(f"Cache prune on feedback failed: {e}")
    return {"success": True, "feedback_id": entry["id"], "cache_pruned": pruned}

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


@app.get("/analytics/node_status")
async def analytics_node_status(room_id: Optional[str] = None):
    """Per-concept global wrong-answer rate + traffic-light status for the teacher.

    Aggregates every student's graded attempts (global performance) per concept node
    and flags concepts the class is struggling with (yellow/red). Optionally scope to
    a single Resoclass via `room_id`. Nodes are returned worst-first so the dashboard
    can surface the most-failed concepts at the top.
    """
    if not engine:
        raise HTTPException(status_code=503, detail="Engine not initialized")

    # Optional room scope: restrict to nodes tagged for the room.
    node_filter: Optional[set] = None
    if room_id:
        allowed_rooms = [r.strip() for r in room_id.split(',')]
        node_filter = set()
        for nid, data in engine.graph.graph.nodes(data=True):
            shared = (data.get("metadata", {}) or {}).get("rooms", []) or []
            if any(r in shared for r in allowed_rooms):
                node_filter.add(int(nid))

    perf_room = room_id.split(',')[0].strip() if room_id else None
    perf = _compute_node_performance(room_id=perf_room, node_id_filter=node_filter)

    # Attach human-readable concept labels from the graph.
    G = engine.graph.graph
    rows = []
    for nid, rec in perf.items():
        label = f"Node {nid}"
        if nid in G.nodes:
            meta = G.nodes[nid].get("metadata", {}) or {}
            label = meta.get("section_title") or meta.get("title") or meta.get("filename") or label
        rows.append({"node_id": nid, "concept": label, **rec})

    # Worst concepts first: red before yellow before green, then by wrong rate.
    status_rank = {"red": 0, "yellow": 1, "green": 2}
    rows.sort(key=lambda r: (status_rank.get(r["status"], 2), -r["wrong_rate"]))

    flagged = sum(1 for r in rows if r["status"] in ("red", "yellow"))
    has_data = any(rec["attempts"] > 0 for rec in perf.values())
    return {
        "nodes": rows,
        "flagged_count": flagged,
        "has_data": has_data,
        "thresholds": {"yellow": YELLOW_RATE, "red": RED_RATE,
                       "min_students": MIN_STUDENTS},
    }


@app.get("/progress/{student_id}")
async def get_progress(student_id: str, user: AuthUser = Depends(get_current_user)):
    """Return time-series mastery data for a student."""
    require_self_or_teacher(user, student_id)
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
async def update_mastery_with_tracking(request: MasteryUpdateRequest, user: AuthUser = Depends(get_current_user)):
    """Wraps mastery update to also record progress history."""
    # Identity is taken from the verified token — a caller can only write their
    # own mastery, regardless of the student_id supplied in the body.
    if user.role != "teacher":
        request.student_id = user.uid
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


@app.post("/attempt")
async def record_answer_attempt(request: AttemptRequest):
    """Record a single answered assessment question (right or wrong), per student
    and per resoclass.

    Drives the per-class, per-student concept traffic-light status used to colour
    the teacher dashboard graph. Unlike /mastery/update (BKT, sent only on success),
    this MUST be called for every answered question so wrong answers count.
    """
    try:
        nid = int(request.node_id)
    except (ValueError, TypeError):
        raise HTTPException(status_code=400, detail="node_id must be an integer")
    _record_attempt(nid, request.correct, request.student_id, request.room_id)
    room = request.room_id or GLOBAL_ROOM
    rec = _answer_attempts[room][nid][request.student_id]
    return {
        "success": True,
        "node_id": nid,
        "room_id": request.room_id,
        "student_attempts": rec["attempts"],
        "student_wrong": rec["wrong"],
    }


@app.get("/student/{student_id}/gaps")
async def student_gaps(student_id: str, threshold: float = 0.5, user: AuthUser = Depends(get_current_user)):
    """Concepts where the student's BKT mastery is below `threshold` (learning gaps).

    Serves Student UC7 (mastered vs review) and Teacher UC6 (monitor gaps).
    """
    require_self_or_teacher(user, student_id)
    if not engine:
        raise HTTPException(status_code=503, detail="Engine not initialized")
    try:
        return engine.mastery.get_gaps(student_id, threshold=threshold)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/student/{student_id}/recommended_path")
async def student_recommended_path(student_id: str, user: AuthUser = Depends(get_current_user)):
    """Prerequisite-ordered list of concepts to review next (lowest Bloom band first).

    Implements the Student-Flow recommendation ("review primary keys first — mastery low"):
    unmastered concepts are ordered by cognitive band (fundamental -> creative) so
    foundational gaps are recommended before advanced ones.
    """
    require_self_or_teacher(user, student_id)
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


# =========================================================
# TabM Scorer Management
# =========================================================

@app.post("/tabm/train")
async def train_tabm_scorer(epochs: int = 100, lr: float = 1e-3):
    """Train the TabM learned scorer from existing graph edges."""
    result = engine.graph.train_tabm(epochs=epochs, lr=lr)
    return {"success": True, **result}


@app.get("/tabm/uncertain-edges")
async def get_uncertain_edges(top_k: int = 10, room_id: Optional[str] = None):
    """Return edges with highest TabM uncertainty (candidates for teacher review)."""
    if engine.graph.tabm_scorer is None:
        raise HTTPException(status_code=400, detail="TabM scorer not active. Set USE_TABM_SCORER=1 and train first.")

    uncertain = []
    with engine.graph._lock:
        for src, edge_list in engine.graph.edges.items():
            if room_id and engine.graph._scope_of(engine.graph.metadata[src]) != room_id:
                continue
            for edge in edge_list:
                unc = edge.get("uncertainty", 0.0)
                if unc > 0:
                    uncertain.append({
                        "source": src,
                        "target": edge["target"],
                        "strength": round(edge["strength"], 4),
                        "uncertainty": round(unc, 4),
                        "relation": edge.get("relation", ""),
                        "source_title": engine.graph.metadata[src].get("title", ""),
                        "target_title": engine.graph.metadata[edge["target"]].get("title", ""),
                    })

    uncertain.sort(key=lambda x: -x["uncertainty"])
    return {"edges": uncertain[:top_k]}


# =========================================================
# SetFit Calibration Management
# =========================================================

@app.post("/calibration/recalibrate")
async def recalibrate_setfit(method: str = "classwise_isotonic"):
    """
    Re-fit SetFit calibration using the loaded model and stored validation data.
    Requires: SetFit model loaded, calibration parquet splits at data/calibration/.
    Falls back to collecting predictions from existing graph nodes if no parquet exists.
    """
    from resoencoder.core.calibration import CalibrationPipelineV2, CalibrationConfig, MetricsEngine
    from pathlib import Path
    import numpy as np

    enc = engine.encoder
    if not hasattr(enc, "_setfit_model") or enc._setfit_model is None:
        raise HTTPException(status_code=400, detail="SetFit model not loaded.")

    labels = ["fundamental", "foundational", "applied", "analytical", "creative"]
    lab_idx = {l: i for i, l in enumerate(labels)}

    # Try loading parquet splits
    cal_path = Path("data/calibration/setfit_cal_split.parquet")
    test_path = Path("data/calibration/setfit_test_split.parquet")

    if cal_path.exists():
        import pandas as pd
        cal_df = pd.read_parquet(cal_path)
        texts = cal_df["text"].tolist()
        y = np.array([lab_idx[l] for l in cal_df["label"]], dtype=np.int64)
    else:
        # Fallback: collect band-labeled texts from the graph
        texts, y_list = [], []
        with engine.graph._lock:
            for nid, meta in engine.graph.metadata.items():
                band = meta.get("band", "")
                text = meta.get("text", meta.get("title", ""))
                if band in lab_idx and text:
                    texts.append(text[:512])  # truncate for speed
                    y_list.append(lab_idx[band])
        if len(texts) < 50:
            raise HTTPException(status_code=400,
                detail=f"Need at least 50 labeled samples, found {len(texts)}. "
                       f"Ingest content or provide data/calibration/setfit_cal_split.parquet.")
        y = np.array(y_list, dtype=np.int64)

    # Get SetFit predictions
    raw_probs = np.array(enc._setfit_model.predict_proba(texts), dtype=np.float32)
    logits = np.log(np.clip(raw_probs, 1e-10, None)).astype(np.float32)

    # Fit calibrator
    cfg = CalibrationConfig(method=method, ece_bins=10)
    pipeline = CalibrationPipelineV2(cfg, num_classes=len(labels), device="cpu")
    stats = pipeline.fit(logits=logits, labels=y)

    # Evaluate on test split if available
    test_stats = None
    if test_path.exists():
        import pandas as pd
        test_df = pd.read_parquet(test_path)
        test_probs = np.array(enc._setfit_model.predict_proba(test_df["text"].tolist()), dtype=np.float32)
        test_logits = np.log(np.clip(test_probs, 1e-10, None)).astype(np.float32)
        test_y = np.array([lab_idx[l] for l in test_df["label"]], dtype=np.int64)
        cal_probs, _ = pipeline.calibrate(test_logits)
        metrics_eng = MetricsEngine(num_bins=10, binning="equal_mass")
        test_stats = metrics_eng.compute(cal_probs, test_y).to_dict()

    # Save atomically
    out_dir = Path("models/setfit_calibration_v1")
    pipeline.save(str(out_dir))
    import json
    with open(out_dir / "labels.json", "w") as f:
        json.dump(labels, f)
    # Remove stale temperature.npy
    stray = out_dir / "temperature.npy"
    if stray.exists():
        stray.unlink()

    # Hot-reload into encoder
    enc._setfit_calibration = pipeline

    return {
        "success": True,
        "method": method,
        "samples": len(texts),
        "train_ece": round(stats.ece, 4),
        "train_nll": round(stats.nll, 4),
        "classwise_ece": {str(k): round(v, 4) for k, v in stats.classwise_ece.items()},
        "test_stats": test_stats,
    }


@app.get("/calibration/status")
async def calibration_status():
    """Return current calibration state."""
    enc = engine.encoder
    cal = getattr(enc, "_setfit_calibration", None)
    if cal is None or not cal._fitted:
        return {"fitted": False}
    return {
        "fitted": True,
        "method": cal.cfg.method,
        "ece": round(cal.stats.ece, 4) if cal.stats else None,
        "classwise_ece": {str(k): round(v, 4) for k, v in cal.stats.classwise_ece.items()} if cal.stats else None,
    }


if __name__ == "__main__":
    import uvicorn
    # Hot reload enabled for dev
    uvicorn.run("resoencoder.server.main:app", host="0.0.0.0", port=8000, reload=True)
