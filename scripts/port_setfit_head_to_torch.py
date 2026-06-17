"""
scripts/port_setfit_head_to_torch.py
====================================
Extract the trained SetFit MLPClassifier head weights into a portable
TorchMLPHead (state_dict) and VERIFY the predictions are identical.

Output: models/setfit_resonance_v1/head_torch.pt   (lives beside the SetFit body)

Run with the *matching* sklearn (1.7.2) so the pickle loads correctly:
    python scripts/port_setfit_head_to_torch.py
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from resoencoder.core.setfit_torch_head import TorchMLPHead

SETFIT_DIR = Path("models/setfit_resonance_v1")
OUT_PATH   = SETFIT_DIR / "head_torch.pt"
CAL_SPLIT  = Path("data/calibration/setfit_cal_split.parquet")


def main():
    # Load the sklearn head pickle DIRECTLY (no setfit import — avoids the
    # transformers/setfit version clash) and the body via sentence-transformers.
    import joblib
    from sentence_transformers import SentenceTransformer
    print("Loading sklearn head (model_head.pkl) + body (sentence-transformers) ...")
    mlp = joblib.load(SETFIT_DIR / "model_head.pkl")
    body = SentenceTransformer(str(SETFIT_DIR))
    print(f"  sklearn head: hidden={getattr(mlp, 'hidden_layer_sizes', '?')} "
          f"coefs={[c.shape for c in mlp.coefs_]}")
    print(f"  classes_ (column order): {[str(c) for c in mlp.classes_]}")

    torch_head = TorchMLPHead.from_sklearn(mlp)
    print(f"  torch head dims: {torch_head.dims} | classes: {torch_head.classes}")

    # ── Verify identical predictions on real text embeddings ──────────────────
    sample = pd.read_parquet(CAL_SPLIT)["text"].tolist()[:300]
    emb = body.encode(sample, convert_to_numpy=True, show_progress_bar=False)
    p_sklearn = np.asarray(mlp.predict_proba(emb))
    if hasattr(p_sklearn, "numpy"):
        p_sklearn = p_sklearn.numpy()
    p_torch = torch_head.predict_proba(emb)

    max_abs = float(np.max(np.abs(p_sklearn - p_torch)))
    argmax_agree = float((np.argmax(p_sklearn, 1) == np.argmax(p_torch, 1)).mean())
    print("\n" + "=" * 56)
    print("VERIFICATION (sklearn head vs torch head, 300 samples)")
    print("=" * 56)
    print(f"  max abs prob diff   : {max_abs:.3e}")
    print(f"  argmax agreement    : {argmax_agree*100:.2f}%")
    ok = max_abs < 1e-4 and argmax_agree == 1.0
    print(f"  status              : {'IDENTICAL' if ok else 'MISMATCH'}")
    print("=" * 56)

    if not ok:
        print("Refusing to save — predictions differ. Investigate before integrating.")
        sys.exit(1)

    torch_head.save(OUT_PATH)
    print(f"Saved portable torch head -> {OUT_PATH}")


if __name__ == "__main__":
    main()
