"""
Enhanced two-phase SetFit training — Config 4.

Improvements over baseline:
  1. Correct 5-band taxonomy: fundamental / foundational / applied / analytical / creative
  2. 128 samples/class contrastive cap (was 64)
  3. 3 epochs contrastive fine-tuning (was 1)
  4. CoSENTLoss: rank-based contrastive loss, better than CosineSimilarityLoss
  5. sklearn MLPClassifier head (256->128) instead of LogisticRegression
  6. Integrated temperature scaling on calibration split
  7. Mixed precision (use_amp=True)

Split: 80% train / 10% calibration / 10% test (stratified)
Base model: sentence-transformers/all-MiniLM-L6-v2 (from local cache)
"""

import json
import logging
import numpy as np
import pandas as pd
from pathlib import Path
from scipy.optimize import minimize_scalar
from sklearn.model_selection import train_test_split
from sklearn.metrics import accuracy_score, f1_score, classification_report
from sklearn.neural_network import MLPClassifier
from sklearn.utils import resample
from datasets import Dataset

try:
    from setfit import SetFitModel, Trainer, TrainingArguments
    from sentence_transformers.losses import CoSENTLoss
except ImportError:
    print("Error: setfit not installed. Run: pip install setfit")
    exit(1)

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
logger = logging.getLogger("train_setfit")

CSV_PATH   = Path("data/raw/pedagogical/monash_edm2022_bloom_taxonomy.csv")
OUTPUT_DIR = Path("models/setfit_resonance_v1")
CAL_DIR    = Path("data/calibration")
CAL_MODEL  = Path("models/setfit_calibration_v1")
BLOOM_COLS = ["Remember", "Understand", "Apply", "Analyze", "Evaluate", "Create"]

# 5-band taxonomy — correct per data strategy and engine resonance formula
LABELS = ["fundamental", "foundational", "applied", "analytical", "creative"]

BAND_MAP = {
    "Remember":   "fundamental",
    "Understand": "foundational",
    "Apply":      "applied",
    "Analyze":    "analytical",
    "Evaluate":   "analytical",
    "Create":     "creative",
}

CONTRASTIVE_MAX_PER_CLASS = 128
CONTRASTIVE_EPOCHS        = 3
BATCH_SIZE                = 32


def load_and_format_data(csv_path: Path) -> pd.DataFrame:
    logger.info(f"Loading dataset from {csv_path}")
    df = pd.read_csv(csv_path)
    rows = []
    for _, row in df.iterrows():
        text = str(row.get("Learning_outcome", "")).strip()
        if not text or text.lower() == "nan":
            continue
        for col in BLOOM_COLS:
            if str(row.get(col, 0)).strip() in ["1", "1.0", "True", "1.00"]:
                rows.append({"text": text, "label": BAND_MAP[col]})
                break
    mapped = pd.DataFrame(rows)
    logger.info(f"Extracted {len(mapped):,} samples across {len(LABELS)} bands")
    logger.info("Distribution:\n" + str(mapped["label"].value_counts()))
    return mapped


def fit_temperature(probs: np.ndarray, true_ids: np.ndarray) -> float:
    """Find optimal temperature T via NLL minimization on calibration set."""
    log_probs = np.log(np.clip(probs, 1e-8, 1.0))

    def nll(t):
        scaled = log_probs / t
        shifted = scaled - scaled.max(axis=1, keepdims=True)
        log_sum = np.log(np.exp(shifted).sum(axis=1, keepdims=True))
        log_softmax = shifted - log_sum
        return -log_softmax[np.arange(len(true_ids)), true_ids].mean()

    result = minimize_scalar(nll, bounds=(0.3, 5.0), method="bounded")
    return float(result.x)


def train_setfit_model():
    if not CSV_PATH.exists():
        logger.error(f"Dataset not found at {CSV_PATH}. Run: python scripts/prepare_edm2022.py")
        return

    full_df = load_and_format_data(CSV_PATH)

    # 80 / 10 / 10 stratified split
    train_df, temp_df = train_test_split(
        full_df, test_size=0.20, random_state=42, stratify=full_df["label"]
    )
    cal_df, test_df = train_test_split(
        temp_df, test_size=0.50, random_state=42, stratify=temp_df["label"]
    )
    logger.info(f"Train: {len(train_df):,}  |  Cal: {len(cal_df):,}  |  Test: {len(test_df):,}")

    CAL_DIR.mkdir(parents=True, exist_ok=True)
    cal_df.to_parquet(CAL_DIR / "setfit_cal_split.parquet", index=False)
    test_df.to_parquet(CAL_DIR / "setfit_test_split.parquet", index=False)
    logger.info(f"Splits saved to {CAL_DIR}/")

    # Phase 1 input: cap to 128/class
    train_capped = (
        train_df.groupby("label", group_keys=False)
        .apply(lambda x: x.sample(n=min(len(x), CONTRASTIVE_MAX_PER_CLASS), random_state=42))
        .reset_index(drop=True)
    )
    logger.info(f"Phase 1 input: {len(train_capped)} samples ({CONTRASTIVE_MAX_PER_CLASS}/class cap)")

    # Load base model from local cache
    _cache = Path.home() / ".cache/huggingface/hub/models--sentence-transformers--all-MiniLM-L6-v2/snapshots"
    _snaps = sorted(_cache.glob("*")) if _cache.exists() else []
    base_model = str(_snaps[0]) if _snaps else "sentence-transformers/all-MiniLM-L6-v2"
    logger.info(f"Base model: {base_model}")

    model = SetFitModel.from_pretrained(base_model, labels=LABELS)

    # Replace default LogisticRegression head with MLPClassifier (256->128)
    # Must assign after from_pretrained — passing model_head= causes duplicate kwarg error
    model.model_head = MLPClassifier(
        hidden_layer_sizes=(256, 128),
        activation="relu",
        max_iter=500,
        random_state=42,
    )

    # Phase 1: contrastive fine-tuning with CoSENTLoss (rank-based, better multi-class signal)
    # Steps estimate: 128 * 5 classes * 20 iterations * 2 / batch32 * 3 epochs = ~2,400 steps (~3-4 min GPU)
    args = TrainingArguments(
        batch_size=BATCH_SIZE,
        num_epochs=CONTRASTIVE_EPOCHS,
        num_iterations=20,
        loss=CoSENTLoss,
        use_amp=False,
        eval_strategy="no",
        save_strategy="no",
        load_best_model_at_end=False,
    )

    trainer = Trainer(
        model=model,
        args=args,
        train_dataset=Dataset.from_pandas(train_capped.reset_index(drop=True)),
        metric="accuracy",
    )

    logger.info("Phase 1: Contrastive fine-tuning (CoSENTLoss, 3 epochs, 128/class)...")
    trainer.train()
    logger.info("Phase 1 complete.")

    # Phase 2: encode full 17K training split, fit MLP head
    logger.info(f"Phase 2: Encoding {len(train_df):,} training samples...")
    train_texts  = train_df["text"].tolist()
    train_labels = train_df["label"].tolist()

    train_embeddings = model.model_body.encode(
        train_texts, batch_size=64, show_progress_bar=True, convert_to_numpy=True
    )

    # Oversample minority classes to ~median size so the MLP head sees a balanced distribution.
    # fundamental (1,185) is 4.5x smaller than applied (5,801) — without this, fundamental F1 degrades.
    OVERSAMPLE_TARGET = 5000
    emb_list, lab_list = [], []
    for lbl in LABELS:
        idxs = [i for i, l in enumerate(train_labels) if l == lbl]
        emb_cls = train_embeddings[idxs]
        if len(idxs) < OVERSAMPLE_TARGET:
            emb_cls = resample(emb_cls, n_samples=OVERSAMPLE_TARGET, random_state=42, replace=True)
            lab_cls = [lbl] * OVERSAMPLE_TARGET
        else:
            lab_cls = [lbl] * len(idxs)
        emb_list.append(emb_cls)
        lab_list.extend(lab_cls)
    train_embeddings_bal = np.vstack(emb_list)
    train_labels_bal     = lab_list
    logger.info(f"Phase 2: Balanced training set: {len(train_labels_bal):,} samples (oversampled minority classes to {OVERSAMPLE_TARGET})")

    logger.info("Phase 2: Fitting MLP head on balanced train split...")
    model.model_head.fit(train_embeddings_bal, train_labels_bal)
    logger.info("Phase 2 complete.")

    # Evaluation on held-out test set
    logger.info(f"Evaluating on {len(test_df):,} test samples...")
    test_texts  = test_df["text"].tolist()
    test_labels = test_df["label"].tolist()

    test_embeddings = model.model_body.encode(
        test_texts, batch_size=64, show_progress_bar=True, convert_to_numpy=True
    )
    preds = model.model_head.predict(test_embeddings)

    acc = accuracy_score(test_labels, preds)
    f1  = f1_score(test_labels, preds, average="macro")

    print("\n" + "=" * 60)
    print("SETFIT TIER-1 — FINAL TEST RESULTS")
    print("=" * 60)
    print(f"  Accuracy (macro):  {acc:.4f}")
    print(f"  F1 (macro):        {f1:.4f}")
    print(f"  Target:            Accuracy >= 0.90")
    print()
    print(classification_report(test_labels, preds, target_names=sorted(set(test_labels))))
    print("=" * 60)

    # Integrated temperature scaling on calibration set
    logger.info("Fitting temperature scaling on calibration set...")
    cal_texts      = cal_df["text"].tolist()
    cal_labels_str = cal_df["label"].tolist()
    cal_label_ids  = np.array([LABELS.index(l) for l in cal_labels_str])

    cal_embeddings = model.model_body.encode(
        cal_texts, batch_size=64, show_progress_bar=False, convert_to_numpy=True
    )
    cal_probs = model.model_head.predict_proba(cal_embeddings)
    T = fit_temperature(cal_probs, cal_label_ids)
    logger.info(f"Optimal temperature: T = {T:.4f}")

    CAL_MODEL.mkdir(parents=True, exist_ok=True)
    np.save(CAL_MODEL / "temperature.npy", np.array([T]))
    with open(CAL_MODEL / "labels.json", "w") as f:
        json.dump(LABELS, f)
    logger.info(f"Temperature scaling saved to {CAL_MODEL}/")

    # Save model
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(str(OUTPUT_DIR))
    logger.info(f"Model saved to {OUTPUT_DIR}/")
    logger.info("Next: python resoencoder/training/train_cross_encoder.py")


if __name__ == "__main__":
    train_setfit_model()
