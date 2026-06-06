"""
scripts/run_training_pipeline.py

Master orchestrator for the Config 4 training pipeline.
Trains all learned components of the architecture:
  - Calibrated SetFit (Tier-1 of 3-Tier Cognitive Cascade)
  - Cross-Encoder re-ranker (Tier-2)
  - AdaptiveProjectionV3 / ResonanceProjectorV3 (768d → 256d, feeds ANN + Resonance Stitching)

Full run (10 steps, requires GPU for steps 6–10):
    python scripts/run_training_pipeline.py

Validate inputs without running GPU code:
    python scripts/run_training_pipeline.py --check

Skip dataset downloads if files already exist:
    python scripts/run_training_pipeline.py --skip-download

Steps:
  1  prepare_edm2022.py              → data/raw/pedagogical/monash_edm2022_bloom_taxonomy.csv
  2  download_prerequisite_pairs.py  → data/raw/prerequisite/prerequisite_pairs_combined.csv
  3  download_dbe_kt22.py            → data/raw/evaluation/dbe_kt22.csv
  4  bootstrap_anchors.py            → data/gold_anchors.parquet  (one-time)
  5  build_prerequisite_pairs.py     → data/prerequisite_pairs.parquet
  6  train_setfit.py                 → models/setfit_resonance_v1/
  7  patch_setfit_calibration.py     → models/setfit_calibration_v1/
  8  train_cross_encoder.py          → models/cross_encoder_resonance_v1/ + calibration
  9  generate_hard_negatives.py      → data/prerequisite_pairs_hard.parquet
  10 train_projector.py --hard-pairs → models/nomic-v1.5_projector_v3.pt
"""

import argparse
import re
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

EDM2022_CSV      = PROJECT_ROOT / "data/raw/pedagogical/monash_edm2022_bloom_taxonomy.csv"
PREREQ_CSV       = PROJECT_ROOT / "data/raw/prerequisite/prerequisite_pairs_combined.csv"
DBE_KT22_CSV     = PROJECT_ROOT / "data/raw/evaluation/dbe_kt22.csv"
TRAIN_SETFIT     = PROJECT_ROOT / "resoencoder/training/train_setfit.py"
TRAIN_CROSS_ENC  = PROJECT_ROOT / "resoencoder/training/train_cross_encoder.py"
TRAIN_PROJECTOR  = PROJECT_ROOT / "resoencoder/training/train_projector.py"
PATCH_SETFIT_CAL = PROJECT_ROOT / "scripts/patch_setfit_calibration.py"


def _run(script: Path, label: str, extra_args: list[str] | None = None) -> None:
    print(f"\n{'='*60}")
    print(f"STEP: {label}")
    print(f"{'='*60}")
    cmd = [sys.executable, str(script)] + (extra_args or [])
    result = subprocess.run(cmd, cwd=str(PROJECT_ROOT))
    if result.returncode != 0:
        print(f"\n[FAILED] {label} exited with code {result.returncode}. Aborting pipeline.")
        sys.exit(result.returncode)


def check_band_map(filepath: Path, label: str) -> list[str]:
    """Assert BAND_MAP in file shows Evaluate → analytical (not applicative)."""
    errors = []
    text = filepath.read_text(encoding="utf-8")
    if '"Evaluate":' in text or "'Evaluate':" in text:
        if '"applicative"' in text or "'applicative'" in text:
            # Check if Evaluate → applicative appears (could be a comment)
            wrong_pattern = re.compile(
                r"['\"]Evaluate['\"]\s*:\s*['\"]applicative['\"]"
            )
            if wrong_pattern.search(text):
                errors.append(
                    f"{label}: BAND_MAP has 'Evaluate' → 'applicative' (must be 'analytical')"
                )
    return errors


def check_inputs() -> bool:
    """Validate all inputs and key constants without running any GPU code."""
    import pandas as pd

    errors = []
    warnings = []

    # ── Dataset files ──────────────────────────────────────────────────────
    if not EDM2022_CSV.exists():
        errors.append(f"EDM-2022 CSV missing: {EDM2022_CSV}  -> run: python scripts/prepare_edm2022.py")
    else:
        df = pd.read_csv(EDM2022_CSV)
        if len(df) < 20000:
            errors.append(f"EDM-2022 CSV has only {len(df)} rows (expected >= 20,000)")
        elif df.shape[1] != 7:
            errors.append(f"EDM-2022 CSV has {df.shape[1]} columns (expected 7)")
        else:
            print(f"  [OK] EDM-2022: {len(df):,} rows, {df.shape[1]} columns")

    if not PREREQ_CSV.exists():
        errors.append(
            f"Prerequisite pairs CSV missing: {PREREQ_CSV}  "
            "-> run: python scripts/download_prerequisite_pairs.py"
        )
    else:
        df = pd.read_csv(PREREQ_CSV)
        required_cols = {"concept", "prerequisite", "source"}
        missing = required_cols - set(df.columns)
        if missing:
            errors.append(f"Prerequisite CSV missing columns: {missing}")
        elif len(df) < 2500:
            warnings.append(f"Prerequisite CSV has only {len(df)} pairs (expected >= 2,500 — AL-CPL + LectureBank)")
        else:
            print(f"  [OK] Prerequisite pairs: {len(df):,} rows")

    if not DBE_KT22_CSV.exists():
        warnings.append(
            "DBE-KT22 not found (evaluation-only, training will proceed without it). "
            "See: python scripts/download_dbe_kt22.py"
        )
    else:
        df = pd.read_csv(DBE_KT22_CSV)
        if len(df) < 20:
            warnings.append(f"DBE-KT22 has only {len(df)} rows (expected >= 20)")
        else:
            print(f"  [OK] DBE-KT22: {len(df):,} rows")

    # ── BAND_MAP checks ────────────────────────────────────────────────────
    for filepath, label in [
        (TRAIN_SETFIT,     "train_setfit.py"),
        (TRAIN_CROSS_ENC,  "train_cross_encoder.py"),
        (PATCH_SETFIT_CAL, "patch_setfit_calibration.py"),
    ]:
        errs = check_band_map(filepath, label)
        if errs:
            errors.extend(errs)
        else:
            print(f"  [OK] BAND_MAP correct in {label}")

    # ── BASE_MODEL_NAME check ──────────────────────────────────────────────
    cross_enc_text = TRAIN_CROSS_ENC.read_text(encoding="utf-8")
    if "stsb-distilroberta" not in cross_enc_text:
        errors.append(
            "train_cross_encoder.py BASE_MODEL_NAME is not 'cross-encoder/stsb-distilroberta-base'"
        )
    else:
        print("  [OK] BASE_MODEL_NAME correct in train_cross_encoder.py")

    # ── Report ─────────────────────────────────────────────────────────────
    print()
    if warnings:
        for w in warnings:
            print(f"  [WARN] {w}")
    if errors:
        print(f"\n{len(errors)} error(s) found:")
        for e in errors:
            print(f"  [ERROR] {e}")
        return False

    print("All checks passed. Ready to run full training pipeline.")
    return True


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Config 4 training pipeline orchestrator"
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Validate inputs without running GPU training steps",
    )
    parser.add_argument(
        "--skip-download",
        action="store_true",
        help="Skip steps 1-3 (dataset downloads) if files already exist",
    )
    args = parser.parse_args()

    if args.check:
        ok = check_inputs()
        sys.exit(0 if ok else 1)

    # ── Full pipeline ──────────────────────────────────────────────────────
    print("Config 4 Full Training Pipeline")
    print("=" * 60)

    if not args.skip_download:
        _run(PROJECT_ROOT / "scripts/prepare_edm2022.py",             "1 / 9 — Download EDM-2022")
        _run(PROJECT_ROOT / "scripts/download_prerequisite_pairs.py", "2 / 9 — Download prerequisite pairs")
        _run(PROJECT_ROOT / "scripts/download_dbe_kt22.py",           "3 / 9 — Download DBE-KT22 benchmark")
    else:
        print("Skipping download steps (--skip-download).")

    HARD_PAIRS = str(PROJECT_ROOT / "data/prerequisite_pairs_hard.parquet")

    _run(PROJECT_ROOT / "scripts/bootstrap_anchors.py",          "4 / 10 — Bootstrap anchors")
    _run(PROJECT_ROOT / "scripts/build_prerequisite_pairs.py",   "5 / 10 — Build prerequisite pairs parquet")
    _run(TRAIN_SETFIT,                                            "6 / 10 — Train SetFit Tier-1 (Cognitive Cascade)")
    _run(PATCH_SETFIT_CAL,                                        "7 / 10 — Calibrate SetFit model")
    _run(TRAIN_CROSS_ENC,                                         "8 / 10 — Train Cross-Encoder Tier-2 (re-ranker)")
    _run(PROJECT_ROOT / "scripts/generate_hard_negatives.py",     "9 / 10 — Mine hard negatives for projector")
    _run(TRAIN_PROJECTOR,                                         "10 / 10 — Train AdaptiveProjectionV3 (768d→256d)",
         extra_args=["--hard-pairs", HARD_PAIRS])

    print("\n" + "=" * 60)
    print("Pipeline complete.")
    print("Artifacts:")
    print("  models/setfit_resonance_v1/         — Tier-1 SetFit classifier")
    print("  models/setfit_calibration_v1/       — SetFit temperature scaling")
    print("  models/cross_encoder_resonance_v1/  — Tier-2 cross-encoder re-ranker")
    print("  models/cross_encoder_calibration_v1/— Cross-encoder isotonic calibration")
    print("  models/nomic-v1.5_projector_v3.pt   — AdaptiveProjectionV3 (768d→256d)")
    print("=" * 60)


if __name__ == "__main__":
    main()
