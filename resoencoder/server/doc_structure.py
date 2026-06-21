"""
Document structure extraction — Stage 1 completion: tables & formulas.

Plain-text extraction (pypdf / PaddleOCR) collapses tables into word-soup and
mangles equations. This module recovers that structure:

  * Tables  — for text-based PDFs, pdfplumber reads the vector layer and we
              render each table as GitHub-flavoured **Markdown**, so row/column
              relationships survive into the node text. Zero models, zero
              network: works offline immediately.

  * Formulas — rendered-equation *images* need an ML model. We use PaddleX's
               PP-FormulaNet (prefetched like the OCR models, mkldnn disabled on
               Windows). This path is config-gated and degrades gracefully: if
               the models/extras aren't present, formula recognition is skipped
               and the rest of extraction is unaffected.
"""
from __future__ import annotations

import io
import logging
import os
import threading
from typing import List, Optional

logger = logging.getLogger("doc_structure")

# Load torch's DLLs before any paddle import (Windows ordering, see paddle_ocr).
try:  # pragma: no cover
    import torch  # noqa: F401
except Exception:
    pass


def _env_flag(name: str, default: str) -> bool:
    return os.getenv(name, default).strip().lower() not in ("0", "false", "no", "off")


TABLE_EXTRACT_ENABLED = _env_flag("TABLE_EXTRACT_ENABLED", "1")
FORMULA_EXTRACT_ENABLED = _env_flag("FORMULA_EXTRACT_ENABLED", "1")
MAX_TABLES_PER_DOC = int(os.getenv("TABLE_MAX", "30"))


# ---------------------------------------------------------------------------
# Tables (text-based PDFs, via pdfplumber)
# ---------------------------------------------------------------------------
def _looks_like_real_table(rows: List[List[str]]) -> bool:
    """Heuristic guard against false positives (slide layouts, code blocks that
    pdfplumber mis-detects as tables). A real table has multiple columns, a
    consistent column count across rows, and short-ish cell content."""
    if len(rows) < 2:
        return False
    ncols = max(len(r) for r in rows)
    if ncols < 2:
        return False

    # Sparse-grid guard: code blocks / slide layouts that pdfplumber mis-detects
    # spread single tokens across a wide grid, leaving many empty cells. Real
    # tables are densely filled. Reject grids that are >40% empty.
    total_cells = len(rows) * ncols
    empty_cells = sum(1 for r in rows for c in (r + [""] * (ncols - len(r))) if not c)
    if total_cells == 0 or empty_cells / total_cells > 0.35:
        return False

    # A genuine table has a meaningful header row (>= 2 filled cells). Code cells
    # and layout boxes usually have a near-empty first row.
    if len([c for c in rows[0] if c]) < 2:
        return False

    col_counts = [len([c for c in r if c]) for r in rows]
    modal_cols = max(set(col_counts), key=col_counts.count)
    if modal_cols < 2:
        return False
    # At least 60% of rows should share the dominant column count (grid-like).
    consistent = sum(1 for c in col_counts if c == modal_cols)
    if consistent / len(rows) < 0.6:
        return False
    # Reject prose masquerading as a table: any very long cell = not a table cell.
    longest_cell = max((len(c) for r in rows for c in r), default=0)
    if longest_cell > 300:
        return False
    # Need a minimum amount of real content.
    non_empty = sum(1 for r in rows for c in r if c)
    return non_empty >= 4


def _table_to_markdown(table: List[List[Optional[str]]]) -> str:
    """Render a pdfplumber table (list of rows of cells) as a Markdown table,
    or "" if it doesn't look like a genuine table."""
    rows = [
        [(cell or "").strip().replace("\n", " ") for cell in row]
        for row in table
        if row is not None
    ]
    rows = [r for r in rows if any(c for c in r)]  # drop fully-empty rows
    if not _looks_like_real_table(rows):
        return ""

    ncols = max(len(r) for r in rows)
    rows = [r + [""] * (ncols - len(r)) for r in rows]

    header, *body = rows
    lines = [
        "| " + " | ".join(header) + " |",
        "| " + " | ".join(["---"] * ncols) + " |",
    ]
    lines += ["| " + " | ".join(r) + " |" for r in body]
    return "\n".join(lines)


def extract_pdf_tables(content_bytes: bytes, max_tables: int = MAX_TABLES_PER_DOC) -> str:
    """Extract tables from a text-based PDF as Markdown. Returns "" if none / on
    failure (e.g. a scanned PDF with no vector text layer)."""
    if not TABLE_EXTRACT_ENABLED:
        return ""
    blocks: List[str] = []
    try:
        import pdfplumber

        with pdfplumber.open(io.BytesIO(content_bytes)) as pdf:
            for page_no, page in enumerate(pdf.pages):
                if len(blocks) >= max_tables:
                    break
                try:
                    # Require actual ruled grid lines. This is the key to high
                    # precision: real tables have drawn borders, while slide
                    # layouts and code blocks (the common false positives) do not.
                    tables = page.extract_tables(
                        {
                            "vertical_strategy": "lines",
                            "horizontal_strategy": "lines",
                            "snap_tolerance": 3,
                        }
                    )
                except Exception as e:
                    logger.debug(f"table extraction failed on page {page_no}: {e}")
                    continue
                for table in tables:
                    md = _table_to_markdown(table)
                    if md:
                        blocks.append(f"Table (page {page_no + 1}):\n{md}")
                    if len(blocks) >= max_tables:
                        break
    except Exception as e:
        logger.error(f"pdfplumber table extraction failed: {e}")
        return ""

    if blocks:
        logger.info(f"Extracted {len(blocks)} table(s) from PDF.")
    return "\n\n".join(blocks)


# ---------------------------------------------------------------------------
# Formulas (image equations -> LaTeX, via PaddleX PP-FormulaNet)
# ---------------------------------------------------------------------------
_formula_model = None
_formula_failed = False
_formula_lock = threading.Lock()

# Lighter model by default; override with FORMULA_MODEL=PP-FormulaNet_plus-M.
FORMULA_MODEL = os.getenv("FORMULA_MODEL", "PP-FormulaNet-S")


def _get_formula_model():
    """Lazily build the PaddleX formula-recognition predictor (mkldnn off)."""
    global _formula_model, _formula_failed
    if _formula_model is not None or _formula_failed or not FORMULA_EXTRACT_ENABLED:
        return _formula_model
    with _formula_lock:
        if _formula_model is None and not _formula_failed:
            try:
                os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")
                from paddlex import create_model

                logger.info(f"Loading formula model {FORMULA_MODEL} (first use only)...")
                # enable_mkldnn=False: same Windows oneDNN bug as the OCR models.
                _formula_model = create_model(FORMULA_MODEL, enable_mkldnn=False)
                logger.info("Formula model ready.")
            except Exception as e:
                logger.warning(f"Formula model unavailable, skipping formulas: {e}")
                _formula_failed = True
    return _formula_model


def formula_available() -> bool:
    """True if formula recognition can run (extras + model loadable)."""
    if not FORMULA_EXTRACT_ENABLED:
        return False
    try:
        from paddlex import create_model  # noqa: F401
    except Exception:
        return False
    return _get_formula_model() is not None


def recognize_formula_image(image_bytes: bytes) -> str:
    """Recognize a single cropped formula image, returning LaTeX (or "")."""
    model = _get_formula_model()
    if model is None:
        return ""
    try:
        import numpy as np
        from PIL import Image

        img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
        results = list(model.predict(np.asarray(img)))
        if not results:
            return ""
        res = results[0]
        # PaddleX formula result exposes the LaTeX under 'rec_formula'/'rec_text'.
        latex = ""
        if hasattr(res, "get"):
            latex = res.get("rec_formula") or res.get("rec_text") or ""
        if not latex and hasattr(res, "__getitem__"):
            try:
                latex = res["rec_formula"]
            except Exception:
                latex = ""
        return latex.strip() if latex else ""
    except Exception as e:
        logger.warning(f"Formula recognition failed: {e}")
        return ""
