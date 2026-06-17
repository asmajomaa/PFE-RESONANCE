"""
scripts/recalibrate_setfit.py
=============================
Phase 2.2 — Replace the SetFit cascade's saturated/poor temperature calibration
(method="temperature", ECE=0.248) with a properly-fit per-class calibrator.

The richer calibrators (classwise_isotonic, dirichlet, ensemble) already exist in
resoencoder/core/calibration.py — they were simply never fit on the SetFit head.
This script:
  1. Loads the trained SetFit model + the held-out calibration / test splits.
  2. Turns the head's predict_proba into log-prob "logits" (softmax(log p)=p, so the
     CalibrationPipelineV2 calibrators receive a valid logit space).
  3. Fits every method on the calibration split, evaluates ECE/NLL on the *test*
     split, prints a comparison, and saves the best to models/setfit_calibration_v1.

The cascade (encoder._classify_cognitive_cascade) auto-loads that directory.

Usage:
    python scripts/recalibrate_setfit.py
"""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from resoencoder.core.calibration import CalibrationConfig, CalibrationPipelineV2, MetricsEngine

SETFIT_DIR = Path("models/setfit_resonance_v1")
CAL_SPLIT  = Path("data/calibration/setfit_cal_split.parquet")
TEST_SPLIT = Path("data/calibration/setfit_test_split.parquet")
OUT_DIR    = Path("models/setfit_calibration_v1")
LABELS     = ["fundamental", "foundational", "applied", "analytical", "creative"]
METHODS    = ["temperature", "classwise_isotonic", "dirichlet", "ensemble"]


def proba_to_logits(probs: np.ndarray) -> np.ndarray:
    """log-prob acts as a valid logit: softmax(log p) == p. Calibrators softmax internally."""
    return np.log(np.clip(probs, 1e-10, None)).astype(np.float32)


def main():
    if not SETFIT_DIR.exists():
        print(f"SetFit model not found at {SETFIT_DIR}"); sys.exit(1)

    from setfit import SetFitModel
    print("Loading SetFit model ...")
    model = SetFitModel.from_pretrained(str(SETFIT_DIR))

    cal = pd.read_parquet(CAL_SPLIT)
    test = pd.read_parquet(TEST_SPLIT)
    lab_idx = {l: i for i, l in enumerate(LABELS)}

    def encode(df):
        probs = np.asarray(model.predict_proba(df["text"].tolist()))
        if hasattr(probs, "numpy"):
            probs = probs.numpy()
        probs = np.asarray(probs, dtype=np.float32)
        y = np.array([lab_idx[l] for l in df["label"]], dtype=np.int64)
        return proba_to_logits(probs), y, probs

    print(f"Scoring calibration split ({len(cal)}) and test split ({len(test)}) ...")
    cal_logits, cal_y, _ = encode(cal)
    test_logits, test_y, test_probs_raw = encode(test)

    metrics = MetricsEngine(num_bins=10, binning="equal_mass")
    base_ece = metrics.compute(test_probs_raw, test_y).ece
    print(f"\n  Uncalibrated (raw SetFit) test ECE: {base_ece:.4f}\n")

    results = []
    for method in METHODS:
        try:
            cfg = CalibrationConfig(method=method, validation_split=0.2,
                                    temperature_epochs=200, ece_bins=10)
            pipe = CalibrationPipelineV2(cfg, num_classes=len(LABELS), device="cpu")
            pipe.fit(cal_logits, cal_y)
            cal_probs, _ = pipe.calibrate(test_logits)
            m = metrics.compute(cal_probs, test_y)
            preds = np.argmax(cal_probs, axis=1)
            acc = float((preds == test_y).mean())
            results.append((method, m.ece, m.nll, acc, pipe))
            print(f"  {method:20s} | test ECE={m.ece:.4f} | NLL={m.nll:.4f} | acc={acc:.4f}")
        except Exception as e:
            print(f"  {method:20s} | FAILED: {str(e)[:80]}")

    if not results:
        print("No calibrator succeeded."); sys.exit(1)

    best = min(results, key=lambda r: r[1])  # lowest test ECE
    method, ece, nll, acc, pipe = best
    print("\n" + "=" * 60)
    print(f"BEST: {method}  (test ECE {ece:.4f} vs raw {base_ece:.4f}, "
          f"vs old temperature 0.248)")
    print("=" * 60)

    # Save best (atomic) and keep labels.json next to it
    pipe.save(str(OUT_DIR))
    with open(OUT_DIR / "labels.json", "w") as f:
        json.dump(LABELS, f)
    # Remove the orphaned saturated temperature.npy so nothing stale lingers.
    stray = OUT_DIR / "temperature.npy"
    if stray.exists():
        stray.unlink()
    print(f"Saved calibrator -> {OUT_DIR}  (method={method})")
    print("The cascade auto-loads this directory; restart the server to apply.")


if __name__ == "__main__":
    main()
