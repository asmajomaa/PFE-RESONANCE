"""
scripts/prepare_edm2022.py
===========================
Downloads and converts the EDM-2022 Bloom's Taxonomy dataset into the exact
CSV schema expected by resoencoder/training/train_setfit.py

Expected output: data/raw/pedagogical/monash_edm2022_bloom_taxonomy.csv

Columns required by train_setfit.py:
  Learning_outcome | Remember | Understand | Apply | Analyze | Evaluate | Create
"""

import os
import json
import requests
import pandas as pd
from pathlib import Path
import logging

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
logger = logging.getLogger("prepare_edm2022")

# ─────────────────────────────────────────────────────────────────────────────
# HuggingFace dataset ID for the EDM-2022 Bloom's Taxonomy dataset.
# The dataset is publicly accessible as: kbiscuit/edm2022-bloom
# Alternative: download directly from GitHub repo raw CSV
# ─────────────────────────────────────────────────────────────────────────────
HF_DATASET_ID = "kbiscuit/edm2022-bloom"
GITHUB_RAW_CSV_URL = (
    "https://raw.githubusercontent.com/kbiscuit/edm2022-bloom-taxonomy/"
    "main/data/learning_outcomes_annotated.csv"
)

OUTPUT_DIR  = Path("data/raw/pedagogical")
OUTPUT_FILE = OUTPUT_DIR / "monash_edm2022_bloom_taxonomy.csv"

# Bloom's level integer → column name mapping  
# The EDM-2022 dataset uses integer labels 1-6 per Bloom's level
BLOOM_INT_TO_COL = {
    1: "Remember",
    2: "Understand",
    3: "Apply",
    4: "Analyze",
    5: "Evaluate",
    6: "Create",
}

BLOOM_COLS = list(BLOOM_INT_TO_COL.values())


def try_huggingface_download() -> pd.DataFrame | None:
    """Try to load via the datasets library (fastest path)."""
    try:
        from datasets import load_dataset
        logger.info("Attempting HuggingFace datasets download...")
        ds = load_dataset(HF_DATASET_ID, split="train")
        df = ds.to_pandas()
        logger.info(f"HuggingFace download succeeded: {len(df)} rows, columns: {list(df.columns)}")
        return df
    except Exception as e:
        logger.warning(f"HuggingFace download failed: {e}")
        return None


def try_github_download() -> pd.DataFrame | None:
    """Try to download raw CSV from GitHub."""
    try:
        logger.info(f"Attempting GitHub raw CSV download from: {GITHUB_RAW_CSV_URL}")
        resp = requests.get(GITHUB_RAW_CSV_URL, timeout=30)
        resp.raise_for_status()
        import io
        df = pd.read_csv(io.StringIO(resp.text))
        logger.info(f"GitHub download succeeded: {len(df)} rows, columns: {list(df.columns)}")
        return df
    except Exception as e:
        logger.warning(f"GitHub download failed: {e}")
        return None


def infer_column_mapping(df: pd.DataFrame) -> dict:
    """
    Infer the actual column names from the downloaded DataFrame.
    The EDM-2022 dataset may use different column names depending on the version.
    Returns a mapping: {standard_name: actual_column_name}
    """
    cols_lower = {c.lower(): c for c in df.columns}

    # Text column candidates
    text_candidates = ["learning_outcome", "text", "learning outcome", "outcome", "description"]
    text_col = next((cols_lower[c] for c in text_candidates if c in cols_lower), None)

    # Bloom's column candidates (integer label column vs. separate binary columns)
    bloom_level_col = next(
        (cols_lower[c] for c in ["bloom_level", "bloom", "level", "cognitive_level", "bloom_category"] if c in cols_lower),
        None
    )

    logger.info(f"Inferred: text_col={text_col}, bloom_level_col={bloom_level_col}")
    return {"text_col": text_col, "bloom_level_col": bloom_level_col}


def convert_to_setfit_schema(df: pd.DataFrame) -> pd.DataFrame:
    """
    Convert whatever schema the downloaded dataset uses into the exact schema
    required by train_setfit.py:
        Learning_outcome | Remember | Understand | Apply | Analyze | Evaluate | Create
    Each Bloom's column is binary (0 or 1).
    """
    mapping = infer_column_mapping(df)
    text_col = mapping["text_col"]
    bloom_level_col = mapping["bloom_level_col"]

    if text_col is None:
        raise ValueError(
            f"Cannot find text column. Available columns: {list(df.columns)}\n"
            "Please inspect the downloaded file and update text_candidates in infer_column_mapping()."
        )

    output_rows = []

    # ── Case 1: Single integer Bloom's level column (most common in EDM-2022)
    if bloom_level_col is not None:
        logger.info(f"Using integer Bloom's level column: '{bloom_level_col}'")
        for _, row in df.iterrows():
            text = str(row[text_col]).strip()
            if not text or text.lower() == "nan":
                continue
            try:
                level = int(float(row[bloom_level_col]))
            except (ValueError, TypeError):
                continue
            if level not in BLOOM_INT_TO_COL:
                continue
            out = {"Learning_outcome": text}
            for col in BLOOM_COLS:
                out[col] = 0
            out[BLOOM_INT_TO_COL[level]] = 1
            output_rows.append(out)

    # ── Case 2: Pre-existing separate binary columns per Bloom's level
    else:
        bloom_binary_cols = {
            "Remember":    next((c for c in df.columns if "remember" in c.lower()), None),
            "Understand":  next((c for c in df.columns if "understand" in c.lower()), None),
            "Apply":       next((c for c in df.columns if "apply" in c.lower() or "application" in c.lower()), None),
            "Analyze":     next((c for c in df.columns if "analyz" in c.lower() or "analyse" in c.lower()), None),
            "Evaluate":    next((c for c in df.columns if "evaluat" in c.lower()), None),
            "Create":      next((c for c in df.columns if "creat" in c.lower() or "synthesi" in c.lower()), None),
        }
        logger.info(f"Using binary columns: {bloom_binary_cols}")
        for _, row in df.iterrows():
            text = str(row[text_col]).strip()
            if not text or text.lower() == "nan":
                continue
            out = {"Learning_outcome": text}
            for col, src_col in bloom_binary_cols.items():
                out[col] = int(float(row[src_col])) if src_col and pd.notna(row.get(src_col)) else 0
            output_rows.append(out)

    result = pd.DataFrame(output_rows)
    logger.info(f"Converted {len(result)} rows to SetFit schema.")
    return result


def validate_output(df: pd.DataFrame) -> None:
    """Validate the converted DataFrame before saving."""
    required = ["Learning_outcome"] + BLOOM_COLS
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(f"Missing required columns: {missing}")

    total = len(df)
    assert total > 100, f"Too few rows: {total}. Something went wrong."

    # Check each band has at least some samples
    for col in BLOOM_COLS:
        count = df[col].sum()
        logger.info(f"  {col}: {count} positive examples ({count/total*100:.1f}%)")
        if count < 10:
            logger.warning(f"  ⚠️ Very few examples for {col}. Consider augmentation.")

    logger.info(f"✅ Validation passed: {total} rows, {len(df.columns)} columns")


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    if OUTPUT_FILE.exists():
        logger.info(f"Output file already exists at {OUTPUT_FILE}. Delete it to re-download.")
        df = pd.read_csv(OUTPUT_FILE)
        validate_output(df)
        return

    # Try download strategies in order
    raw_df = try_huggingface_download() or try_github_download()

    if raw_df is None:
        logger.error(
            "\n❌ All automatic download strategies failed.\n"
            "Manual steps:\n"
            "  1. Visit: https://github.com/kbiscuit/edm2022-bloom-taxonomy\n"
            "  2. Download the CSV file from the 'data/' directory\n"
            f"  3. Place it in: {OUTPUT_DIR}/edm2022_raw.csv\n"
            "  4. Re-run this script. It will detect the local file and convert it.\n"
        )
        local_raw = OUTPUT_DIR / "edm2022_raw.csv"
        if local_raw.exists():
            logger.info(f"Found local file: {local_raw}. Using it...")
            raw_df = pd.read_csv(local_raw)
        else:
            return

    converted = convert_to_setfit_schema(raw_df)
    validate_output(converted)
    converted.to_csv(OUTPUT_FILE, index=False)
    logger.info(f"\n✅ Saved to: {OUTPUT_FILE}")
    logger.info(f"   Rows: {len(converted)}")
    logger.info(f"   Columns: {list(converted.columns)}")
    logger.info(f"\n▶ You can now run:\n   python resoencoder/training/train_setfit.py")


if __name__ == "__main__":
    main()
