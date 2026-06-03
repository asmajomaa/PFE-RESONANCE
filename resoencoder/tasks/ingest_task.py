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

VISUAL_ENABLED = os.getenv("RESONANCE_VISUAL_ENABLED", "true").lower() != "false"

# Ensure project root is on Python path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from resoencoder.celery_app import app
from resoencoder.core.neo4j_adapter import Neo4jAdapter
from resoencoder.core.redis_cache import RedisCache
from resoencoder.core.encoder import ResonanceEncoder, DocumentInput, NodeSignature
from resoencoder.core.resonance_calculator import ResonanceCalculatorV2, ResonanceConfig
from resoencoder.core.turboquant import TurboQuantizer

logger = logging.getLogger("ingest_task")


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
# Document Parsing Utilities (Phase 3 Clean Import)
# ─────────────────────────────────────────────────────────────────────────────
from resoencoder.utils.document_parser import (
    extract_document_blocks,
    parse_sections_from_text,
)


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

    # ── 1. Parse Document ────────────────────────────────────────────────────────
    blocks, doc_metadata = extract_document_blocks(file_path)
    if not blocks:
        return {"success": False, "error": "No parseable text extracted."}
    metadata.update(doc_metadata)  # merge PDF title/author into node metadata

    raw_texts = [b["content"] for b in blocks if b["type"] == "text"]
    visual_blocks = [b for b in blocks if b["type"] == "image"]
    full_text = "\n\n".join(raw_texts)

    # ── 2. Section-Based Parsing (replaces flat paragraph split) ────────────────
    sections = parse_sections_from_text(full_text)
    logger.info(f"Document parsed into {len(sections)} sections.")

    # ── 3. Visual Content Fusion & Caption Generation ───────────────────────────
    # Attempt VLM captioning; fall back to a descriptive placeholder.
    vlm = None
    if VISUAL_ENABLED and visual_blocks:
        try:
            from resoencoder.core.vlm_reasoner import QwenVLReasoner
            vlm = QwenVLReasoner()
        except Exception as e:
            logger.warning("VLM unavailable — visual blocks will use fallback captions: %s", e)

    visual_captions = []
    for i, vis in enumerate(visual_blocks):
        page = vis.get("page", 1)
        if vlm:
            caption = vlm.caption(vis["content"])          # type: ignore[attr-defined]
        else:
            caption = f"[Figure {i+1}, page {page}]: diagram illustrating content on this page."
        # Fuse into the nearest (last) section body so the visual description
        # becomes part of that section's semantic embedding
        if sections:
            sections[-1]["body"] += f"\n\n{caption}"
            logger.debug(f"Fused visual caption into section '{sections[-1]['title']}'")
        visual_captions.append((caption, vis, i))

    # ── 4. Setup Models & Adapters ───────────────────────────────────────────────
    device = "cuda" if torch.cuda.is_available() else "cpu"
    encoder = ResonanceEncoder(device=device)
    projector = load_projector(device)
    adapter = Neo4jAdapter()

    supabase_client: Optional[Client] = None  # type: ignore[name-defined]
    sb_url = os.getenv("NEXT_PUBLIC_SUPABASE_URL")
    sb_key = os.getenv("NEXT_PUBLIC_SUPABASE_ANON_KEY")
    if SUPABASE_AVAILABLE and sb_url and sb_key:
        try:
            supabase_client = create_client(sb_url, sb_key)  # type: ignore[name-defined]
        except Exception as e:
            logger.warning(f"Supabase connection skipped/failed: {e}")

    # ── 5. Dual-Layer Encoding: Section nodes + Chunk nodes ──────────────────────
    #
    #   For every section we produce:
    #     • ONE Section signature (embedding of breadcrumb + full section body)
    #     • ONE or more Chunk signatures (sub-parts, if section was split)
    #
    #   Data structures:
    #     section_sigs:  List[(sig, section_id, title)]
    #     chunk_map:     Dict[section_id -> List[chunk_sig]]
    #
    import asyncio

    # Each element: (NodeSignature, node_type: "section"|"chunk"|"visual", parent_id: Optional[str])
    all_signatures: List[Tuple] = []
    chunk_map: Dict[str, List] = {}  # section_id -> [chunk_sigs]
    section_ids: List[str] = []      # ordered list of section node_ids

    chapter_name = file_path.stem    # e.g. "ch01_introduction_to_ml"

    for sec_idx, sec in enumerate(sections):
        sec_title   = sec["title"]
        sec_body    = sec["body"]
        source_type = sec.get("source_type", "text")

        # ── Breadcrumb text for the section embedding ────────────────────────
        # Format: "<course_id> > <chapter> > <section_title>\n\n<body>"
        breadcrumb_text = (
            f"{course_id} > {chapter_name} > {sec_title}\n\n{sec_body}"
        )

        # Stable deterministic section ID
        section_id = hashlib.sha256(
            f"{tenant_id}:{course_id}:{chapter_name}:{sec_idx}:{sec_title[:40]}".encode()
        ).hexdigest()[:16]
        section_ids.append(section_id)

        # Encode section-level embedding (full breadcrumbed body)
        try:
            sec_sig = encoder.encode_single(
                breadcrumb_text,
                doc_id=section_id,
                metadata={
                    **metadata,
                    "text": breadcrumb_text,
                    "source_type": source_type,
                    "node_type":   "section",
                    "section_title": sec_title,
                    "chapter":     chapter_name,
                },
            )
            proj_emb: List[float] = projector.project_batch([sec_sig.embedding], device=device)[0]
            sec_sig = sec_sig.model_copy(update={"projected_embedding": proj_emb})
            all_signatures.append((sec_sig, "section", section_id))
        except Exception as e:
            logger.error(f"Section encoding failed [{sec_title}]: {e}")
            section_ids.pop()   # remove the broken section from tracking
            continue

        # ── Chunk nodes: sub-parts already produced by parse_sections_from_text ─
        # Because parse_sections_from_text already splits oversized bodies into
        # "(part N)" sub-sections, each section maps to exactly ONE chunk node
        # (the section body itself). We record it separately so we can draw
        # PART_OF and NEXT edges.
        chunk_id = hashlib.sha256(
            f"{tenant_id}:{course_id}:{section_id}:chunk:0".encode()
        ).hexdigest()[:16]

        chunk_text_for_embed = sec_body  # raw body without breadcrumb prefix
        try:
            chunk_sig = encoder.encode_single(
                chunk_text_for_embed,
                doc_id=chunk_id,
                metadata={
                    **metadata,
                    "text":          chunk_text_for_embed,
                    "source_type":   source_type,
                    "node_type":     "chunk",
                    "section_title": sec_title,
                    "chapter":       chapter_name,
                    "parent_section_id": section_id,
                },
            )
            chunk_proj: List[float] = projector.project_batch([chunk_sig.embedding], device=device)[0]
            chunk_sig = chunk_sig.model_copy(update={"projected_embedding": chunk_proj})
            all_signatures.append((chunk_sig, "chunk", section_id))
            chunk_map.setdefault(section_id, []).append(chunk_sig)
        except Exception as e:
            logger.error(f"Chunk encoding failed [{sec_title}]: {e}")

    # ── Encode Visual nodes ───────────────────────────────────────────────
    for caption, vis, idx in visual_captions:
        visual_id = hashlib.sha256(
            f"{tenant_id}:{course_id}:{chapter_name}:visual:{idx}".encode()
        ).hexdigest()[:16]
        
        try:
            vis_sig = encoder.encode_single(
                caption,
                doc_id=visual_id,
                metadata={
                    **metadata,
                    "text": caption,
                    "source_type": "visual",
                    "node_type": "visual",
                    "chapter": chapter_name,
                    "image_path": str(vis.get("content", "")),
                    "page": vis.get("page", 1),
                }
            )
            proj_emb: List[float] = projector.project_batch([vis_sig.embedding], device=device)[0]
            vis_sig = vis_sig.model_copy(update={"projected_embedding": proj_emb})
            all_signatures.append((vis_sig, "visual", None))
            logger.info(f"Visual node signature created for index {idx} with ID {visual_id}")
        except Exception as e:
            logger.error(f"Visual encoding failed for index {idx}: {e}")

    logger.info(
        f"Encoded {sum(1 for _, t, _ in all_signatures if t == 'section')} sections, "
        f"{sum(1 for _, t, _ in all_signatures if t == 'chunk')} chunks, "
        f"and {sum(1 for _, t, _ in all_signatures if t == 'visual')} visual nodes."
    )

    # ── 6. Database Insertion & Graph Wiring ─────────────────────────────────────
    upserted_nodes: List[str] = []

    # TurboQuantizer: used exclusively for Supabase archival storage compression.
    # Never used for Neo4j or FAISS — those always receive the original 768-d float vectors.
    # Per-vector cost: 8 bytes (16 group indices × 4 bits). Codebook stored once globally.
    quantizer = TurboQuantizer(bits=4, dim=768, groups=16)
    quantizer_fitted = False

    async def run_db_operations() -> None:
        nonlocal quantizer_fitted

        await adapter.connect()
        await adapter.create_indexes()

        # ── 6a. Fit quantizer on sample for Supabase archival compression ───
        if not quantizer_fitted and len(all_signatures) > 0:
            sample_embeddings = np.array([
                sig.embedding for sig, _, _ in all_signatures[:min(1000, len(all_signatures))]
            ], dtype=np.float32)
            logger.info(f"Fitting TurboQuantizer on {len(sample_embeddings)} vectors for archival compression...")
            quantizer.fit(sample_embeddings)
            quantizer_fitted = True

        # ── 6b. Upsert all Section + Chunk + Visual nodes ────────────────────
        for sig, node_type, parent_section_id in all_signatures:
            storage = sig.to_storage_dict(
                tenant_id=tenant_id,
                taxonomy=taxonomy,
                source_type=storage_src_type(node_type),
            )

            # Neo4j receives the original 768-d float vectors — required for
            # accurate cosine similarity in ANN search and resonance scoring.
            await adapter.upsert_concept_node(
                node_id=storage["node_id"],
                tenant_id=storage["tenant_id"],
                text=storage["text"],
                label=storage["label"],
                taxonomy=storage["taxonomy"],
                difficulty=storage["difficulty"],
                semantic_vector=storage["semantic_vector"],       # original 768-d
                projected_vector=storage.get("projected_vector", []),  # original 256-d
                source_type=storage_src_type(node_type),
                node_type=node_type,
                extra_metadata={
                    **(storage.get("metadata") or {}),
                    "chapter": chapter_name,
                    "section_title": sig.metadata.get("section_title", "") if hasattr(sig, "metadata") and sig.metadata else "",
                },
            )

            # Supabase mirror — stores original vector for pgvector ANN search
            # AND an optional compressed column for archival/snapshot cost reduction.
            if supabase_client:
                try:
                    node_uuid = str(uuid.UUID(hex=sig.id.ljust(32, "0")[:32]))
                    row = {
                        "id": node_uuid,
                        **{k: v for k, v in storage.items() if k != "node_id"},
                    }
                    # Archival compression: 768-d → 8 bytes in semantic_vector_compressed.
                    # Never used for similarity search; only for offline snapshots/exports.
                    if quantizer_fitted:
                        try:
                            sem_vec = np.array(storage["semantic_vector"], dtype=np.float32)
                            compressed = quantizer.compress(sem_vec)  # returns bytes (8 bytes)
                            row["semantic_vector_compressed"] = compressed.hex()
                        except Exception as e:
                            logger.debug(f"Archival compression skipped for {sig.id}: {e}")
                    supabase_client.table("resonance_nodes").upsert(row).execute()
                except Exception as e:
                    logger.warning("Supabase node upsert skipped: %s", e)

            upserted_nodes.append(sig.id)

        # ── 6b. PART_OF edges: each chunk -> its parent section ───────────────
        for sig, node_type, parent_section_id in all_signatures:
            if node_type != "chunk":
                continue
            await adapter.create_part_of_edge(
                child_id=sig.id,
                parent_id=parent_section_id,
                tenant_id=tenant_id,
            )

        # ── 6c. NEXT edges: sequential chunks within the same section ─────────
        for sec_id, chunks_in_section in chunk_map.items():
            for prev_chunk, next_chunk in zip(chunks_in_section, chunks_in_section[1:]):
                await adapter.create_next_edge(
                    from_id=prev_chunk.id,
                    to_id=next_chunk.id,
                    tenant_id=tenant_id,
                )

        # ── 6d. REQUIRES stitching — SECTION nodes only ───────────────────────
        band_list  = ["fundamental", "procedural", "analytical", "applicative", "creative"]
        section_sigs = [(sig, sid) for sig, ntype, sid in all_signatures if ntype == "section"]
        edges_to_create: List[tuple] = []

        for sec_sig, _ in section_sigs:
            sem_vec  = np.array(sec_sig.embedding,            dtype=np.float32)
            proj_vec = np.array(sec_sig.projected_embedding or [], dtype=np.float32)
            if sem_vec.size == 0:
                continue

            # ANN search filtered to Section nodes only
            candidates = await adapter.semantic_search(
                query_vector=sec_sig.embedding,
                tenant_id=tenant_id,
                top_k=50,
            )
            # Filter to sections only (node_type stored as property)
            candidates = [c for c in candidates if c.get("node_type") == "section"]

            for cand in candidates:
                cand_id = cand["node_id"]
                if cand_id == sec_sig.id:
                    continue

                cand_sem  = np.array(cand.get("semantic_vector",  []), dtype=np.float32)
                cand_proj = np.array(cand.get("projected_vector", []), dtype=np.float32)
                if cand_sem.size == 0:
                    continue

                norm_a_sem  = np.linalg.norm(sem_vec)  + 1e-10
                norm_b_sem  = np.linalg.norm(cand_sem) + 1e-10
                cos_sem = float(np.dot(sem_vec, cand_sem) / (norm_a_sem * norm_b_sem))

                if proj_vec.size > 0 and cand_proj.size > 0:
                    norm_a_p = np.linalg.norm(proj_vec)  + 1e-10
                    norm_b_p = np.linalg.norm(cand_proj) + 1e-10
                    cos_proj = float(np.dot(proj_vec, cand_proj) / (norm_a_p * norm_b_p))
                else:
                    cos_proj = cos_sem   # graceful fallback

                try:
                    b1 = band_list.index(sec_sig.primary_concept.lower())
                    b2 = band_list.index(cand.get("label", "").lower())
                    band_prox = 1.0 - abs(b1 - b2) / len(band_list)
                except (ValueError, AttributeError):
                    band_prox = 0.5

                omega = 0.45 * cos_sem + 0.45 * cos_proj + 0.10 * band_prox
                if omega >= 0.55:
                    edges_to_create.append((sec_sig.id, cand_id, float(omega)))

        if edges_to_create:
            await adapter.batch_create_edges(edges_to_create, tenant_id, relation_type="REQUIRES")
            logger.info(f"Created {len(edges_to_create)} section-level REQUIRES edges.")

        # ── 6e. ILLUSTRATES stitching — Visual nodes to top 5 Section/Chunk nodes ───
        visual_sigs = [(sig, sid) for sig, ntype, sid in all_signatures if ntype == "visual"]
        for vis_sig, _ in visual_sigs:
            candidates = await adapter.semantic_search(
                query_vector=vis_sig.embedding,
                tenant_id=tenant_id,
                top_k=20,
            )
            # Filter candidates: must not be a visual node, must be section or chunk
            candidates = [c for c in candidates if c.get("node_type") in ("section", "chunk") and c.get("node_id") != vis_sig.id]
            for cand in candidates[:5]:
                cand_sem = np.array(cand.get("semantic_vector", []), dtype=np.float32)
                vis_sem = np.array(vis_sig.embedding, dtype=np.float32)
                similarity = 1.0
                if cand_sem.size > 0 and vis_sem.size > 0:
                    norm_cand = np.linalg.norm(cand_sem) + 1e-10
                    norm_vis = np.linalg.norm(vis_sem) + 1e-10
                    similarity = float(np.dot(vis_sem, cand_sem) / (norm_cand * norm_vis))
                await adapter.create_illustrates_edge(
                    visual_node_id=vis_sig.id,
                    concept_node_id=cand["node_id"],
                    tenant_id=tenant_id,
                    similarity=similarity,
                )
            logger.info(f"Visual node {vis_sig.id} stitched to top {min(len(candidates), 5)} concept nodes.")

        # ── 7. Update Versioned Graph Snapshot ────────────────────────────────
        summary = await adapter.get_tenant_graph_summary(tenant_id)
        if supabase_client:
            try:
                resp = (
                    supabase_client.table("graph_snapshots")
                    .select("version")
                    .eq("tenant_id", tenant_id)
                    .eq("course_id", course_id)
                    .order("version", desc=True)
                    .limit(1)
                    .execute()
                )
                next_version = 1
                if resp.data:
                    first_row = resp.data[0]
                    if isinstance(first_row, dict):
                        v = first_row.get("version")
                        if isinstance(v, (int, float)):
                            next_version = int(v) + 1
                supabase_client.table("graph_snapshots").insert({
                    "tenant_id": tenant_id,
                    "course_id": course_id,
                    "version":   next_version,
                    "snapshot":  summary,
                }).execute()
                logger.info(f"Graph snapshot v{next_version} saved for tenant {tenant_id}.")
            except Exception as e:
                logger.warning(f"Supabase snapshot write failed: {e}")

        await adapter.close()

    # ── Helper ───────────────────────────────────────────────────────────────────
    def storage_src_type(node_type: str) -> str:
        return "text" if node_type != "visual" else "visual"

    # Execute async block (Celery tasks are synchronous)
    try:
        loop = asyncio.get_event_loop()
        if loop.is_closed():
            raise RuntimeError("Event loop is closed")
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)

    if loop.is_running():
        import nest_asyncio
        nest_asyncio.apply()
        loop.run_until_complete(run_db_operations())
    else:
        loop.run_until_complete(run_db_operations())

    n_sections = sum(1 for _, t, _ in all_signatures if t == "section")
    n_chunks   = sum(1 for _, t, _ in all_signatures if t == "chunk")
    n_visuals  = sum(1 for _, t, _ in all_signatures if t == "visual")

    return {
        "success":          True,
        "sections_created": n_sections,
        "chunks_created":   n_chunks,
        "visuals_created":  n_visuals,
        "total_nodes":      len(upserted_nodes),
        "nodes":            upserted_nodes,
        "tenant_id":        tenant_id,
        "course_id":        course_id,
    }


