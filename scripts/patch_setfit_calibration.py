"""
scripts/patch_setfit_calibration.py
=====================================
Run this AFTER resoencoder/training/train_setfit.py completes.

It applies temperature scaling (from core/calibration.py) to the trained
SetFit model weights, optimizing calibration using a held-out validation set.

Saves calibrated weights to: models/setfit_calibration_v1/

Usage:
    python scripts/patch_setfit_calibration.py
"""

import os
import sys
import logging
import numpy as np
import pandas as pd
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from resoencoder.core.calibration import CalibrationPipelineV2, CalibrationConfig

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
logger = logging.getLogger("patch_calibration")

MODEL_DIR    = Path("models/setfit_resonance_v1")
CALIB_DIR    = Path("models/setfit_calibration_v1")
CSV_PATH     = Path("data/raw/pedagogical/monash_edm2022_bloom_taxonomy.csv")

LABELS       = ["fundamental", "procedural", "analytical", "applicative", "creative"]
BAND_MAP     = {
    "Remember":   "fundamental",
    "Understand": "fundamental",
    "Apply":      "procedural",
    "Analyze":    "analytical",
    "Evaluate":   "applicative",
    "Create":     "creative",
}
BLOOM_COLS   = list(BAND_MAP.keys())


def load_model():
    if not MODEL_DIR.exists():
        logger.error(f"❌ SetFit model not found at {MODEL_DIR}.")
        logger.error("Run: python resoencoder/training/train_setfit.py first.")
        sys.exit(1)
    try:
        from setfit import SetFitModel
        model = SetFitModel.from_pretrained(str(MODEL_DIR))
        logger.info(f"✅ Loaded SetFit model from {MODEL_DIR}")
        return model
    except Exception as e:
        logger.error(f"Failed to load SetFit model: {e}")
        sys.exit(1)


def build_calibration_set(model) -> tuple[np.ndarray, np.ndarray]:
    """Build calibration set from a holdout split of the EDM-2022 CSV."""
    if not CSV_PATH.exists():
        logger.error(f"❌ EDM-2022 CSV not found at {CSV_PATH}.")
        logger.error("Run: python scripts/prepare_edm2022.py first.")
        sys.exit(1)

    df = pd.read_csv(CSV_PATH)

    texts, label_ids = [], []
    for _, row in df.iterrows():
        text = str(row.get("Learning_outcome", "")).strip()
        if not text or text.lower() == "nan":
            continue
        for col in BLOOM_COLS:
            if str(row.get(col, 0)).strip() in ["1", "1.0"]:
                band = BAND_MAP[col]
                label_id = LABELS.index(band)
                texts.append(text)
                label_ids.append(label_id)
                break

    # Use a 20% holdout for calibration (last 20% of the dataset)
    split = int(len(texts) * 0.80)
    cal_texts  = texts[split:]
    cal_labels = label_ids[split:]

    logger.info(f"Running inference on {len(cal_texts)} calibration examples...")
    # Get raw probabilities from SetFit
    raw_probs = model.predict_proba(cal_texts)
    logger.info(f"Raw probs shape: {raw_probs.shape}")

    return np.array(raw_probs), np.array(cal_labels)


def main():
    model = load_model()
    logits, labels = build_calibration_set(model)

    logger.info("Fitting CalibrationPipelineV2 (method: temperature)...")
    config = CalibrationConfig(
        method="temperature",
        temperature_epochs=200,
        ece_bins=10,
    )
    pipeline = CalibrationPipelineV2(config=config, num_classes=len(LABELS))

    # Fit directly from the logits + labels
    stats = pipeline.fit(logits=logits, labels=labels)

    logger.info(f"\n📊 Calibration Results:")
    logger.info(f"  ECE (Expected Calibration Error): {stats.ece:.4f}  (lower is better, target < 0.05)")
    logger.info(f"  NLL (Negative Log-Likelihood):   {stats.nll:.4f}")
    logger.info(f"  Brier Score:                     {stats.brier:.4f}")

    if stats.ece > 0.10:
        logger.warning(
            "⚠️ ECE is high (> 0.10). The model's confidence scores may not be reliable.\n"
            "Consider increasing training epochs in train_setfit.py or collecting more data."
        )

    CALIB_DIR.mkdir(parents=True, exist_ok=True)
    pipeline.save(str(CALIB_DIR))
    logger.info(f"\n✅ Calibration saved to: {CALIB_DIR}")
    logger.info(
        "\n▶ Next step: Wire this calibration pipeline into the encoder.\n"
        "   Load it in resoencoder/core/encoder.py using:\n"
        "   CalibrationPipelineV2(...).load('models/setfit_calibration_v1')"
    )


if __name__ == "__main__":
    main()
