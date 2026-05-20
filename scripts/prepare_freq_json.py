"""
scripts/prepare_freq_json.py
=============================
Converts the EDM-2022 Bloom's Taxonomy CSV into the JSON schema required by
resoencoder/training/train_frequency_analyzer.py, then MERGES it with the
existing training/public_dataset.json.

Critical fix: The existing public_dataset.json has nearly-identical labels
for 90% of documents (all arXiv papers set to analytical:0.6, creative:0.3).
This script replaces that homogenous blob with properly diversified data
from the EDM-2022 dataset, while keeping the well-labeled synthetic examples.

Output: data/training_data.json
"""

import json
import logging
import re
from pathlib import Path

import pandas as pd

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
logger = logging.getLogger("prepare_freq_json")

# ─────────────────────────────────────────────────────────────────────────────
# Paths
# ─────────────────────────────────────────────────────────────────────────────
EDM_CSV_PATH         = Path("data/raw/pedagogical/monash_edm2022_bloom_taxonomy.csv")
PUBLIC_DATASET_PATH  = Path("resoencoder/training/public_dataset.json")
OUTPUT_JSON_PATH     = Path("data/training_data.json")

# Bloom's → resonance band mapping (same as train_setfit.py)
BAND_MAP = {
    "Remember":   "fundamental",
    "Understand": "fundamental",
    "Apply":      "procedural",
    "Analyze":    "analytical",
    "Evaluate":   "applicative",
    "Create":     "creative",
}
BLOOM_COLS = list(BAND_MAP.keys())
RESONANCE_BANDS = ["fundamental", "procedural", "analytical", "applicative", "creative"]

# Difficulty proxy from Bloom's level (higher cognitive level → harder)
BLOOM_DIFFICULTY = {
    "Remember":   2.5,
    "Understand": 3.5,
    "Apply":      5.0,
    "Analyze":    6.5,
    "Evaluate":   7.5,
    "Create":     8.5,
}


def load_edm_csv() -> list[dict]:
    """Convert EDM-2022 CSV rows to FrequencyAnalyzer JSON document format."""
    if not EDM_CSV_PATH.exists():
        logger.error(f"EDM-2022 CSV not found at: {EDM_CSV_PATH}")
        logger.error("Run: python scripts/prepare_edm2022.py first.")
        return []

    df = pd.read_csv(EDM_CSV_PATH)
    logger.info(f"Loaded EDM CSV: {len(df)} rows")

    docs = []
    for _, row in df.iterrows():
        text = str(row.get("Learning_outcome", "")).strip()
        if not text or text.lower() == "nan" or len(text) < 10:
            continue

        # Find the primary Bloom's column (the one marked 1)
        primary_bloom = None
        for col in BLOOM_COLS:
            val = str(row.get(col, 0)).strip()
            if val in ["1", "1.0", "True"]:
                primary_bloom = col
                break

        if primary_bloom is None:
            continue

        # Build label distribution — soft labels centered on the primary band
        # with a small spread to adjacent bands for realism
        primary_band = BAND_MAP[primary_bloom]
        labels = {band: 0.0 for band in RESONANCE_BANDS}
        labels[primary_band] = 0.80

        # Add 0.10 to adjacent bands for soft-label realism
        band_idx = RESONANCE_BANDS.index(primary_band)
        if band_idx > 0:
            labels[RESONANCE_BANDS[band_idx - 1]] = 0.10
        else:
            labels[RESONANCE_BANDS[band_idx + 1]] += 0.10

        # Normalize to sum exactly 1.0
        total = sum(labels.values())
        labels = {k: round(v / total, 4) for k, v in labels.items()}

        docs.append({
            "text": text,
            "labels": labels,
            "difficulty": BLOOM_DIFFICULTY[primary_bloom],
            "source": "edm2022_bloom",
            "level": "university",
        })

    logger.info(f"Converted {len(docs)} EDM-2022 documents")
    return docs


def load_public_dataset() -> list[dict]:
    """
    Load existing public_dataset.json but FILTER OUT the homogeneous arXiv entries.
    Keep only the synthetic examples that have real label diversity.
    """
    if not PUBLIC_DATASET_PATH.exists():
        logger.warning(f"public_dataset.json not found at: {PUBLIC_DATASET_PATH}")
        return []

    with open(PUBLIC_DATASET_PATH, encoding="utf-8") as f:
        data = json.load(f)

    all_docs = data.get("documents", [])

    # Filter: keep only documents with real label diversity
    # A document has real diversity if max_label < 0.75 OR it's a synthetic example
    def is_diverse(doc: dict) -> bool:
        labels = doc.get("labels", {})
        max_label = max(labels.values()) if labels else 0
        source = doc.get("source", "")
        return source == "synthetic" or max_label < 0.75

    kept = [doc for doc in all_docs if is_diverse(doc)]
    dropped = len(all_docs) - len(kept)
    logger.info(f"Public dataset: kept {len(kept)}/{len(all_docs)}, dropped {dropped} homogeneous arXiv entries")
    return kept


def validate_balance(docs: list[dict]) -> None:
    """Log label distribution to detect class imbalance."""
    counts = {band: 0 for band in RESONANCE_BANDS}
    for doc in docs:
        primary = max(doc["labels"], key=doc["labels"].get)
        counts[primary] += 1

    total = len(docs)
    logger.info("Label distribution in final dataset:")
    for band, count in sorted(counts.items(), key=lambda x: -x[1]):
        bar = "█" * int(count / max(counts.values()) * 30)
        logger.info(f"  {band:15s}: {count:5d} ({count/total*100:5.1f}%) {bar}")

    # Warn if any class is severely underrepresented
    min_count = min(counts.values())
    if min_count < 20:
        logger.warning(
            f"⚠️ Minimum class count is only {min_count}. "
            "Training may be unstable. Consider adding more data for underrepresented bands."
        )


def main():
    OUTPUT_JSON_PATH.parent.mkdir(parents=True, exist_ok=True)

    # 1. Load EDM-2022 data (primary source)
    edm_docs = load_edm_csv()

    # 2. Load and filter existing public dataset (supplement)
    public_docs = load_public_dataset()

    # 3. Merge
    all_docs = edm_docs + public_docs

    if not all_docs:
        logger.error("❌ No documents to write. Run prepare_edm2022.py first.")
        return

    # 4. Deduplicate by text hash
    seen = set()
    deduped = []
    for doc in all_docs:
        key = doc["text"][:100]
        if key not in seen:
            seen.add(key)
            deduped.append(doc)

    logger.info(f"Final dataset: {len(deduped)} unique documents (after deduplication)")

    # 5. Validate balance
    validate_balance(deduped)

    # 6. Write output
    output = {"documents": deduped}
    with open(OUTPUT_JSON_PATH, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)

    logger.info(f"\n✅ Saved: {OUTPUT_JSON_PATH}")
    logger.info(f"\n▶ You can now run:")
    logger.info(f"   python resoencoder/training/train_frequency_analyzer.py --data_path data/training_data.json")


if __name__ == "__main__":
    main()
