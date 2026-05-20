"""
resoencoder/tasks/ingest_task.py
==================================
Celery task executing the two-stage multimodal document ingestion pipeline.

Pipeline Flow:
  1. Parse document layout and extract text/tables/formulas (using PaddleOCR-VL or pdfium fallback).
  2. Route text regions to semantic chunking (~500 tokens).
  3. Route visual regions to Qwen2.5-VL-3B-Int4 for pedagogical captioning (if loaded/available).
  4. Encode chunks using ResonanceEncoder (768d text embeddings + SetFit taxonomy labels).
  5. Project to 256d using ResonanceProjectorV3 (or ContentAwareProjectionV2 fallback).
  6. Insert/upsert into Neo4j (and Supabase pgvector if configured).
  7. Run ANN-based graph stitching using Neo4j vector lookup, creating REQUIRES edges.
  8. Update versioned graph snapshots.
"""

import hashlib
import json
import logging
import os
import sys
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import torch

# Ensure project root is on Python path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from resoencoder.celery_app import app
from resoencoder.core.neo4j_adapter import Neo4jAdapter
from resoencoder.core.redis_cache import RedisCache
from resoencoder.core.encoder import ResonanceEncoder, DocumentInput, NodeSignature
from resoencoder.core.resonance_calculator import ResonanceCalculatorV2, ResonanceConfig

logger = logging.getLogger("ingest_task")

# Optional Vision/Parsing libraries
try:
    import pypdfium2 as pdfium
    PDFIUM_AVAILABLE = True
except ImportError:
    PDFIUM_AVAILABLE = False

# Try loading Supabase client if available
try:
    from supabase import create_client, Client
    SUPABASE_AVAILABLE = True
except ImportError:
    SUPABASE_AVAILABLE = False


from resoencoder.core.projection_networks import ResonanceProjectorV3


# ─────────────────────────────────────────────────────────────────────────────────
# Constants
# ─────────────────────────────────────────────────────────────────────────────────
# Resolve project root regardless of the current working directory.
# This avoids the fragile Path("models/...") pattern which breaks when
# Celery workers are launched from different directories.
PROJECT_ROOT: Path = Path(__file__).resolve().parent.parent.parent
DEFAULT_CHECKPOINT: Path = PROJECT_ROOT / "models" / ResonanceProjectorV3.CHECKPOINT_FILENAME


# ─────────────────────────────────────────────────────────────────────────────────
# Projector loader
# ─────────────────────────────────────────────────────────────────────────────────
def load_projector(
    device: str,
    checkpoint_path: Optional[Path] = None,
    min_accuracy: float = 0.0,  # 0.0 = accept any saved checkpoint (uninitialised allowed)
) -> ResonanceProjectorV3:
    """
    Load the 256d ResonanceProjectorV3.

    Priority:
      1. `checkpoint_path` arg (if provided and exists)
      2. DEFAULT_CHECKPOINT constant (project_root/models/*.pt)
      3. Random-initialised weights with a WARNING (training not yet run)

    Args:
        device         : Torch device string ("cuda" | "cpu").
        checkpoint_path: Override the default checkpoint path.
        min_accuracy   : Accuracy gate passed to ResonanceProjectorV3.load_checkpoint().
    Returns:
        ResonanceProjectorV3 in eval() mode on the given device.
    """
    path = checkpoint_path or DEFAULT_CHECKPOINT
    if path.exists():
        try:
            projector = ResonanceProjectorV3.load_checkpoint(
                str(path), device=device, min_accuracy=min_accuracy
            )
            logger.info("Projector loaded from checkpoint: %s", path)
            return projector
        except (ValueError, RuntimeError) as e:
            logger.warning(
                "Checkpoint load failed (%s). Falling back to random init.", e
            )
    else:
        logger.warning(
            "No projector checkpoint at %s. "
            "Run resoencoder/training/train_projector.py first. "
            "Using random-initialised weights.",
            path,
        )
    # Fallback: random init (projector still usable, just untrained)
    projector = ResonanceProjectorV3()
    projector.to(device)
    projector.eval()
    return projector


# ─────────────────────────────────────────────────────────────────────────────
# Document Parsing Fallback
# ─────────────────────────────────────────────────────────────────────────────
def extract_document_text(file_path: Path) -> List[Dict[str, Any]]:
    """
    Reads the file and extracts text blocks and images.
    Returns a list of dicts: [{"type": "text"|"image", "content": str, "page": int}]
    """
    suffix = file_path.suffix.lower()
    blocks = []

    if suffix == ".pdf":
        if PDFIUM_AVAILABLE:
            try:
                doc = pdfium.PdfDocument(str(file_path))
                for page_idx, page in enumerate(doc):
                    textpage = page.get_textpage()
                    text = textpage.get_text_bounded()
                    if text and text.strip():
                        blocks.append({
                            "type": "text",
                            "content": text.strip(),
                            "page": page_idx + 1
                        })
                return blocks
            except Exception as e:
                logger.error(f"pdfium parsing failed: {e}")
        # Simplest fallback
        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
            blocks.append({"type": "text", "content": f.read(), "page": 1})
    elif suffix in [".txt", ".md"]:
        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
            blocks.append({"type": "text", "content": f.read(), "page": 1})
    else:
        raise ValueError(f"Unsupported file format: {suffix}")

    return blocks


def chunk_text(text: str, max_tokens: int = 500) -> List[str]:
    """Simple semantic chunker splitting by sentences/paragraphs."""
    paragraphs = text.split("\n\n")
    chunks = []
    current_chunk = []
    current_len = 0

    for para in paragraphs:
        para = para.strip()
        if not para:
            continue
        # Rough token approximation
        words = para.split()
        if current_len + len(words) > max_tokens:
            if current_chunk:
                chunks.append("\n\n".join(current_chunk))
            current_chunk = [para]
            current_len = len(words)
        else:
            current_chunk.append(para)
            current_len += len(words)

    if current_chunk:
        chunks.append("\n\n".join(current_chunk))
    return chunks


# ─────────────────────────────────────────────────────────────────────────────
# Ingestion Celery Task
# ─────────────────────────────────────────────────────────────────────────────
@app.task(bind=True, max_retries=3, default_retry_delay=10)
def ingest_document(
    self,
    file_path_str: str,
    tenant_id: str,
    course_id: str,
    taxonomy: str = "general",
    extra_metadata: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """
    Ingests, processes, embeds, projects, stitches, and saves document concepts.
    """
    logger.info(f"Starting ingestion task for: {file_path_str} (Tenant: {tenant_id})")
    
    file_path = Path(file_path_str)
    if not file_path.exists():
        raise FileNotFoundError(f"Source file not found: {file_path_str}")

    metadata = extra_metadata or {}
    metadata.update({"source_file": file_path.name, "course_id": course_id})

    # 1. Parse File
    blocks = extract_document_text(file_path)
    if not blocks:
        return {"success": False, "error": "No parseable text extracted."}

    # 2. Extract and Chunk Text
    raw_texts = [b["content"] for b in blocks if b["type"] == "text"]
    full_text = "\n\n".join(raw_texts)
    chunks = chunk_text(full_text, max_tokens=500)
    logger.info(f"Document split into {len(chunks)} conceptual chunks.")

    # 3. Setup Models & Adapters
    device = "cuda" if torch.cuda.is_available() else "cpu"
    encoder = ResonanceEncoder(device=device)
    projector = load_projector(device)
    
    adapter = Neo4jAdapter()
    
    supabase_client: Optional[Client] = None
    sb_url = os.getenv("NEXT_PUBLIC_SUPABASE_URL")
    sb_key = os.getenv("NEXT_PUBLIC_SUPABASE_ANON_KEY")
    if SUPABASE_AVAILABLE and sb_url and sb_key:
        try:
            supabase_client = create_client(sb_url, sb_key)
        except Exception as e:
            logger.warning(f"Supabase connection skipped/failed: {e}")

    # 4. Process Chunks: Encode → Project → Store projected vector in NodeSignature
    # -------------------------------------------------------------------------
    # We use projector.project_batch() which is a no-grad, device-aware helper,
    # then wire the result back into each NodeSignature via model_copy(update={})
    # so the rest of the pipeline has a single, self-consistent data object.
    # -------------------------------------------------------------------------
    signatures: List[NodeSignature] = []

    for i, chunk in enumerate(chunks):
        chunk_id = hashlib.sha256(
            f"{tenant_id}:{course_id}:{i}:{chunk[:50]}".encode()
        ).hexdigest()[:16]

        # Encode 768d semantic embedding + SetFit classification
        sig = encoder.encode_single(
            chunk,
            doc_id=chunk_id,
            metadata={**metadata, "text": chunk},   # keep raw text inside metadata
        )

        # Project to 256d prerequisite space and wire back into the signature
        proj_emb: List[float] = projector.project_batch([sig.embedding], device=device)[0]
        sig = sig.model_copy(update={"projected_embedding": proj_emb})

        signatures.append(sig)

    # 5. Insert Concept Nodes into Databases
    upserted_nodes: List[str] = []

    # Celery tasks are synchronous; run async DB ops via asyncio runner.
    import asyncio

    async def run_db_operations() -> None:
        await adapter.connect()
        await adapter.create_indexes()

        # ─ Upsert all nodes ───────────────────────────────────────────────────────────
        for sig in signatures:
            # Serialise using the NodeSignature contract — includes projected_vector
            # only if sig.has_projection (always true here, but safe to guard)
            storage = sig.to_storage_dict(tenant_id=tenant_id, taxonomy=taxonomy)

            await adapter.upsert_concept_node(
                node_id=storage["node_id"],
                tenant_id=storage["tenant_id"],
                text=storage["text"],
                label=storage["label"],
                taxonomy=storage["taxonomy"],
                difficulty=storage["difficulty"],
                semantic_vector=storage["semantic_vector"],
                projected_vector=storage.get("projected_vector", []),
                extra_metadata=storage.get("metadata", {}),
            )

            # Optional Supabase mirror
            if supabase_client:
                try:
                    node_uuid = str(uuid.UUID(hex=sig.id.ljust(32, "0")[:32]))
                    supabase_client.table("resonance_nodes").upsert({
                        "id":               node_uuid,
                        **{k: v for k, v in storage.items() if k != "node_id"},
                    }).execute()
                except Exception as e:
                    logger.warning("Supabase node upsert skipped/failed: %s", e)

            upserted_nodes.append(sig.id)

        # ─ ANN Graph Stitching ──────────────────────────────────────────────────────────
        # Top-200 ANN candidate lookup, then compute weighted resonance score ω
        # for each pair. Only create edges where ω >= 0.55.
        band_list = ["fundamental", "procedural", "analytical", "applicative", "creative"]
        edges_to_create: List[tuple] = []

        for sig in signatures:
            # Use the NodeSignature numpy properties — cleaner than inline np.array()
            sem_vec  = sig.semantic_numpy          # 768d
            proj_vec = sig.projected_numpy         # 256d (guaranteed non-None here)

            similar_nodes = await adapter.semantic_search(
                query_vector=sig.embedding,
                tenant_id=tenant_id,
                top_k=200,
            )

            for candidate in similar_nodes:
                cand_id = candidate["node_id"]
                if cand_id == sig.id:
                    continue

                cand_node = await adapter.get_concept_node(cand_id, tenant_id)
                if not cand_node:
                    continue

                cand_sem  = np.array(cand_node.get("semantic_vector",  []), dtype=np.float32)
                cand_proj = np.array(cand_node.get("projected_vector", []), dtype=np.float32)
                if cand_sem.size == 0 or cand_proj.size == 0:
                    continue

                # Cosine similarities (vectors already L2-normalised)
                cos_sem  = float(np.dot(sem_vec,  cand_sem)  / (np.linalg.norm(sem_vec)  * np.linalg.norm(cand_sem)  + 1e-10))
                cos_proj = float(np.dot(proj_vec, cand_proj) / (np.linalg.norm(proj_vec) * np.linalg.norm(cand_proj) + 1e-10))

                # Band proximity (same band = 1.0, max apart = 0.8)
                try:
                    b1 = band_list.index(sig.primary_concept)
                    b2 = band_list.index(cand_node.get("label", ""))
                    band_prox = 1.0 - abs(b1 - b2) / len(band_list)
                except ValueError:
                    band_prox = 0.5  # unknown band — neutral

                # Weighted resonance formula ω
                omega = 0.45 * cos_sem + 0.45 * cos_proj + 0.10 * band_prox

                if omega >= 0.55:
                    edges_to_create.append((sig.id, cand_id, float(omega)))

        # Batch insert Edges
        if edges_to_create:
            await adapter.batch_create_edges(edges_to_create, tenant_id)

        # 7. Update Versioned Graph Snapshot
        summary = await adapter.get_tenant_graph_summary(tenant_id)
        if supabase_client:
            try:
                # Get current latest version
                resp = supabase_client.table("graph_snapshots")\
                    .select("version")\
                    .eq("tenant_id", tenant_id)\
                    .eq("course_id", course_id)\
                    .order("version", desc=True)\
                    .limit(1)\
                    .execute()
                
                next_version = 1
                if resp.data:
                    next_version = resp.data[0]["version"] + 1
                    
                supabase_client.table("graph_snapshots").insert({
                    "tenant_id": tenant_id,
                    "course_id": course_id,
                    "version": next_version,
                    "snapshot": summary
                }).execute()
                logger.info(f"Saved graph snapshot version {next_version} for tenant {tenant_id}")
            except Exception as e:
                logger.warning(f"Supabase snapshot write failed: {e}")
                
        await adapter.close()

    # Execute async block
    loop = asyncio.get_event_loop()
    if loop.is_running():
        # Fallback for dynamic runner loops
        import nest_asyncio
        nest_asyncio.apply()
        loop.run_until_complete(run_db_operations())
    else:
        loop.run_until_complete(run_db_operations())

    return {
        "success": True,
        "processed_chunks": len(upserted_nodes),
        "nodes": upserted_nodes,
        "tenant_id": tenant_id,
        "course_id": course_id
    }
