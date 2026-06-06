"""
resoencoder/training/train_cross_encoder.py
============================================
Fine-tunes a Sequence Classification model (Tier-2 Cross-Encoder) on the full
Monash EDM-2022 dataset, then fits a CalibrationPipelineV2 on a calibration split.

Saves:
  - Trained model:     models/cross_encoder_resonance_v1
  - Calibration state: models/cross_encoder_calibration_v1
"""

import os
import sys
import logging
import shutil
import numpy as np
import pandas as pd
from pathlib import Path
from sklearn.model_selection import train_test_split

import torch
from datasets import Dataset
from typing import cast, Any
from transformers import (
    AutoTokenizer,
    AutoModelForSequenceClassification,
    Trainer,
    TrainingArguments,
    DataCollatorWithPadding,
    PreTrainedTokenizerBase,
    PreTrainedModel,
)

# Add project root to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from resoencoder.core.calibration import CalibrationPipelineV2, CalibrationConfig

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
logger = logging.getLogger("train_cross_encoder")

CSV_PATH        = Path("data/raw/pedagogical/monash_edm2022_bloom_taxonomy.csv")
MODEL_OUT_DIR   = Path("models/cross_encoder_resonance_v1")
CALIB_OUT_DIR   = Path("models/cross_encoder_calibration_v1")
# stsb-distilroberta-base not in local cache — use ms-marco-MiniLM (cached) as backbone
_CE_CACHE = Path.home() / ".cache/huggingface/hub/models--cross-encoder--ms-marco-MiniLM-L-6-v2/snapshots"
_CE_SNAPS = sorted(_CE_CACHE.glob("*")) if _CE_CACHE.exists() else []
BASE_MODEL_NAME = str(_CE_SNAPS[0]) if _CE_SNAPS else "cross-encoder/ms-marco-MiniLM-L-6-v2"

# Must match SetFit Tier-1 labels exactly so the cascade is consistent
LABELS = ["fundamental", "foundational", "applied", "analytical", "creative"]
# Bloom's → Band mapping (data strategy §4.2): Analyze + Evaluate → analytical
BAND_MAP = {
    "Remember":   "fundamental",
    "Understand": "foundational",
    "Apply":      "applied",
    "Analyze":    "analytical",
    "Evaluate":   "analytical",
    "Create":     "creative",
}
BLOOM_COLS = list(BAND_MAP.keys())


def load_and_prepare_dataset():
    """Load EDM-2022 dataset and map to 5-class cognitive bands."""
    if not CSV_PATH.exists():
        raise FileNotFoundError(f"Dataset not found at {CSV_PATH}. Please run scripts/prepare_edm2022.py first.")

    logger.info(f"Loading dataset from {CSV_PATH}...")
    df = pd.read_csv(CSV_PATH)

    rows = []
    for _, row in df.iterrows():
        text = str(row.get("Learning_outcome", "")).strip()
        if not text or text.lower() == "nan":
            continue
        for col in BLOOM_COLS:
            if str(row.get(col, 0)).strip() in ["1", "1.0"]:
                band = BAND_MAP[col]
                label_id = LABELS.index(band)
                rows.append({"text": text, "label": label_id})
                break

    prepared_df = pd.DataFrame(rows)
    logger.info(f"Loaded {len(prepared_df)} valid examples.")
    return prepared_df


def main():
    # ── 1. Load and Split Data ────────────────────────────────────────────────
    df = load_and_prepare_dataset()

    # Split: 80% Train, 10% Calibration, 10% Test
    train_df, temp_df = train_test_split(df, test_size=0.20, random_state=42, stratify=df["label"])
    cal_df, test_df   = train_test_split(temp_df, test_size=0.50, random_state=42, stratify=temp_df["label"])

    logger.info(f"Train split size:       {len(train_df)}")
    logger.info(f"Calibration split size: {len(cal_df)}")
    logger.info(f"Test split size:        {len(test_df)}")

    # ── 2. Tokenize Datasets ──────────────────────────────────────────────────
    tokenizer = cast(PreTrainedTokenizerBase, AutoTokenizer.from_pretrained(BASE_MODEL_NAME))

    def tokenize_func(examples):
        return tokenizer(examples["text"], truncation=True, max_length=128)

    train_ds = cast(Dataset, Dataset.from_pandas(train_df).map(tokenize_func, batched=True))
    cal_ds   = cast(Dataset, Dataset.from_pandas(cal_df).map(tokenize_func, batched=True))
    test_ds  = cast(Dataset, Dataset.from_pandas(test_df).map(tokenize_func, batched=True))

    # ── 3. Train Cross-Encoder (Sequence Classification) ─────────────────────
    logger.info(f"Initializing Sequence Classification model from: {BASE_MODEL_NAME}...")
    device = "cuda" if torch.cuda.is_available() else "cpu"
    logger.info(f"Using device: {device}")

    model = cast(PreTrainedModel, AutoModelForSequenceClassification.from_pretrained(
        BASE_MODEL_NAME,
        num_labels=len(LABELS),
        id2label={i: l for i, l in enumerate(LABELS)},
        label2id={l: i for i, l in enumerate(LABELS)},
        ignore_mismatched_sizes=True,
    ).to(device))

    # Simple compute metrics
    from sklearn.metrics import accuracy_score, f1_score
    def compute_metrics(eval_pred):
        logits, labels = eval_pred
        preds = np.argmax(logits, axis=1)
        acc = accuracy_score(labels, preds)
        f1  = f1_score(labels, preds, average="macro")
        return {"accuracy": acc, "f1_macro": f1}

    training_args = TrainingArguments(
        output_dir="tmp_cross_encoder_checkpoints",
        learning_rate=3e-5,
        per_device_train_batch_size=32,
        per_device_eval_batch_size=64,
        num_train_epochs=2,
        weight_decay=0.01,
        eval_strategy="epoch",
        save_strategy="epoch",
        load_best_model_at_end=True,
        metric_for_best_model="accuracy",
        greater_is_better=True,
        logging_steps=50,
        fp16=torch.cuda.is_available(),
        report_to="none",
    )

    trainer = Trainer(
        model=model,
        args=training_args,
        train_dataset=train_ds,
        eval_dataset=test_ds,
        data_collator=DataCollatorWithPadding(tokenizer=tokenizer),
        compute_metrics=compute_metrics,
    )

    logger.info(" Training Sequence Classifier (Tier 2)...")
    trainer.train()

    # Evaluate on test set
    test_metrics = trainer.evaluate(cast(Any, test_ds))
    logger.info(f" Sequence Classifier test set evaluation: {test_metrics}")

    # Save fine-tuned model
    MODEL_OUT_DIR.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(MODEL_OUT_DIR)
    tokenizer.save_pretrained(MODEL_OUT_DIR)
    logger.info(f" Saved trained classifier to: {MODEL_OUT_DIR}")

    # ── 4. Calibrate Classifier ───────────────────────────────────────────────
    logger.info("Running inference on Calibration set for CalibrationPipelineV2...")
    model.eval()

    # Format dataset for PyTorch: remove raw text and rename label to labels
    cal_ds_formatted = cal_ds.remove_columns(["text"]).rename_column("label", "labels")

    cal_loader = torch.utils.data.DataLoader(
        cast(Any, cal_ds_formatted),
        batch_size=64,
        collate_fn=DataCollatorWithPadding(tokenizer=tokenizer),
    )

    all_logits, all_labels = [], []
    with torch.no_grad():
        for batch in cal_loader:
            input_ids = batch["input_ids"].to(device)
            attention_mask = batch["attention_mask"].to(device)
            labels = batch["labels"]

            outputs = model(input_ids=input_ids, attention_mask=attention_mask)
            all_logits.append(outputs.logits.cpu().numpy())
            all_labels.append(labels.numpy())

    cal_logits = np.vstack(all_logits)
    cal_labels = np.concatenate(all_labels)

    logger.info("Fitting CalibrationPipelineV2 (method: classwise_isotonic)...")
    calib_cfg = CalibrationConfig(
        method="classwise_isotonic",
        ece_bins=15,
        ece_binning="equal_mass",
    )
    pipeline = CalibrationPipelineV2(config=calib_cfg, num_classes=len(LABELS), device=device)

    # Fit calibration pipeline
    stats = pipeline.fit(logits=cal_logits, labels=cal_labels)

    logger.info(f"\n📊 Calibration Results (Tier-2 Isotonic):")
    logger.info(f"  ECE (Expected Calibration Error): {stats.ece:.4f}  (lower is better, target < 0.05)")
    logger.info(f"  NLL (Negative Log-Likelihood):   {stats.nll:.4f}")
    logger.info(f"  Brier Score:                     {stats.brier:.4f}")

    CALIB_OUT_DIR.mkdir(parents=True, exist_ok=True)
    pipeline.save(str(CALIB_OUT_DIR))
    logger.info(f"💾 Calibration state saved to: {CALIB_OUT_DIR}")

    # Cleanup temp checkpoints
    shutil.rmtree("tmp_cross_encoder_checkpoints", ignore_errors=True)
    logger.info("🧹 Cleaned up temporary training checkpoints.")
    logger.info("🎉 Sequence Classifier Training & Calibration complete!")


if __name__ == "__main__":
    main()
