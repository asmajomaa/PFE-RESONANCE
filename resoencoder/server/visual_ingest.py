"""
Visual / image content ingestion — Stage 4 of the modeling pipeline.

Until now, images embedded inside uploaded documents were dropped: only the text
was embedded into the resonance graph. This module closes that gap.

Flow (all local, ZERO paid-LLM calls):
  1. Extract embedded raster images from a PDF (pypdf `page.images`).
  2. Caption each image locally, with a graceful fallback chain:
       a) Qwen2.5-VL-3B-Instruct (cached) — a real pedagogical caption.
       b) PaddleOCR text — for diagrams/charts whose meaning is in their labels.
       c) A positional placeholder — so a figure is never silently lost.
  3. Encode the caption through the normal engine pipeline, creating a node with
     ``source_type='visual'`` that lives in the SAME resonance text-space as the
     concept nodes (this mirrors the Celery path's design intent).
  4. Link each visual node to its top-K nearest concept nodes with explicit
     ``ILLUSTRATES`` typed edges (same scope only), mirroring the Neo4j adapter's
     ``(visual)-[:ILLUSTRATES]->(concept)`` semantics.

Everything is gated behind ``VISUAL_INGEST_ENABLED`` (default on) and the heavy
VLM is loaded lazily, so there is no cost when a document has no images.
"""
from __future__ import annotations

import io
import logging
import os
import tempfile
import threading
from typing import Any, Dict, List, Optional

import numpy as np

logger = logging.getLogger("visual_ingest")

# Load torch's DLLs before any paddle import happens elsewhere (Windows ordering).
try:  # pragma: no cover - environment dependent
    import torch  # noqa: F401
except Exception:
    pass


def _env_flag(name: str, default: str) -> bool:
    return os.getenv(name, default).strip().lower() not in ("0", "false", "no", "off")


VISUAL_INGEST_ENABLED = _env_flag("VISUAL_INGEST_ENABLED", "1")
# Skip tiny images (logos, bullets, rules) that carry no pedagogical content.
MIN_IMAGE_DIM = int(os.getenv("VISUAL_MIN_DIM", "120"))
MAX_IMAGES_PER_DOC = int(os.getenv("VISUAL_MAX_IMAGES", "12"))
ILLUSTRATES_TOP_K = int(os.getenv("VISUAL_ILLUSTRATES_K", "3"))
# Allow disabling the heavy VLM independently (OCR-only captioning).
VLM_CAPTION_ENABLED = _env_flag("VISUAL_VLM_ENABLED", "1")
# Speed guard: at most this many images per document may use the heavy VLM; the
# rest fall back to OCR/placeholder so an image-heavy upload can't stall ingestion.
VLM_MAX_PER_DOC = int(os.getenv("VISUAL_VLM_MAX_PER_DOC", "6"))
# Quantization for the VLM. Default None (full bf16, ~6GB) because the 4-bit
# path needs bitsandbytes, which isn't installed and is fragile on Windows.
# Set VISUAL_VLM_QUANT=4bit only if bitsandbytes is available.
VLM_QUANTIZATION = os.getenv("VISUAL_VLM_QUANT", "none").strip().lower()
_VLM_QUANT = None if VLM_QUANTIZATION in ("none", "", "0", "off") else VLM_QUANTIZATION

_vlm = None
_vlm_failed = False
_vlm_lock = threading.Lock()


def is_enabled() -> bool:
    return VISUAL_INGEST_ENABLED


def _get_vlm():
    """Lazily build the Qwen-VL captioner; remember failure so we don't retry."""
    global _vlm, _vlm_failed
    if _vlm is not None or _vlm_failed or not VLM_CAPTION_ENABLED:
        return _vlm
    with _vlm_lock:
        if _vlm is None and not _vlm_failed:
            try:
                from resoencoder.core.vlm_reasoner import QwenVLReasoner

                logger.info(
                    f"Loading Qwen-VL captioner (quant={_VLM_QUANT or 'none/bf16'}, "
                    f"first visual ingest only)..."
                )
                _vlm = QwenVLReasoner(quantization=_VLM_QUANT)
                # Force the load now so a failure (e.g. OOM / missing shard) is
                # caught here and we fall back to OCR captioning cleanly.
                _vlm._ensure_model()
                if not getattr(_vlm, "_initialized", False):
                    raise RuntimeError("VLM model did not initialize")
            except Exception as e:
                logger.warning(f"VLM captioner unavailable, will use OCR fallback: {e}")
                _vlm_failed = True
    return _vlm


# ---------------------------------------------------------------------------
# 1. Image extraction
# ---------------------------------------------------------------------------
def extract_pdf_images(
    content_bytes: bytes,
    max_images: int = MAX_IMAGES_PER_DOC,
    min_dim: int = MIN_IMAGE_DIM,
) -> List[Dict[str, Any]]:
    """Extract embedded raster images from a PDF.

    Returns a list of {bytes, page, name, width, height}. Tiny images and
    duplicates (by raw-byte hash) are skipped.
    """
    out: List[Dict[str, Any]] = []
    seen_hashes: set = set()
    try:
        from pypdf import PdfReader
        from PIL import Image

        reader = PdfReader(io.BytesIO(content_bytes))
        for page_no, page in enumerate(reader.pages):
            try:
                page_images = page.images
            except Exception as e:
                logger.debug(f"page {page_no}: image listing failed: {e}")
                continue
            for img in page_images:
                if len(out) >= max_images:
                    return out
                try:
                    data = img.data
                    h = hash(data)
                    if h in seen_hashes:
                        continue
                    pil = Image.open(io.BytesIO(data))
                    w, ht = pil.size
                    if w < min_dim or ht < min_dim:
                        continue
                    seen_hashes.add(h)
                    out.append(
                        {
                            "bytes": data,
                            "page": page_no,
                            "name": getattr(img, "name", f"img_{page_no}_{len(out)}"),
                            "width": w,
                            "height": ht,
                        }
                    )
                except Exception as e:
                    logger.debug(f"page {page_no}: skip one image: {e}")
    except Exception as e:
        logger.error(f"PDF image extraction failed: {e}")
    return out


# ---------------------------------------------------------------------------
# 2. Captioning (VLM -> OCR -> placeholder)
# ---------------------------------------------------------------------------
_LATEX_HINTS = ("\\frac", "\\sum", "\\int", "\\sqrt", "\\alpha", "\\beta", "\\partial",
                "\\cdot", "\\times", "^{", "_{", "\\le", "\\ge", "\\infty", "\\nabla")


def _looks_like_latex(s: str) -> bool:
    """Heuristic: does a formula model's output look like a genuine equation
    rather than garbage produced from a non-formula image?"""
    if not s or len(s) > 400:
        return False
    if any(h in s for h in _LATEX_HINTS):
        return True
    # Short string with clear math operators counts too.
    return len(s) <= 120 and any(op in s for op in ("=", "^", "_")) and any(c.isalnum() for c in s)


def caption_image_bytes(image_bytes: bytes, allow_vlm: bool = True,
                        allow_formula: bool = True) -> str:
    """Best-effort local caption for a single image. Returns "" if nothing
    meaningful could be produced (caller supplies a placeholder).

    ``allow_vlm`` lets the caller cap the heavy VLM per document (speed guard):
    when False, captioning uses only OCR / formula recognition.

    ``allow_formula`` gates the PP-FormulaNet model (27s first-load + per-image
    inference). Set False during the fast pass so the build returns quickly;
    the background task can re-run with allow_formula=True."""
    tmp_path: Optional[str] = None
    try:
        from PIL import Image

        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tf:
            Image.open(io.BytesIO(image_bytes)).convert("RGB").save(tf, format="PNG")
            tmp_path = tf.name

        # a) OCR first. A diagram/chart with labels reads as substantial text —
        # use it directly. This MUST come before formula recognition, which
        # otherwise mis-fires on text-bearing diagrams and returns garbage LaTeX.
        ocr_text = ""
        try:
            from resoencoder.server import paddle_ocr

            if paddle_ocr.is_available():
                ocr_text = (paddle_ocr.ocr_image_bytes(image_bytes) or "").strip()
        except Exception as e:
            logger.warning(f"OCR caption step failed: {e}")

        # "Substantial" = clearly a labelled figure (not a bare equation), so
        # prefer the human-readable text over formula recognition.
        if len(ocr_text) >= 20 and len(ocr_text.split()) >= 3:
            return f"Figure containing the following text: {ocr_text}"

        # b) Formula recognition — only when OCR yields little text (likely a bare
        # rendered equation). Guarded against garbage output. Skipped in the fast
        # pass (allow_formula=False) so the 27s model load doesn't block the build.
        if allow_formula:
            try:
                from resoencoder.server import doc_structure
                if doc_structure.FORMULA_EXTRACT_ENABLED and doc_structure.formula_available():
                    latex = doc_structure.recognize_formula_image(image_bytes)
                    if _looks_like_latex(latex):
                        return f"Formula (LaTeX): {latex}"
            except Exception as e:
                logger.debug(f"Formula recognition skipped: {e}")

        # c) VLM caption (heuristic placeholder starts with "[Figure"/"[Visual block").
        # Skipped when the per-doc VLM budget is exhausted (speed guard).
        vlm = _get_vlm() if allow_vlm else None
        if vlm is not None:
            try:
                cap = (vlm.caption(tmp_path) or "").strip()
                is_placeholder = cap.startswith("[Figure") or cap.startswith("[Visual block")
                if cap and len(cap) > 12 and not is_placeholder:
                    return cap
            except Exception as e:
                logger.warning(f"VLM caption failed: {e}")

        # d) Any short OCR text is better than nothing.
        if ocr_text and len(ocr_text) > 8:
            return f"Figure containing the following text: {ocr_text}"
    except Exception as e:
        logger.error(f"caption_image_bytes failed: {e}")
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.unlink(tmp_path)
            except Exception:
                pass
    return ""


# ---------------------------------------------------------------------------
# 3 + 4. Visual node creation + ILLUSTRATES linking
# ---------------------------------------------------------------------------
def _link_illustrates(engine, visual_id: int, scope: Optional[str], top_k: int) -> int:
    """Link a visual node to its top-K nearest concept (non-visual) nodes in the
    same scope with ILLUSTRATES edges. Returns the number of edges created."""
    graph = engine.graph
    node = graph.get_node(visual_id)
    if not node:
        return 0
    embedding = node.get("embedding")
    if embedding is None:
        return 0

    # Over-fetch, then filter out visual nodes / other scopes.
    candidates = graph.query(embedding, top_k=max(top_k * 4, top_k + 2))
    linked = 0
    for cand_id, score in candidates:
        cand_id = int(cand_id)
        if cand_id == visual_id:
            continue
        cmeta = graph.metadata[cand_id] if cand_id < len(graph.metadata) else {}
        if cmeta.get("source_type") == "visual" or cmeta.get("node_type") == "visual":
            continue
        if scope is not None:
            cand_scope = cmeta.get("scope") or (cmeta.get("rooms") or [None])[0]
            if cand_scope != scope:
                continue
        if graph.add_relation_edge(visual_id, cand_id, "ILLUSTRATES", float(score)):
            linked += 1
        if linked >= top_k:
            break
    return linked


def ingest_pdf_visuals(
    engine,
    content_bytes: bytes,
    base_metadata: Dict[str, Any],
    scope: Optional[str] = None,
    room_id: Optional[str] = None,
    defer_vlm: bool = False,
    pending_out: Optional[list] = None,
) -> List[int]:
    """Extract, caption, and ingest every embedded image in a PDF as a visual
    node, linking each to its most relevant concepts. Returns the new node IDs.

    Safe to call on any file: if it's not a PDF or has no images, returns [].

    ``defer_vlm``: do a FAST pass (OCR/formula/placeholder, no heavy VLM) so the
    graph build returns quickly, and append (node_id, image_bytes) for label-free
    images to ``pending_out`` so the caller can upgrade those captions with the
    VLM in a background task (see ``upgrade_visual_captions_vlm``)."""
    if not VISUAL_INGEST_ENABLED:
        return []

    filename = base_metadata.get("filename", "document")
    try:
        images = extract_pdf_images(content_bytes)
    except Exception as e:
        logger.error(f"Visual ingest aborted for '{filename}': {e}")
        return []

    if not images:
        return []

    logger.info(f"Visual ingest: {len(images)} image(s) found in '{filename}'.")
    visual_ids: List[int] = []

    for i, img in enumerate(images):
        # Fast pass: when deferring, skip BOTH the formula model (27s load) and
        # the VLM — OCR-only so the build returns in seconds. The background
        # task runs the full rich chain (formula → VLM) afterwards.
        allow_vlm_inline = (not defer_vlm) and (i < VLM_MAX_PER_DOC)
        allow_formula_inline = not defer_vlm
        caption = caption_image_bytes(
            img["bytes"],
            allow_vlm=allow_vlm_inline,
            allow_formula=allow_formula_inline,
        )
        needs_upgrade = False
        if not caption:
            caption = (
                f"Figure {i + 1} on page {img['page'] + 1} of {filename} "
                f"(no extractable caption text)."
            )
            # Label-free image: queue for background upgrade (formula → VLM).
            needs_upgrade = defer_vlm
        elif defer_vlm:
            # Even images that got an OCR caption may benefit from formula
            # recognition or a richer VLM caption. Queue them too.
            needs_upgrade = True

        meta = dict(base_metadata)
        meta.update(
            {
                "node_type": "visual",
                "source_type": "visual",
                "title": f"Figure {i + 1} (p.{img['page'] + 1})",
                "section_title": f"Figure {i + 1} (p.{img['page'] + 1})",
                "image_page": img["page"] + 1,
                "image_index": i,
                "image_name": img["name"],
                "image_width": img["width"],
                "image_height": img["height"],
                "caption": caption,
            }
        )
        if scope:
            meta["scope"] = scope

        try:
            vid = engine.ingest_text(caption, meta)
            visual_ids.append(vid)
            n_links = _link_illustrates(engine, vid, scope=scope, top_k=ILLUSTRATES_TOP_K)
            logger.info(
                f"Visual node {vid} created (page {img['page'] + 1}) "
                f"-> {n_links} ILLUSTRATES edge(s)."
            )
            # Queue for background caption upgrade (formula → VLM, capped).
            if (needs_upgrade and pending_out is not None
                    and len(pending_out) < VLM_MAX_PER_DOC):
                pending_out.append((vid, img["bytes"], caption))
        except Exception as e:
            logger.error(f"Visual node ingest failed for image {i}: {e}")

    # Tag visual nodes to the room so they share the resoclass scope fence,
    # exactly like the section nodes (the /upload path tags post-hoc).
    if room_id and visual_ids:
        try:
            engine.tag_nodes([str(v) for v in visual_ids], room_id)
        except Exception as e:
            logger.warning(f"Room tagging failed for visual nodes: {e}")

    return visual_ids


def upgrade_visual_captions_background(
    engine, pending: list, save_dir: Optional[str] = None,
) -> int:
    """Background pass: upgrade fast-pass OCR-only captions with the full rich
    chain (formula recognition → VLM). Runs AFTER the build response has been
    sent so neither the 27s formula model nor the 6 GB VLM blocks graph
    construction. Updates node metadata in place and saves once at the end.

    ``pending`` is a list of ``(node_id, image_bytes, fast_caption)`` produced by
    ``ingest_pdf_visuals(defer_vlm=True, pending_out=...)``."""
    if not pending:
        return 0

    updated = 0
    for entry in pending:
        nid, image_bytes = entry[0], entry[1]
        fast_caption = entry[2] if len(entry) > 2 else ""
        try:
            # Run the FULL caption chain: OCR → formula → VLM (allow both).
            rich = caption_image_bytes(image_bytes, allow_vlm=True, allow_formula=True)
            if not rich or rich == fast_caption:
                continue  # no improvement over the fast-pass caption
            if 0 <= nid < len(engine.graph.metadata):
                engine.graph.metadata[nid]["caption"] = rich
                # Keep the nx cache (what /graph serves) consistent.
                if nid in engine.graph._nx_graph.nodes:
                    engine.graph._nx_graph.nodes[nid]["metadata"] = engine.graph.metadata[nid]
                updated += 1
        except Exception as e:
            logger.warning(f"Background caption upgrade failed for node {nid}: {e}")

    if updated:
        try:
            engine.save(save_dir or engine.graph.config.save_dir)
        except Exception as e:
            logger.warning(f"Graph save after caption upgrade failed: {e}")
    logger.info(f"Background caption upgrade: refined {updated}/{len(pending)} visual node(s).")
    return updated


# Backwards-compat alias for any callers still using the old name.
upgrade_visual_captions_vlm = upgrade_visual_captions_background


# =============================================================================
# Concept-centric model: a node is a CONCEPT; images/formulas are ATTRIBUTES of
# the concept they belong to — NOT separate nodes. These functions attach a
# document's figures to the most relevant concept (section) node instead of
# creating visual nodes + ILLUSTRATES edges.
# =============================================================================
def _best_concept_node(engine, caption: str, candidate_ids: List[int]) -> Optional[int]:
    """Pick the concept node (from this document's sections) whose embedding is
    most similar to the figure caption — i.e. the concept the figure belongs to."""
    if not candidate_ids:
        return None
    try:
        q = np.asarray(engine.encoder.text_model.encode(caption), dtype=np.float32).ravel()
        q = q / (np.linalg.norm(q) + 1e-9)
    except Exception:
        return candidate_ids[0]
    best, best_s = candidate_ids[0], -9.0
    for nid in candidate_ids:
        if nid < 0 or nid >= len(engine.graph.embeddings):
            continue
        v = np.asarray(engine.graph.embeddings[nid], dtype=np.float32).ravel()
        m = min(len(q), len(v))
        s = float(np.dot(q[:m], v[:m]) / (np.linalg.norm(v[:m]) + 1e-9))
        if s > best_s:
            best_s, best = s, nid
    return best


def _attach_figure(engine, nid: int, fig: Dict[str, Any]) -> int:
    """Attach a figure to a concept node: append to metadata['figures'] and fold
    its caption into the concept's text so retrieval/embedding context include it.
    Returns the figure's index within metadata['figures']."""
    meta = engine.graph.metadata[nid]
    figs = meta.setdefault("figures", [])
    figs.append(fig)
    cap = (fig.get("caption") or "").strip()
    if cap:
        meta["_raw_text"] = ((meta.get("_raw_text") or "") + f"\n\n[Figure: {cap}]").strip()
    if nid in engine.graph._nx_graph.nodes:
        engine.graph._nx_graph.nodes[nid]["metadata"] = meta
    return len(figs) - 1


def attach_pdf_figures_to_concepts(
    engine,
    content_bytes: bytes,
    base_metadata: Dict[str, Any],
    candidate_node_ids: List[int],
    defer_vlm: bool = False,
    pending_out: Optional[list] = None,
) -> int:
    """Extract a PDF's images, caption them, and ATTACH each to the most relevant
    concept node (from this document's own section nodes). NO visual nodes, NO
    ILLUSTRATES edges. Returns the number of figures attached.

    ``defer_vlm``: fast OCR-only pass; queue (node_id, image_bytes, fig_index,
    fast_caption) to ``pending_out`` for a background VLM/formula upgrade."""
    if not VISUAL_INGEST_ENABLED or not candidate_node_ids:
        return 0
    filename = base_metadata.get("filename", "document")
    try:
        images = extract_pdf_images(content_bytes)
    except Exception as e:
        logger.error(f"Figure extraction aborted for '{filename}': {e}")
        return 0
    if not images:
        return 0

    logger.info(
        f"Figure attach: {len(images)} image(s) in '{filename}' "
        f"-> {len(candidate_node_ids)} concept node(s)."
    )
    attached = 0
    for i, img in enumerate(images):
        allow_vlm_inline = (not defer_vlm) and (i < VLM_MAX_PER_DOC)
        allow_formula_inline = not defer_vlm
        caption = caption_image_bytes(
            img["bytes"], allow_vlm=allow_vlm_inline, allow_formula=allow_formula_inline
        )
        if not caption:
            caption = f"Figure on page {img['page'] + 1} (no extractable text)."

        nid = _best_concept_node(engine, caption, candidate_node_ids)
        if nid is None:
            continue
        fig = {
            "caption": caption,
            "page": img["page"] + 1,
            "index": i,
            "width": img["width"],
            "height": img["height"],
            "kind": "formula" if caption.startswith("Formula") else "figure",
        }
        try:
            fidx = _attach_figure(engine, nid, fig)
            attached += 1
            if defer_vlm and pending_out is not None and len(pending_out) < VLM_MAX_PER_DOC:
                pending_out.append((nid, img["bytes"], fidx, caption))
        except Exception as e:
            logger.error(f"Figure attach failed for image {i}: {e}")
    return attached


def upgrade_figure_captions_background(engine, pending: list, save_dir: Optional[str] = None) -> int:
    """Background: upgrade fast OCR figure captions with the rich chain (formula →
    VLM) and update the OWNING concept node's metadata['figures'] in place.

    ``pending``: list of ``(node_id, image_bytes, fig_index, fast_caption)``."""
    if not pending:
        return 0
    updated = 0
    for entry in pending:
        try:
            nid, image_bytes, fidx, fast_caption = entry[0], entry[1], entry[2], entry[3]
            rich = caption_image_bytes(image_bytes, allow_vlm=True, allow_formula=True)
            if not rich or rich == fast_caption:
                continue
            if not (0 <= nid < len(engine.graph.metadata)):
                continue
            meta = engine.graph.metadata[nid]
            figs = meta.get("figures") or []
            if not (0 <= fidx < len(figs)):
                continue
            figs[fidx]["caption"] = rich
            figs[fidx]["kind"] = "formula" if rich.startswith("Formula") else "figure"
            if fast_caption and meta.get("_raw_text"):
                meta["_raw_text"] = meta["_raw_text"].replace(
                    f"[Figure: {fast_caption}]", f"[Figure: {rich}]"
                )
            if nid in engine.graph._nx_graph.nodes:
                engine.graph._nx_graph.nodes[nid]["metadata"] = meta
            updated += 1
        except Exception as e:
            logger.warning(f"Figure caption upgrade failed: {e}")
    if updated:
        try:
            engine.save(save_dir or engine.graph.config.save_dir)
        except Exception as e:
            logger.warning(f"Save after figure upgrade failed: {e}")
    logger.info(f"Background figure upgrade: refined {updated}/{len(pending)} figure(s).")
    return updated
