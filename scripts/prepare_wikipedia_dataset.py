"""
scripts/prepare_wikipedia_dataset.py
====================================
Phase 2.1 — Build a *text-span* training set for the prerequisite projector.

Problem this solves
--------------------
The projector was trained on concept SLUGS ("congruence_(geometry)") but at
runtime receives full course SENTENCES/SECTIONS. That train/inference mismatch
makes cos_proj a weak signal. The concept slugs are Wikipedia article titles, so
the natural text span for each concept is its Wikipedia description.

What it does
------------
  1. For every unique concept in data/raw/prerequisite/prerequisite_pairs_combined.csv
     (both `concept` and `prerequisite` columns), fetch its Wikipedia intro via the
     MediaWiki API and keep the first paragraph as its description.
     -> data/wikipedia/concept_descriptions.json   (resumable: re-runs only fetch misses)
  2. Re-emit the prerequisite pairs using descriptions instead of names, in the
     SAME schema the existing pipeline expects (anchor_text, positive_text, source):
     -> data/projector/prerequisite_pairs_textspan.parquet

Then (no script changes needed) run the existing tools on the new file:
    python scripts/generate_hard_negatives.py \
        --pairs data/projector/prerequisite_pairs_textspan.parquet \
        --out   data/projector/prerequisite_pairs_textspan_hard.parquet \
        --emb-cache data/projector/textspan_emb_cache.npz
    python resoencoder/training/train_projector.py \
        --hard-pairs data/projector/prerequisite_pairs_textspan_hard.parquet \
        --emb-cache  data/projector/textspan_emb_cache.npz

Network note: this machine's network intercepts TLS, so we use an unverified SSL
context for the one-time Wikipedia fetch (read-only public API, no secrets).
"""

import argparse
import json
import logging
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import pandas as pd

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
logger = logging.getLogger("prepare_wikipedia_dataset")

DEFAULT_PAIRS = Path("data/raw/prerequisite/prerequisite_pairs_combined.csv")
DESC_JSON     = Path("data/wikipedia/concept_descriptions.json")
OUT_PARQUET   = Path("data/projector/prerequisite_pairs_textspan.parquet")
WIKI_API      = "https://en.wikipedia.org/w/api.php"
USER_AGENT    = "ResonanceEngine/1.0 (academic research; prerequisite projector)"

_SSL_CTX = ssl._create_unverified_context()  # TLS-interception workaround for fetch only


def slug_to_title(slug: str) -> str:
    """congruence_(geometry) -> 'congruence (geometry)' (API resolves case + redirects)."""
    return slug.replace("_", " ").strip()


def _api_get(params: dict, retries: int = 4) -> dict | None:
    """GET the MediaWiki API with 429 exponential backoff. Returns parsed JSON or None."""
    url = f"{WIKI_API}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    backoff = 5
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, context=_SSL_CTX, timeout=30) as r:
                return json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            if e.code == 429:
                logger.warning("429 rate-limited — backing off %ds (attempt %d/%d)", backoff, attempt + 1, retries)
                time.sleep(backoff); backoff *= 2; continue
            logger.warning("HTTP %s: %s", e.code, str(e)[:60]); return None
        except Exception as e:
            logger.warning("request failed: %s", str(e)[:60]); time.sleep(backoff); backoff *= 2
    return None


def _first_para(extract: str, max_chars: int = 600) -> str:
    return extract.split("\n", 1)[0].strip()[:max_chars]


def fetch_batch(slugs: list[str], max_chars: int = 600) -> dict[str, str]:
    """Fetch up to ~20 concept descriptions in one API call. Returns slug -> description."""
    title_to_slug = {slug_to_title(s): s for s in slugs}
    data = _api_get({
        "action": "query", "prop": "extracts",
        "exintro": 1, "explaintext": 1, "exlimit": "max", "redirects": 1,
        "format": "json", "titles": "|".join(title_to_slug.keys()),
    })
    if not data:
        return {}
    q = data.get("query", {})
    # Map requested title -> final resolved title through normalized + redirects chains.
    norm = {n["from"]: n["to"] for n in q.get("normalized", [])}
    redir = {r["from"]: r["to"] for r in q.get("redirects", [])}
    title_extract = {p.get("title", ""): (p.get("extract") or "").strip()
                     for p in q.get("pages", {}).values() if "missing" not in p}
    out: dict[str, str] = {}
    for req_title, slug in title_to_slug.items():
        final = redir.get(norm.get(req_title, req_title), norm.get(req_title, req_title))
        extract = title_extract.get(final) or title_extract.get(req_title)
        if extract:
            out[slug] = _first_para(extract, max_chars)
    return out


def build_descriptions(concepts: list[str], delay: float, batch_size: int = 20) -> dict[str, str]:
    """Load existing descriptions (resume) and batch-fetch only the missing ones."""
    DESC_JSON.parent.mkdir(parents=True, exist_ok=True)
    descriptions: dict[str, str] = {}
    if DESC_JSON.exists():
        descriptions = json.loads(DESC_JSON.read_text(encoding="utf-8"))
        logger.info("Resuming: %d descriptions already cached", len(descriptions))

    missing = [c for c in concepts if c not in descriptions]
    logger.info("Batch-fetching %d / %d concept descriptions (%d per request) ...",
                len(missing), len(concepts), batch_size)

    fetched = 0
    for i in range(0, len(missing), batch_size):
        batch = missing[i:i + batch_size]
        got = fetch_batch(batch)
        descriptions.update(got)
        fetched += len(got)
        logger.info("  batch %d-%d: +%d (running total=%d)", i, i + len(batch), len(got), len(descriptions))
        DESC_JSON.write_text(json.dumps(descriptions, ensure_ascii=False, indent=1), encoding="utf-8")
        time.sleep(delay)

    logger.info("Descriptions saved -> %s (total=%d, newly fetched=%d)", DESC_JSON, len(descriptions), fetched)
    return descriptions


def build_pairs(df: pd.DataFrame, descriptions: dict[str, str]) -> pd.DataFrame:
    """Re-emit (concept, prerequisite) pairs as (anchor_desc, positive_desc, source)."""
    rows = []
    dropped = 0
    for _, r in df.iterrows():
        c, p = str(r["concept"]), str(r["prerequisite"])
        dc, dp = descriptions.get(c), descriptions.get(p)
        if not dc or not dp:
            dropped += 1
            continue
        rows.append({"anchor_text": dc, "positive_text": dp, "source": r.get("source", "AL-CPL")})
    out = pd.DataFrame(rows).drop_duplicates(subset=["anchor_text", "positive_text"]).reset_index(drop=True)
    logger.info("Built %d text-span pairs (dropped %d pairs lacking a description)", len(out), dropped)
    return out


def main(args):
    pairs_csv = Path(args.pairs)
    if not pairs_csv.exists():
        logger.error("Pairs CSV not found: %s", pairs_csv); sys.exit(1)

    df = pd.read_csv(pairs_csv)
    concepts = sorted(set(df["concept"].astype(str)) | set(df["prerequisite"].astype(str)))
    logger.info("Pairs: %d | unique concepts: %d", len(df), len(concepts))

    descriptions = build_descriptions(concepts, delay=args.delay)
    pairs = build_pairs(df, descriptions)

    OUT_PARQUET.parent.mkdir(parents=True, exist_ok=True)
    pairs.to_parquet(OUT_PARQUET, index=False)
    coverage = 100.0 * len(descriptions) / max(len(concepts), 1)

    print("\n" + "=" * 60)
    print("WIKIPEDIA TEXT-SPAN DATASET COMPLETE")
    print("=" * 60)
    print(f"  Concept coverage:    {len(descriptions)}/{len(concepts)}  ({coverage:.1f}%)")
    print(f"  Descriptions:        {DESC_JSON}")
    print(f"  Text-span pairs:     {len(pairs)}  -> {OUT_PARQUET}")
    if len(pairs):
        s = pairs.iloc[0]
        print(f"\n  Sample pair (source={s['source']}):")
        print(f"    anchor   : {s['anchor_text'][:90]}...")
        print(f"    positive : {s['positive_text'][:90]}...")
    print("=" * 60)
    print("Next: scripts/generate_hard_negatives.py --pairs", OUT_PARQUET,
          "--out data/projector/prerequisite_pairs_textspan_hard.parquet",
          "--emb-cache data/projector/textspan_emb_cache.npz")


def parse_args():
    p = argparse.ArgumentParser(description="Build Wikipedia text-span dataset for the projector")
    p.add_argument("--pairs", default=str(DEFAULT_PAIRS))
    p.add_argument("--delay", type=float, default=0.4, help="Seconds between Wikipedia requests")
    return p.parse_args()


if __name__ == "__main__":
    main(parse_args())
