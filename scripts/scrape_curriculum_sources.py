"""
scripts/scrape_curriculum_sources.py
=====================================
Scrapes real Tunisian collège course material (PDFs) for 7ème/8ème/9ème —
Math, Physique, Sciences-SVT — from tunisiecollege.net's "cours" section,
which lists lesson PDFs per grade/subject with descriptive titles.

This does NOT auto-map scraped files to curriculum concept_ids — titles are
inconsistent (mixed Arabic/French, per-teacher naming) and mis-mapping would
silently poison content_factory.py's grounding. Instead it:

  1. Downloads every PDF found on each grade/subject "cours" page
  2. Extracts text via the EXISTING document_parser pipeline (same code path
     /upload uses) — no new PDF-parsing logic
  3. Writes one .txt per PDF into curriculum/sourced/{level}_{subject}/,
     named after the site's own title, for a human to skim and paste the
     right excerpt into the matching chapter's source_text

Respectful scraping: single-threaded, 1.5s delay between requests, standard
User-Agent, only fetches tunisiecollege.net's own listing + download pages
(no login-gated content, no bulk-mirroring of the whole site).

Usage:
    python scripts/scrape_curriculum_sources.py
    python scripts/scrape_curriculum_sources.py --level 7eme --subject math
"""

import argparse
import logging
import re
import sys
import time
import unicodedata
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from resoencoder.utils.document_parser import extract_document_blocks

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("scrape_curriculum")

BASE_URL = "https://www.tunisiecollege.net"
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) ResoLearnContentResearch/1.0"}
DELAY_S = 1.5

# tunisiecollege.net URL slugs (subject, grade-directory-name)
SUBJECT_SLUGS = {"math": "maths", "physics": "physique", "svt": "sciences-svt"}
GRADE_SLUGS = {"7eme": "7ème-de-base", "8eme": "8ème-de-base", "9eme": "9ème-de-base"}

RAW_DIR = PROJECT_ROOT / "resoencoder" / "curriculum" / "sourced_raw"
TXT_DIR = PROJECT_ROOT / "resoencoder" / "curriculum" / "sourced"


def _slugify(text: str, max_len: int = 60) -> str:
    text = unicodedata.normalize("NFKD", text)
    text = re.sub(r"[^\w\s-]", "", text, flags=re.UNICODE).strip().lower()
    text = re.sub(r"[\s_-]+", "-", text)
    return text[:max_len] or "untitled"


def _cours_page_url(level: str, subject: str) -> str:
    subj_slug = SUBJECT_SLUGS[subject]
    grade_slug = GRADE_SLUGS[level]
    return f"{BASE_URL}/{subj_slug}/cours-{subj_slug}/{grade_slug}/"


def _find_pdf_links(page_url: str) -> list[tuple[str, str]]:
    """Return [(absolute_pdf_url, link_text), ...] for every PDF download
    link on a course listing page."""
    resp = requests.get(page_url, headers=HEADERS, timeout=20)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    links = []
    for a in soup.find_all("a", href=True):
        href = a["href"]
        if "/app/download/" in href or href.lower().endswith(".pdf"):
            text = a.get_text(strip=True) or "untitled"
            links.append((urljoin(page_url, href), text))
    return links


def _download(url: str, dest: Path) -> bool:
    try:
        resp = requests.get(url, headers=HEADERS, timeout=30)
        resp.raise_for_status()
        dest.write_bytes(resp.content)
        return True
    except Exception as e:
        logger.warning("  download failed for %s: %s", url, e)
        return False


def _pdf_to_text(pdf_path: Path) -> str:
    try:
        blocks, _meta = extract_document_blocks(pdf_path, extract_images=False)
        texts = [b["content"] for b in blocks if b.get("type") == "text"]
        return "\n\n".join(texts).strip()
    except Exception as e:
        logger.warning("  text extraction failed for %s: %s", pdf_path.name, e)
        return ""


def scrape_grade_subject(level: str, subject: str) -> None:
    page_url = _cours_page_url(level, subject)
    logger.info("=== %s / %s — %s ===", level, subject, page_url)

    try:
        links = _find_pdf_links(page_url)
    except Exception as e:
        logger.error("  could not load listing page: %s", e)
        return

    if not links:
        logger.warning("  no PDF links found on this page")
        return

    raw_dir = RAW_DIR / f"{level}_{subject}"
    txt_dir = TXT_DIR / f"{level}_{subject}"
    raw_dir.mkdir(parents=True, exist_ok=True)
    txt_dir.mkdir(parents=True, exist_ok=True)

    logger.info("  found %d PDF links", len(links))
    for pdf_url, title in links:
        slug = _slugify(title)
        pdf_path = raw_dir / f"{slug}.pdf"
        txt_path = txt_dir / f"{slug}.txt"

        if txt_path.exists():
            logger.info("  [skip] %s — already extracted", title)
            continue

        if not pdf_path.exists():
            logger.info("  [download] %s", title)
            if not _download(pdf_url, pdf_path):
                time.sleep(DELAY_S)
                continue
            time.sleep(DELAY_S)

        text = _pdf_to_text(pdf_path)
        if text:
            txt_path.write_text(text, encoding="utf-8")
            logger.info("  [ok] %s — %d chars extracted", title, len(text))
        else:
            logger.warning("  [empty] %s — no extractable text (likely a scanned image PDF, needs OCR)", title)


def main(level: str | None, subject: str | None) -> None:
    levels = [level] if level else list(GRADE_SLUGS.keys())
    subjects = [subject] if subject else list(SUBJECT_SLUGS.keys())

    for lv in levels:
        for sub in subjects:
            scrape_grade_subject(lv, sub)

    logger.info(
        "Done. Raw PDFs in %s, extracted text in %s — "
        "next step is a human skim pass to paste the right excerpts into "
        "curriculum/data/*.json source_text fields.",
        RAW_DIR, TXT_DIR,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Scrape Tunisian collège course PDFs and extract text.")
    parser.add_argument("--level", choices=list(GRADE_SLUGS.keys()), default=None)
    parser.add_argument("--subject", choices=list(SUBJECT_SLUGS.keys()), default=None)
    args = parser.parse_args()
    main(args.level, args.subject)
