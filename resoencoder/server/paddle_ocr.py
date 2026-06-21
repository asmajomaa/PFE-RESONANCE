"""
Local, zero-cost OCR for image-based documents using PaddleOCR.

This is Stage 1 of the modeling pipeline: turn scanned / image-only PDFs into
text *locally*, without paying for an LLM Vision call. It replaces the expensive
`_ocr_pdf_with_vision` fallback as the primary OCR path; the LLM path remains as
a last-resort fallback only.

IMPORTANT (Windows DLL ordering): PaddlePaddle and PyTorch both bundle their own
OpenMP/MKL runtimes. If `paddle` is imported before `torch`, torch fails to load
its DLLs ("WinError 127 ... shm.dll"). The encoder already imports torch at
server startup, so by request time torch is loaded; we additionally import torch
defensively here *before* paddleocr to guarantee the safe order even if this
module is ever imported in isolation.
"""
from __future__ import annotations

import io
import logging
import os
import threading
from typing import List, Optional

logger = logging.getLogger("paddle_ocr")

# Defensive: ensure torch's DLLs are loaded before paddle's (see module docstring).
try:  # pragma: no cover - environment dependent
    import torch  # noqa: F401
except Exception:  # torch may be absent in some deployments; paddle still works
    pass

# Cap pages per document so a huge scanned PDF can't stall a request.
MAX_OCR_PAGES = int(os.getenv("PADDLE_OCR_MAX_PAGES", "20"))
# Render scale: higher = sharper input to OCR, slower. 2x is a good default.
OCR_RENDER_SCALE = float(os.getenv("PADDLE_OCR_RENDER_SCALE", "2.0"))
OCR_LANG = os.getenv("PADDLE_OCR_LANG", "en")

_ocr_singleton = None
_ocr_lock = threading.Lock()


def _get_ocr():
    """Lazily build a process-wide PaddleOCR instance (model load is expensive)."""
    global _ocr_singleton
    if _ocr_singleton is not None:
        return _ocr_singleton
    with _ocr_lock:
        if _ocr_singleton is None:
            from paddleocr import PaddleOCR  # imported lazily; pulls heavy deps

            # Skip the connectivity probe; models are pre-fetched locally
            # (scripts/prefetch_paddle_models.py) because the network blocks the hosters.
            os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")

            logger.info("Loading PaddleOCR models (first call only)...")
            # Minimal det+rec pipeline: disable doc-orientation / unwarping /
            # textline-orientation so only the two pre-fetched models are needed.
            #
            # enable_mkldnn=False is REQUIRED: paddlepaddle 3.3.1 CPU on Windows
            # raises "ConvertPirAttribute2RuntimeAttribute not support" in the
            # oneDNN (mkldnn) path for the PP-OCRv6 graph. Disabling mkldnn falls
            # back to the native CPU kernels, which work correctly.
            _ocr_singleton = PaddleOCR(
                lang=OCR_LANG,
                enable_mkldnn=False,
                use_doc_orientation_classify=False,
                use_doc_unwarping=False,
                use_textline_orientation=False,
            )
            logger.info("PaddleOCR ready.")
    return _ocr_singleton


def is_available() -> bool:
    """True if PaddleOCR can be imported in this environment."""
    try:
        import paddleocr  # noqa: F401

        return True
    except Exception as e:  # pragma: no cover
        logger.warning(f"PaddleOCR unavailable: {e}")
        return False


def _ocr_image_array(img) -> str:
    """Run OCR on a single numpy image (H, W, 3) and return joined text lines."""
    import numpy as np  # local import; numpy always present with paddle

    ocr = _get_ocr()
    result = ocr.predict(np.asarray(img))
    if not result:
        return ""

    lines: List[str] = []
    # PaddleOCR 3.x .predict returns a list of result objects (one per image),
    # each behaving like a dict with a "rec_texts" list of recognized strings.
    for page in result:
        try:
            texts = page["rec_texts"]
        except (KeyError, TypeError):
            # Fallback for older return shapes: [box, (text, score)] entries.
            texts = []
            for entry in page or []:
                try:
                    texts.append(entry[1][0])
                except (IndexError, TypeError):
                    continue
        for txt in texts:
            if txt and txt.strip():
                lines.append(txt.strip())
    return "\n".join(lines)


def ocr_pdf_bytes(content_bytes: bytes, max_pages: Optional[int] = None) -> str:
    """
    OCR an image-based PDF locally. Renders each page to a bitmap with pypdfium2
    and runs PaddleOCR on it. Returns page-separated text, or "" on failure.
    """
    limit = max_pages if max_pages is not None else MAX_OCR_PAGES
    try:
        import pypdfium2

        pdf = pypdfium2.PdfDocument(content_bytes)
        num_pages = min(len(pdf), limit)
        logger.info(f"PaddleOCR: processing {num_pages} page(s) locally.")

        transcriptions: List[str] = []
        for i in range(num_pages):
            try:
                page = pdf[i]
                bitmap = page.render(scale=OCR_RENDER_SCALE)
                pil_image = bitmap.to_pil().convert("RGB")
                text = _ocr_image_array(pil_image)
                if text:
                    transcriptions.append(text)
            except Exception as e:  # one bad page shouldn't kill the whole doc
                logger.error(f"PaddleOCR failed on page {i}: {e}")
        return "\n\n--- Page Break ---\n\n".join(transcriptions)
    except Exception as e:
        logger.error(f"PaddleOCR PDF processing failed: {e}")
        return ""


def ocr_image_bytes(content_bytes: bytes) -> str:
    """OCR a standalone image file (PNG/JPG/etc.) locally."""
    try:
        from PIL import Image

        img = Image.open(io.BytesIO(content_bytes)).convert("RGB")
        return _ocr_image_array(img)
    except Exception as e:
        logger.error(f"PaddleOCR image processing failed: {e}")
        return ""
