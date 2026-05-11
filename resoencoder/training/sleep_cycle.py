"""
resoencoder/training/sleep_cycle.py
====================================
The "Neuroplasticity" Sleep Cycle.

This script is designed to be run periodically (e.g., weekly cron job,
or when 50+ corrections accumulate). It merges the original Monash
baseline dataset with teacher corrections from the experience log,
then retrains the SetFit model to produce a smarter, more personalized
version.

Usage:
    python resoencoder/training/sleep_cycle.py

It will:
1. Load the Monash baseline data
2. Load all teacher corrections from data/experience_log.csv
3. Merge them (corrections override baseline labels for matching text)
4. Retrain SetFit
5. Save the upgraded model to models/setfit_resonance_v1 (overwrite)
6. Log the training metrics
"""

import os
import sys
import csv
import time
import json
import logging
from pathlib import Path
from datetime import datetime

import pandas as pd
import numpy as np
from datasets import Dataset

try:
    from setfit import SetFitModel, Trainer, TrainingArguments
except ImportError:
    print("Error: setfit not installed. Run: pip install setfit")
    sys.exit(1)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("sleep_cycle")

BAND_MAP = {
    "Remember": "fundamental",
    "Understand": "fundamental",
    "Apply": "procedural",
    "Analyze": "analytical",
    "Evaluate": "applicative",
    "Create": "creative",
}

MONASH_PATH = Path("data/raw/pedagogical/monash_edm2022_bloom_taxonomy.csv")
EXPERIENCE_PATH = Path("data/experience_log.csv")
MODEL_OUTPUT = Path("models/setfit_resonance_v1")
HISTORY_PATH = Path("data/sleep_cycle_history.json")


def load_monash_baseline(samples_per_class: int = 50) -> pd.DataFrame:
    """Load and sample the Monash baseline."""
    logger.info("Loading Monash baseline...")
    df = pd.read_csv(MONASH_PATH)
    blooms_cols = ["Remember", "Understand", "Apply", "Analyze", "Evaluate", "Create"]

    rows = []
    for _, row in df.iterrows():
        text = str(row["Learning_outcome"]).strip()
        if not text or text == "nan":
            continue
        for col in blooms_cols:
            if pd.notna(row[col]) and str(row[col]).strip() in ["1", "1.0", "True", "1.00"]:
                rows.append({"text": text, "label": BAND_MAP[col]})
                break

    baseline = pd.DataFrame(rows)
    sampled = baseline.groupby("label").apply(
        lambda x: x.sample(n=min(len(x), samples_per_class), random_state=42)
    ).reset_index(drop=True)

    logger.info(f"Baseline: {len(sampled)} samples from Monash")
    return sampled


def load_experience_corrections() -> pd.DataFrame:
    """Load teacher corrections from the experience log."""
    if not EXPERIENCE_PATH.exists():
        logger.info("No experience log found. Using baseline only.")
        return pd.DataFrame(columns=["text", "label"])

    corrections = []
    with open(EXPERIENCE_PATH, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            corrections.append({
                "text": row["text"],
                "label": row["corrected_band"],
            })

    df = pd.DataFrame(corrections)
    logger.info(f"Loaded {len(df)} teacher corrections from experience log")
    return df


def merge_datasets(baseline: pd.DataFrame, corrections: pd.DataFrame) -> pd.DataFrame:
    """Merge baseline + corrections. Corrections take priority."""
    if corrections.empty:
        return baseline

    # Remove any baseline rows whose text matches a correction
    corrected_texts = set(corrections["text"].str.strip().str.lower())
    filtered_baseline = baseline[~baseline["text"].str.strip().str.lower().isin(corrected_texts)]

    merged = pd.concat([filtered_baseline, corrections], ignore_index=True)
    logger.info(f"Merged dataset: {len(merged)} samples ({len(filtered_baseline)} baseline + {len(corrections)} corrections)")
    return merged


def run_sleep_cycle():
    """Execute the full sleep cycle."""
    cycle_start = time.time()
    logger.info("=" * 60)
    logger.info("SLEEP CYCLE STARTED")
    logger.info("=" * 60)

    # 1. Load data
    baseline = load_monash_baseline(samples_per_class=50)
    corrections = load_experience_corrections()
    merged = merge_datasets(baseline, corrections)

    # 2. Build dataset
    dataset = Dataset.from_pandas(merged)
    split = dataset.train_test_split(test_size=0.2, seed=42)

    # 3. Load base model
    base_model = "sentence-transformers/all-MiniLM-L6-v2"
    logger.info(f"Loading base model: {base_model}")
    model = SetFitModel.from_pretrained(
        base_model,
        labels=["fundamental", "procedural", "analytical", "applicative", "creative"],
    )

    # 4. Train
    args = TrainingArguments(
        batch_size=16,
        num_epochs=1,
        evaluation_strategy="epoch",
        save_strategy="epoch",
        load_best_model_at_end=True,
    )

    trainer = Trainer(
        model=model,
        args=args,
        train_dataset=split["train"],
        eval_dataset=split["test"],
        metric="accuracy",
    )

    logger.info("Training started...")
    trainer.train()
    metrics = trainer.evaluate()
    accuracy = metrics.get("accuracy", 0)
    logger.info(f"Training complete. Accuracy: {accuracy:.2%}")

    # 5. Save
    MODEL_OUTPUT.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(str(MODEL_OUTPUT))
    logger.info(f"Model saved to {MODEL_OUTPUT}")

    # 6. Log history
    cycle_time = time.time() - cycle_start
    entry = {
        "timestamp": datetime.now().isoformat(),
        "baseline_samples": len(baseline),
        "correction_samples": len(corrections),
        "total_samples": len(merged),
        "accuracy": round(accuracy, 4),
        "training_time_sec": round(cycle_time, 1),
    }

    history = []
    if HISTORY_PATH.exists():
        with open(HISTORY_PATH, "r") as f:
            history = json.load(f)
    history.append(entry)

    HISTORY_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(HISTORY_PATH, "w") as f:
        json.dump(history, f, indent=2)

    logger.info(f"Sleep cycle complete in {cycle_time:.0f}s. History logged to {HISTORY_PATH}")
    logger.info("=" * 60)


if __name__ == "__main__":
    run_sleep_cycle()
