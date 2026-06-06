"""
scripts/download_prerequisite_pairs.py

Downloads and merges the three prerequisite pair sources used by
train_projector.py (data strategy §4.1, §7):

  Source        | Pairs  | Domain
  ------------- | ------ | ------------------------------------
  AL-CPL        | ~2,383 | Geometry, Physics, Precalculus, Data Mining
  LectureBank   |  ~208  | NLP / CS
  Khan Academy  | 500-1k | Math, CS (skipped if unavailable)

Output:  data/raw/prerequisite/prerequisite_pairs_combined.csv
Columns: concept, prerequisite, source, domain

Usage:
    python scripts/download_prerequisite_pairs.py
"""

import argparse
import logging
import sys
from io import StringIO
from pathlib import Path

import pandas as pd
import requests
import warnings
warnings.filterwarnings("ignore", message="Unverified HTTPS request")

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
logger = logging.getLogger("download_prerequisite_pairs")

DEFAULT_OUT     = Path("data/raw/prerequisite/prerequisite_pairs_combined.csv")
REQUEST_TIMEOUT = 30

# ─── AL-CPL source files ──────────────────────────────────────────────────────
# Repo: harrylclc/AL-CPL-dataset
# .preqs files contain positive prerequisite pairs (one pair per line, tab-separated)
ALCPL_BASE = "https://raw.githubusercontent.com/harrylclc/AL-CPL-dataset/master/data"
ALCPL_DOMAINS = {
    "geometry":    "Geometry",
    "physics":     "Physics",
    "precalculus": "Precalculus",
    "data_mining": "DataMining",
}

# ─── LectureBank source files ─────────────────────────────────────────────────
# Repo: Yale-LILY/LectureBank
# prerequisite_annotation.csv: Source_Topic_ID, Target_Topic_ID, If_prerequisite
# 208topics.csv: topic_id → topic_name mapping
LB_BASE        = "https://raw.githubusercontent.com/Yale-LILY/LectureBank/master/LB-Paper"
LB_ANNOT_URL   = f"{LB_BASE}/prerequisite_annotation.csv"
LB_TOPICS_URL  = f"{LB_BASE}/208topics.csv"


def _fetch_text(url: str, name: str, exit_on_fail: bool = True) -> str | None:
    try:
        r = requests.get(url, timeout=REQUEST_TIMEOUT, verify=False)
        r.raise_for_status()
        return r.text
    except requests.exceptions.RequestException as exc:
        if exit_on_fail:
            logger.error(f"Failed to download {name}: {exc}")
            sys.exit(1)
        else:
            logger.warning(f"Could not download {name} (skipping): {exc}")
            return None


def download_alcpl() -> pd.DataFrame:
    """
    Download AL-CPL .preqs files — positive prerequisite pairs only.
    Format (no header, comma-separated): concept,prerequisite
    Where column 0 is the advanced concept and column 1 is its prerequisite.
    """
    all_rows = []
    for domain_key, domain_label in ALCPL_DOMAINS.items():
        url  = f"{ALCPL_BASE}/{domain_key}.preqs"
        text = _fetch_text(url, f"AL-CPL/{domain_key}.preqs", exit_on_fail=False)
        if text is None:
            continue
        for line in text.strip().splitlines():
            line = line.strip()
            if not line:
                continue
            # Format: concept,prerequisite  (comma-separated, no header)
            parts = line.split(",", 1)
            if len(parts) == 2:
                concept, prereq = parts[0].strip(), parts[1].strip()
                if concept and prereq:
                    all_rows.append({
                        "concept":      concept,
                        "prerequisite": prereq,
                        "source":       "AL-CPL",
                        "domain":       domain_label,
                    })

    df = pd.DataFrame(all_rows).drop_duplicates(subset=["concept", "prerequisite"])
    logger.info(f"AL-CPL: {len(df)} prerequisite pairs across {len(ALCPL_DOMAINS)} domains")
    return df


def download_lecturebank() -> pd.DataFrame:
    """
    Download LectureBank NLP/CS prerequisite annotations.

    prerequisite_annotation.csv — no header, format: src_id,tgt_id,is_prerequisite
      is_prerequisite == 1 means src is a prerequisite for tgt
    208topics.csv — no header, format: id,topic_name,wikipedia_url
      (some topic names contain commas — must use on_bad_lines='skip')
    """
    annot_text  = _fetch_text(LB_ANNOT_URL,  "LectureBank/prerequisite_annotation.csv")
    topics_text = _fetch_text(LB_TOPICS_URL, "LectureBank/208topics.csv", exit_on_fail=False)

    # No header: columns are src_id, tgt_id, is_prerequisite
    annot_df = pd.read_csv(StringIO(annot_text), header=None, names=["src_id", "tgt_id", "label"])
    annot_df = annot_df[annot_df["label"] == 1].copy()
    logger.info(f"LectureBank: {len(annot_df)} positive prerequisite annotations")

    # Build topic ID → name mapping
    id_to_name: dict = {}
    if topics_text:
        # No header: id, topic_name, wikipedia_url — names may contain commas so use on_bad_lines
        topics_df = pd.read_csv(
            StringIO(topics_text),
            header=None,
            names=["id", "name", "url"],
            on_bad_lines="skip",
        )
        id_to_name = dict(zip(topics_df["id"].astype(str), topics_df["name"].astype(str)))
        logger.info(f"LectureBank: {len(id_to_name)} topics mapped")

    rows = []
    for _, row in annot_df.iterrows():
        src = str(int(row["src_id"]))
        tgt = str(int(row["tgt_id"]))
        prereq_name  = id_to_name.get(src, src)
        concept_name = id_to_name.get(tgt, tgt)
        rows.append({
            "concept":      concept_name,
            "prerequisite": prereq_name,
            "source":       "LectureBank",
            "domain":       "NLP/CS",
        })

    df = pd.DataFrame(rows).drop_duplicates(subset=["concept", "prerequisite"])
    logger.info(f"LectureBank: {len(df)} prerequisite pairs after dedup")
    return df


def merge_and_deduplicate(frames: list) -> pd.DataFrame:
    frames = [f for f in frames if f is not None and len(f) > 0]
    if not frames:
        logger.error("No data downloaded from any source.")
        sys.exit(1)

    combined = pd.concat(frames, ignore_index=True)
    combined["concept"]      = combined["concept"].astype(str).str.strip().str.lower()
    combined["prerequisite"] = combined["prerequisite"].astype(str).str.strip().str.lower()
    combined = combined[
        (combined["concept"].str.len() >= 2) &
        (combined["prerequisite"].str.len() >= 2) &
        (combined["concept"] != combined["prerequisite"])
    ]

    deduped = (
        combined
        .groupby(["concept", "prerequisite"], sort=False)
        .agg(source=("source", lambda s: "|".join(sorted(set(s)))), domain=("domain", "first"))
        .reset_index()
    )

    logger.info(f"Combined (deduplicated): {len(deduped)} pairs")
    return deduped[["concept", "prerequisite", "source", "domain"]]


def main(out_path: Path = DEFAULT_OUT) -> None:
    frames = [
        download_alcpl(),
        download_lecturebank(),
    ]

    combined = merge_and_deduplicate(frames)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    combined.to_csv(out_path, index=False)
    logger.info(f"Saved {len(combined)} pairs to {out_path}")

    if len(combined) < 500:
        logger.warning(f"Only {len(combined)} pairs — check source availability.")
    else:
        logger.info("Validation passed.")

    print("\nSource breakdown:")
    print(combined["source"].value_counts().to_string())


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = p.parse_args()
    main(args.out)
