"""
resoencoder/utils/document_parser.py
====================================
Enhanced document‑parsing utilities.

- Detects sections in plain text and PDFs using configurable heading patterns.
- Extracts and deduplicates images from PDFs.
- Returns a uniform list of content blocks with metadata (page, dimensions, etc.).
- No imports of Celery, Neo4j, Redis, PyTorch, or any ML library.
- Optional OCR hook available but requires extra dependencies.

Public API:
    parse_sections_from_text(text, ...) -> List[Dict]
    extract_document_blocks(file_path, ...) -> List[Dict]
    parse_document(file_path, ...) -> (List[Dict], Dict[str, Any])  # (blocks, metadata)
"""

import hashlib
import io
import logging
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger("document_parser")


# ─────────────────────────────────────────────────────────────────────────────
# Configurable heading patterns
# ─────────────────────────────────────────────────────────────────────────────
# Each pattern must contain exactly one capturing group for the heading text.
DEFAULT_HEADING_PATTERNS = [
    # Numeric: "1.2 What is ML", "3.0.1 Introduction"
    re.compile(r"^(\d+(?:\.\d+)*\.?\s+[^\n]{3,})$"),
    # Markdown: "## What is ML"
    re.compile(r"^(#{1,3}\s+[^\n]{3,})$"),
    # Chapter / Chapitre: "Chapter 1: Intro", "Chapitre 5 Services AWS"
    re.compile(r"^((?:chapter|chapitre)\s+\d+[:\s][^\n]{2,})$", re.IGNORECASE),
    # Part / Appendix / Section: "Part I: Title", "Appendix A Title", "Section 2.1: Overview"
    re.compile(r"^((?:part|partie|appendix|annexe|section)\s+[^\n]{2,})$", re.IGNORECASE),
    # Standalone short title line (slide-deck headings like "Introduction", "Conclusion",
    # "Services de Calcul AWS"): 1–8 words, starts uppercase, no terminal punctuation.
    re.compile(r"^([A-ZÀ-Ý][^\n.!?:;]{2,60})$"),
]

# ─────────────────────────────────────────────────────────────────────────────
# Noise/boilerplate filtering (lecture-slide PDFs repeat author/institution lines
# and bare slide numbers on every page; these pollute titles and embeddings).
# ─────────────────────────────────────────────────────────────────────────────
_NOISE_LINE_PATTERNS = [
    re.compile(r"^\s*\d{1,4}\s*$"),                       # bare slide/page number: "127"
    re.compile(r"^\s*[\W_]+\s*$"),                        # only symbols (e.g. wingding glyphs)
    re.compile(r"\b[\w.+-]+@[\w.-]+\.\w+\b"),             # email lines
    re.compile(r"^\s*(?:au\.?|a\.?u\.?)\s*\d{4}", re.I),  # "AU. 2025 - 2026"
    re.compile(r"^\s*(?:dr|pr|m|mme|mr)\.\s+[A-ZÀ-Ý]", re.I),  # "Dr. Naoufel KHAYATI ..."
    re.compile(r"\bcours\s*[«»\"']", re.I),               # 'Cours « ... »' header band
    re.compile(r"^\s*(?:isimm|eniso|université|universit)", re.I),  # institution lines
]

# Honour common abbreviations so "Dr. Naoufel" is not split as a sentence boundary.
_ABBREV = ("dr", "pr", "mr", "mme", "m", "fig", "ex", "cf", "etc", "vs", "no", "al")


def _is_noise_line(line: str) -> bool:
    s = line.strip()
    if not s:
        return False  # blank lines are structural, handled separately
    return any(p.search(s) for p in _NOISE_LINE_PATTERNS)


def _strip_noise(text: str) -> str:
    """Drop boilerplate/page-number/author lines so titles and embeddings stay clean."""
    kept = [ln for ln in text.splitlines() if not _is_noise_line(ln)]
    return "\n".join(kept)

# Minimum image dimensions / size to keep
_MIN_IMAGE_WIDTH = 100
_MIN_IMAGE_HEIGHT = 100
_MIN_IMAGE_BYTES = 5_000  # ~5 KB


def _words(text: str) -> int:
    """Rough word count (token proxy)."""
    return len(text.split())


def _clean_title(raw: str, max_words: int = 9) -> str:
    """Strip heading markers (#, numbering, Chapter/Section/Part) into a clean concept name."""
    t = (raw or "").strip()
    t = re.sub(r"^#{1,6}\s*", "", t)                                  # markdown ###
    t = re.sub(r"^\d+(?:\.\d+)*\.?\s+", "", t)                         # 1.2 / 3.0.1 / 1.
    t = re.sub(r"^(?:chapter|chapitre|section|part|partie|appendix|annexe)\s+[\w.]+[:\s\-–—]+", "", t, flags=re.IGNORECASE)
    t = t.strip(" :-–—#\t").strip()
    if not t:
        return "Untitled"
    words = t.split()
    return " ".join(words[:max_words]) if len(words) > max_words else t


def _split_sentence(text: str) -> str:
    """First sentence, treating known abbreviations (Dr., Fig., etc.) as non-terminal."""
    text = (text or "").strip()
    for m in re.finditer(r"[.!?]\s", text):
        prev = re.findall(r"(\w+)\.?$", text[:m.start() + 1])
        token = prev[-1].lower() if prev else ""
        if token in _ABBREV:
            continue
        return text[:m.start() + 1].strip()
    return text


def _title_from_body(body: str, max_words: int = 8) -> str:
    """Derive a concept name from the first meaningful (non-noise) line/sentence."""
    for ln in (body or "").splitlines():
        if ln.strip() and not _is_noise_line(ln):
            body = ln.strip() + "\n" + body
            break
    first = _split_sentence(body)
    title = " ".join(first.split()[:max_words]).strip(" .,:;–—-«»\"'")
    return title or "Untitled"


# ─────────────────────────────────────────────────────────────────────────────
# Text section parsing (improved)
# ─────────────────────────────────────────────────────────────────────────────
def parse_sections_from_text(
    text: str,
    max_chunk_words: int = 400,
    min_section_words: int = 30,
    heading_patterns: Optional[List[re.Pattern]] = None,
) -> List[Dict[str, Any]]:
    """
    Parse text into section dicts.

    Args:
        text:               Document text.
        max_chunk_words:    Max words per sub‑chunk.
        min_section_words:  Shorter sections are merged into the next one
                            (or previous if it's the last).
        heading_patterns:   Optional list of compiled regex patterns;
                            defaults to ``DEFAULT_HEADING_PATTERNS``.

    Returns:
        List of dicts with keys ``title``, ``body``, ``source_type``.
    """
    if heading_patterns is None:
        heading_patterns = DEFAULT_HEADING_PATTERNS

    text = _strip_noise(text)   # drop slide numbers / author / institution boilerplate
    lines = text.splitlines()
    sections: List[Dict[str, Any]] = []
    current_title: Optional[str] = None   # None => no heading seen yet; derive from body
    current_body_lines: List[str] = []

    def _flush(title: Optional[str], body_lines: List[str]) -> None:
        body = "\n".join(body_lines).strip()
        if not body:
            return
        clean = _clean_title(title) if title else _title_from_body(body)
        sections.append({
            "title": clean,
            "body": body,
            "source_type": "text",
        })

    for line in lines:
        stripped = line.strip()
        is_heading = False
        for pattern in heading_patterns:
            m = pattern.match(stripped)
            if m:
                is_heading = True
                _flush(current_title, current_body_lines)
                current_title = stripped
                current_body_lines = []
                break
        if not is_heading:
            current_body_lines.append(line)

    _flush(current_title, current_body_lines)

    # Merge micro‑sections (forward merging for the first, backward otherwise)
    merged: List[Dict[str, Any]] = []
    for i, sec in enumerate(sections):
        if _words(sec["body"]) < min_section_words:
            if i == 0 and len(sections) > 1:
                # merge into next
                sections[i + 1]["body"] = sec["body"] + "\n\n" + sections[i + 1]["body"]
                continue
            elif i > 0 and merged:
                # merge into previous
                merged[-1]["body"] += "\n\n" + sec["body"]
                continue
        merged.append(sec)

    if not merged:
        body = text.strip()
        if body:
            merged.append({"title": _title_from_body(body), "body": body, "source_type": "text"})

    # ── Sub‑chunk large bodies ──
    finalised: List[Dict[str, Any]] = []
    for sec in merged:
        body = sec["body"]
        if _words(body) <= max_chunk_words:
            finalised.append(sec)
            continue
        # split at paragraph boundaries
        paragraphs = [p.strip() for p in body.split("\n\n") if p.strip()]
        chunks = _chunk_paragraphs(paragraphs, max_chunk_words)
        for idx, chunk_text in enumerate(chunks):
            title = f"{sec['title']} (part {idx + 1})" if len(chunks) > 1 else sec["title"]
            finalised.append({
                "title": title,
                "body": chunk_text,
                "source_type": "text",
            })
    return finalised


def _chunk_paragraphs(paragraphs: List[str], max_words: int) -> List[str]:
    """
    Group paragraphs into chunks ≤ max_words.  If a single paragraph is larger
    than max_words, split it at sentence boundaries (``. ``, ``! ``, ``? ``).
    """
    chunks: List[str] = []
    current_paras: List[str] = []
    current_len = 0

    for para in paragraphs:
        wc = _words(para)
        # If adding this paragraph would exceed the limit, flush current
        if current_paras and current_len + wc > max_words:
            chunks.append("\n\n".join(current_paras))
            current_paras = []
            current_len = 0

        if wc <= max_words:
            current_paras.append(para)
            current_len += wc
        else:
            # Paragraph is huge: split into sentences
            sentences = re.split(r"(?<=[.!?])\s+", para)
            for sent in sentences:
                sent_wc = _words(sent)
                if current_paras and current_len + sent_wc > max_words:
                    chunks.append("\n\n".join(current_paras))
                    current_paras = []
                    current_len = 0
                if sent_wc > max_words:
                    # Sentence still too big – brute force split every max_words
                    words = sent.split()
                    for i in range(0, len(words), max_words):
                        chunk_text = " ".join(words[i:i + max_words])
                        chunks.append(chunk_text)
                    current_paras = []
                    current_len = 0
                else:
                    current_paras.append(sent)
                    current_len += sent_wc

    if current_paras:
        chunks.append("\n\n".join(current_paras))
    return chunks


# ─────────────────────────────────────────────────────────────────────────────
# PDF / file block extraction (enhanced)
# ─────────────────────────────────────────────────────────────────────────────
def extract_document_blocks(
    file_path: Path,
    extract_images: bool = True,
    image_output_dir: Optional[Path] = None,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """
    Read a file and return (blocks, metadata).

    Blocks are one of:
        - ``{"type": "text", "content": str, "page": int}``
        - ``{"type": "image", "content": str (file path), "page": int,
             "path": str, "width": int, "height": int}``

    Metadata dict contains keys like ``title``, ``author``, ``creator``,
    extracted from the document properties (PDF only).  For plain text
    files the dict is empty.
    """
    suffix = file_path.suffix.lower()
    if suffix == ".pdf":
        return _extract_pdf_blocks(file_path, extract_images, image_output_dir)
    elif suffix in (".txt", ".md", ".mdx"):
        text = file_path.read_text(encoding="utf-8", errors="ignore")
        return [{"type": "text", "content": text, "page": 1}], {}
    else:
        raise ValueError(f"Unsupported file format: {suffix}")


# Deduplication cache – static across calls to avoid re‑saving identical images
_IMAGE_HASHES: Dict[str, Path] = {}


def _extract_pdf_blocks(
    file_path: Path,
    extract_images: bool,
    image_output_dir: Optional[Path],
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """Extract text and images from a PDF using pypdf (or pdfplumber)."""
    blocks: List[Dict[str, Any]] = []
    metadata: Dict[str, Any] = {}

    # Try pdfplumber first (better image extraction), fallback to pypdf
    reader = None
    use_plumber = False
    try:
        import pdfplumber
        pdf = pdfplumber.open(str(file_path))
        use_plumber = True
    except ImportError:
        logger.info("pdfplumber not available, falling back to pypdf.")
        try:
            from pypdf import PdfReader
            reader = PdfReader(str(file_path))
        except ImportError:
            logger.error("Neither pdfplumber nor pypdf is installed. Cannot process PDF.")
            return [], {}
    except Exception as e:
        logger.warning("pdfplumber failed to open PDF: %s. Trying pypdf.", e)
        try:
            from pypdf import PdfReader
            reader = PdfReader(str(file_path))
        except ImportError:
            logger.error("pypdf not installed. Aborting.")
            return [], {}

    # ── Text extraction ──────────────────────────────────────────────
    if use_plumber:
        pdf = pdf  # type: ignore
        for page_idx, page in enumerate(pdf.pages):
            text = page.extract_text()
            if text and text.strip():
                blocks.append({"type": "text", "content": text.strip(), "page": page_idx + 1})
        # metadata (do NOT close yet — image extraction still needs the handle)
        metadata = pdf.metadata or {}
    elif reader:
        metadata = reader.metadata or {}
        for page_idx, page in enumerate(reader.pages):
            try:
                text = page.extract_text()
                if text and text.strip():
                    blocks.append({"type": "text", "content": text.strip(), "page": page_idx + 1})
            except Exception as e:
                logger.warning("Text extraction failed on page %d: %s", page_idx + 1, e)

    # ── Image extraction ─────────────────────────────────────────────
    if not extract_images:
        if use_plumber:
            pdf.close()  # type: ignore
        return blocks, metadata

    # Set up output directory
    if image_output_dir is None:
        image_output_dir = file_path.parent / ".extracted_images" / file_path.stem
    image_output_dir.mkdir(parents=True, exist_ok=True)

    # For pdfplumber we iterate over page images; for pypdf we use page.images
    if use_plumber:
        pdf = pdf  # type: ignore
        for page_idx, page in enumerate(pdf.pages):
            try:
                for img_info in page.images:
                    raw_bytes = img_info["stream"].get_data()
                    if len(raw_bytes) < _MIN_IMAGE_BYTES:
                        continue
                    w = img_info.get("width", 0)
                    h = img_info.get("height", 0)
                    if w >= _MIN_IMAGE_WIDTH and h >= _MIN_IMAGE_HEIGHT:
                        save_and_append(blocks, image_output_dir, raw_bytes, page_idx, w, h)
            except Exception as e:
                logger.warning("Image extraction (plumber) page %d: %s", page_idx + 1, e)
        pdf.close()
    elif reader:
        for page_idx, page in enumerate(reader.pages):
            try:
                if not hasattr(page, "images"):
                    continue
                for img in page.images:
                    raw_bytes = img.data
                    if len(raw_bytes) < _MIN_IMAGE_BYTES:
                        continue
                    # Try to get dimensions with PIL; fallback to 0,0
                    w, h = _get_image_dims(raw_bytes)
                    if w >= _MIN_IMAGE_WIDTH and h >= _MIN_IMAGE_HEIGHT:
                        save_and_append(blocks, image_output_dir, raw_bytes, page_idx, w, h)
            except Exception as e:
                logger.warning("Image extraction (pypdf) page %d: %s", page_idx + 1, e)

    return blocks, metadata


def _get_image_dims(raw_bytes: bytes) -> Tuple[int, int]:
    try:
        from PIL import Image
        with Image.open(io.BytesIO(raw_bytes)) as img:
            return img.size
    except Exception:
        return 0, 0


def save_and_append(
    blocks: List[Dict[str, Any]],
    out_dir: Path,
    raw_bytes: bytes,
    page_idx: int,
    w: int,
    h: int,
) -> None:
    """Deduplicate by content hash and save the image if new."""
    global _IMAGE_HASHES
    img_hash = hashlib.sha256(raw_bytes).hexdigest()
    if img_hash in _IMAGE_HASHES:
        save_path = _IMAGE_HASHES[img_hash]
    else:
        # Determine extension from magic bytes or default to .png
        ext = ".png"
        if raw_bytes.startswith(b'\xff\xd8\xff'):
            ext = ".jpg"
        elif raw_bytes.startswith(b'\x89PNG'):
            ext = ".png"
        elif raw_bytes.startswith(b'BM'):
            ext = ".bmp"
        save_name = f"img_{img_hash[:8]}{ext}"
        save_path = out_dir / save_name
        save_path.write_bytes(raw_bytes)
        _IMAGE_HASHES[img_hash] = save_path
        logger.info("Saved new image %s (%dx%d)", save_name, w, h)

    blocks.append({
        "type": "image",
        "content": str(save_path),
        "page": page_idx + 1,
        "path": str(save_path),
        "width": w,
        "height": h,
    })


# ─────────────────────────────────────────────────────────────────────────────
# High‑level parser: full text → structured sections with page tracking
# ─────────────────────────────────────────────────────────────────────────────
def parse_document(
    file_path: Path,
    max_chunk_words: int = 400,
    min_section_words: int = 30,
    extract_images: bool = True,
    image_output_dir: Optional[Path] = None,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """
    Parse a document into a list of section blocks (with images) and metadata.

    Returns:
        blocks: List of dicts with keys:
            - ``type``: 'text' or 'image'
            - ``content``: text or image file path
            - ``title`` (only for text blocks after section parsing)
            - ``body``  (only for text blocks)
            - ``source_type``: 'text' (for text blocks)
            - ``page``, ``width``, ``height`` (for images)
        metadata: Dict with document properties (e.g., title, author).
    """
    # Step 1: raw blocks & metadata from file
    raw_blocks, metadata = extract_document_blocks(
        file_path, extract_images=extract_images, image_output_dir=image_output_dir
    )

    # Step 2: Re‑assemble text per page and run section parser while tracking pages
    # Collect all text blocks, remember their page numbers and positions
    text_blocks = [b for b in raw_blocks if b["type"] == "text"]
    image_blocks = [b for b in raw_blocks if b["type"] == "image"]

    # Concatenate texts with page markers
    # Build a mapping from character offset -> page number
    full_text = ""
    page_map: List[Tuple[int, int]] = []  # (start_char_index, page)
    for blk in text_blocks:
        start = len(full_text)
        full_text += blk["content"] + "\n\n"  # separate pages
        page_map.append((start, blk["page"]))

    # Parse sections on the assembled text
    sections = parse_sections_from_text(
        full_text,
        max_chunk_words=max_chunk_words,
        min_section_words=min_section_words,
    )

    # Annotate each section with the page where it starts
    final_blocks: List[Dict[str, Any]] = []
    for sec in sections:
        # Find first occurrence of the section body in full_text
        body_start = full_text.find(sec["body"])
        if body_start == -1:
            # Fallback: use the section title
            body_start = full_text.find(sec["title"])
        page = 1
        if body_start != -1:
            # find the largest start <= body_start in page_map
            for start_idx, pg in page_map:
                if start_idx <= body_start:
                    page = pg
                else:
                    break
        final_blocks.append({
            "type": "text",
            "title": sec["title"],
            "body": sec["body"],
            "source_type": "text",
            "page": page,
        })

    # Append image blocks unchanged (they already have page info)
    final_blocks.extend(image_blocks)

    return final_blocks, metadata