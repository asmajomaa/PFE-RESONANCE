"""
scripts/calibrate_setfit_conformal.py
=====================================
Phase 2.2 — Fit a Mondrian conformal gate on the SetFit head and evaluate the
coverage / set-size / singleton trade-off across alpha, then save the chosen gate
to models/setfit_conformal_v1/gate.json (auto-loaded by the cascade).

Usage:
    python scripts/calibrate_setfit_conformal.py            # sweep + save alpha=0.10
    python scripts/calibrate_setfit_conformal.py --alpha 0.15
"""

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from resoencoder.core.conformal import ConformalGate, evaluate
from resoencoder.core.setfit_torch_head import TorchMLPHead

SETFIT_DIR = Path("models/setfit_resonance_v1")
CAL_SPLIT  = Path("data/calibration/setfit_cal_split.parquet")
TEST_SPLIT = Path("data/calibration/setfit_test_split.parquet")
OUT_PATH   = Path("models/setfit_conformal_v1/gate.json")
LABELS     = ["fundamental", "foundational", "applied", "analytical", "creative"]


def main(args):
    from sentence_transformers import SentenceTransformer
    print("Loading SetFit body (sentence-transformers) + portable torch head ...")
    body = SentenceTransformer(str(SETFIT_DIR))
    head = TorchMLPHead.load(str(SETFIT_DIR / "head_torch.pt"))
    # CRITICAL: map labels through the head's column order (alphabetical classes_),
    # NOT the taxonomy order — otherwise every band is scrambled.
    classes = head.classes
    lab_idx = {l: i for i, l in enumerate(classes)}
    print(f"  head class/column order: {classes}")

    def score(df):
        emb = body.encode(df["text"].tolist(), convert_to_numpy=True, show_progress_bar=False)
        p = head.predict_proba(emb).astype(np.float64)
        y = np.array([lab_idx[l] for l in df["label"]], dtype=np.int64)
        return p, y

    print("Scoring calibration + test splits ...")
    cal_p, cal_y = score(pd.read_parquet(CAL_SPLIT))
    test_p, test_y = score(pd.read_parquet(TEST_SPLIT))

    # Baseline: how often the raw argmax is correct (Tier-1 "accept all" accuracy)
    base_acc = float((np.argmax(test_p, axis=1) == test_y).mean())
    print(f"\n  Raw SetFit top-1 accuracy (test): {base_acc:.4f}\n")
    print(f"  {'alpha':>6} | {'coverage':>9} | {'set_size':>9} | {'singleton%':>11} | {'singleton_acc':>13}")
    print("  " + "-" * 62)

    sweep = sorted({0.05, 0.10, 0.15, 0.20, args.alpha})
    chosen = None
    for a in sweep:
        g = ConformalGate(classes, alpha=a).fit(cal_p, cal_y)
        m = evaluate(g, test_p, test_y)
        flag = "  <- save" if abs(a - args.alpha) < 1e-9 else ""
        print(f"  {a:6.2f} | {m['coverage']:9.4f} | {m['mean_set_size']:9.3f} | "
              f"{m['singleton_rate']*100:10.1f}% | {m['singleton_accuracy']:13.4f}{flag}")
        if abs(a - args.alpha) < 1e-9:
            chosen = g

    if chosen is None:
        chosen = ConformalGate(classes, alpha=args.alpha).fit(cal_p, cal_y)
    chosen.save(OUT_PATH)
    print("\n" + "=" * 64)
    print(f"Saved conformal gate (alpha={args.alpha}) -> {OUT_PATH}")
    print("  Reading: singleton% = how often Tier-1 ACCEPTS (no escalation);")
    print("           singleton_acc = accuracy of those accepted predictions;")
    print("           coverage >= 1-alpha confirms the guarantee holds on test.")
    print("=" * 64)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--alpha", type=float, default=0.10, help="Target miscoverage (0.10 = 90% coverage)")
    main(p.parse_args())
