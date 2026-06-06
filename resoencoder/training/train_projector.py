"""
Supervised contrastive training of ResonanceProjectorV3.

Maps 768d Nomic embeddings → 256d prerequisite space.
Uses InfoNCE loss with in‑batch negatives and evaluates with a
cosine‑similarity gap metric (positive vs. negative pairs).

Checkpoint gate: mean cosine gap > MIN_COS_GAP (default 0.05).
Final F1 evaluation should be done separately using a prerequisite graph
(e.g. DBE‑KT22) after training.
"""

import argparse
import hashlib
import json
import logging
import sys
import time
from pathlib import Path
from typing import Dict, List, Tuple

# Ensure project root is on sys.path regardless of working directory
_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

import numpy as np
import pandas as pd
import torch
import torch.nn as nn
import torch.nn.functional as F
from torch.utils.data import DataLoader, Dataset

logger = logging.getLogger("train_projector")
logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")

from resoencoder.core.projection_networks import ResonanceProjectorV3

# ─── Constants ────────────────────────────────────────────────────────────
NOMIC_MODEL_ID = "nomic-ai/nomic-embed-text-v1.5"
EMB_DIM = 768
PROJ_DIM = 256

# Default paths (relative to project root, overridable via CLI)
DEFAULT_PAIRS = Path("data/prerequisite_pairs.parquet")
DEFAULT_EMB_CACHE = Path("data/projector_emb_cache.npz")
DEFAULT_OUTPUT = Path("models")

# ---------------------------------------------------------------------------
# Dataset
# ---------------------------------------------------------------------------
class PrerequisitePairDataset(Dataset):
    """Yields (anchor_emb, positive_emb) float32 tensors."""

    def __init__(self, anchors: np.ndarray, positives: np.ndarray):
        self.anchors = torch.from_numpy(anchors.astype(np.float32))
        self.positives = torch.from_numpy(positives.astype(np.float32))

    def __len__(self):
        return len(self.anchors)

    def __getitem__(self, idx):
        return self.anchors[idx], self.positives[idx]


# ---------------------------------------------------------------------------
# InfoNCE Loss (unchanged from original)
# ---------------------------------------------------------------------------
class InfoNCELoss(nn.Module):
    def __init__(self, temperature: float = 0.10):
        super().__init__()
        self.tau = temperature

    def forward(self, z_a: torch.Tensor, z_p: torch.Tensor) -> torch.Tensor:
        B = z_a.size(0)
        sim_ap = (z_a @ z_p.T) / self.tau
        sim_pa = (z_p @ z_a.T) / self.tau
        labels = torch.arange(B, device=z_a.device)
        return (F.cross_entropy(sim_ap, labels) + F.cross_entropy(sim_pa, labels)) / 2.0


class HardNegInfoNCELoss(nn.Module):
    """
    InfoNCE with explicit hard negatives + in-batch negatives.

    For each anchor i the candidate set is:
      - every positive in the batch (B of them; diagonal i is the true match)
      - every hard negative in the batch (B*N of them)
    The label is i (its own positive). This forces the anchor's positive to beat
    both the easy in-batch negatives AND the semantically-close hard negatives.
    """

    def __init__(self, temperature: float = 0.10):
        super().__init__()
        self.tau = temperature

    def forward(self, z_anc: torch.Tensor, z_pos: torch.Tensor,
                z_hn: torch.Tensor) -> torch.Tensor:
        # z_anc [B,D], z_pos [B,D], z_hn [B,N,D]  (all L2-normalised by the model)
        B, N, D = z_hn.shape
        logits_pos = z_anc @ z_pos.T                       # [B, B]  in-batch, diag = positive
        logits_hn  = z_anc @ z_hn.reshape(B * N, D).T      # [B, B*N] hard negatives
        logits = torch.cat([logits_pos, logits_hn], dim=1) / self.tau
        labels = torch.arange(B, device=z_anc.device)
        return F.cross_entropy(logits, labels)


class HardNegPairDataset(Dataset):
    """Yields (anchor_emb, positive_emb, hardneg_embs[N,D]) float32 tensors."""

    def __init__(self, anchors: np.ndarray, positives: np.ndarray, hardnegs: np.ndarray):
        self.anchors   = torch.from_numpy(anchors.astype(np.float32))
        self.positives = torch.from_numpy(positives.astype(np.float32))
        self.hardnegs  = torch.from_numpy(hardnegs.astype(np.float32))   # [P, N, D]

    def __len__(self):
        return len(self.anchors)

    def __getitem__(self, idx):
        return self.anchors[idx], self.positives[idx], self.hardnegs[idx]


# ---------------------------------------------------------------------------
# Embedding helper (unchanged core logic, but refactored for clarity)
# ---------------------------------------------------------------------------
def _load_nomic_model(device: str):
    from sentence_transformers import SentenceTransformer
    logger.info("Loading Nomic model on %s ...", device)
    return SentenceTransformer(NOMIC_MODEL_ID, trust_remote_code=True, device=device)


def compute_embeddings(texts: List[str], cache_path: Path, force: bool = False,
                       embed_batch_size: int = 32) -> Dict[str, np.ndarray]:
    cache: Dict[str, np.ndarray] = {}
    if cache_path.exists() and not force:
        data = np.load(cache_path, allow_pickle=True)
        for key, emb in zip(data["keys"], data["embeddings"]):
            cache[key] = emb
        logger.info("Loaded %d cached embeddings", len(cache))

    def _hash(t: str) -> str:
        return hashlib.sha256(t.encode()).hexdigest()[:16]

    missing = [t for t in texts if _hash(t) not in cache]
    logger.info("%d texts need embedding (%d already cached)", len(missing), len(texts) - len(missing))

    if missing:
        device = "cuda" if torch.cuda.is_available() else "cpu"
        model = _load_nomic_model(device)
        t0 = time.time()
        # reduce batch size if OOM, but allow CLI control
        embs = model.encode(missing, batch_size=embed_batch_size,
                            show_progress_bar=True, normalize_embeddings=True,
                            convert_to_numpy=True)
        elapsed = time.time() - t0
        logger.info("Embedded %d texts in %.1fs (%.1f texts/s)", len(missing), elapsed, len(missing) / elapsed)

        for text, emb in zip(missing, embs):
            cache[_hash(text)] = emb.astype(np.float32)

        cache_path.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(cache_path,
                            keys=list(cache.keys()),
                            embeddings=np.array(list(cache.values()), dtype=np.float32))
        logger.info("Embedding cache saved -> %s (%d entries)", cache_path, len(cache))

    return {t: cache[_hash(t)] for t in texts}


# ---------------------------------------------------------------------------
# Validation: compute cosine similarity gap between positive and negative pairs
# ---------------------------------------------------------------------------
@torch.no_grad()
def evaluate_cosine_gap(model, val_ds, device, n_neg=9):
    """
    For each anchor, compute cosine similarity with its positive and with
    n_neg random negatives (sampled from other positives). Returns:
      - recall@1 (positive ranks first)
      - mean positive cosine
      - mean negative cosine
      - gap = mean(positive) - mean(negative)
    """
    model.eval()
    anchors = val_ds.anchors.to(device)
    positives = val_ds.positives.to(device)
    N = len(anchors)

    # Project all
    proj_anc = model(anchors)          # [N, 256]
    proj_pos = model(positives)        # [N, 256]

    # Random indices for negatives (avoid self)
    rng = np.random.default_rng(0)
    neg_idx = np.array([rng.choice([j for j in range(N) if j != i], size=n_neg, replace=False) for i in range(N)])

    sim_pos = (proj_anc * proj_pos).sum(dim=-1)                # [N]
    sim_neg = (proj_anc.unsqueeze(1) * proj_pos[neg_idx]).sum(dim=-1)  # [N, n_neg]

    # Recall@1: positive > all negatives
    correct = (sim_pos > sim_neg.max(dim=-1).values).sum().item()
    recall = correct / N

    mean_pos = sim_pos.mean().item()
    mean_neg = sim_neg.mean().item()
    gap = mean_pos - mean_neg
    model.train()
    return recall, mean_pos, mean_neg, gap


# ---------------------------------------------------------------------------
# Training
# ---------------------------------------------------------------------------
def train(args):
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    logger.info("Device: %s", device)
    if device.type == "cuda":
        logger.info("GPU: %s | VRAM: %.1f GB",
                    torch.cuda.get_device_name(0),
                    torch.cuda.get_device_properties(0).total_memory / 1e9)

    use_hard = bool(getattr(args, "hard_pairs", "") or "")

    if use_hard:
        # ── HARD-NEGATIVE MODE ────────────────────────────────────────────
        # Input has columns: anchor_text, positive_text, hard_neg_1..N
        # (produced by scripts/generate_hard_negatives.py).
        hp = Path(args.hard_pairs)
        if not hp.exists():
            logger.error("Hard-pairs file not found: %s — run scripts/generate_hard_negatives.py", hp)
            sys.exit(1)
        hpairs = pd.read_parquet(hp)
        neg_cols = [c for c in hpairs.columns if c.startswith("hard_neg_")]
        logger.info("Loaded %d hard-negative rows | %d negatives/pair", len(hpairs), len(neg_cols))

        texts = set(hpairs["anchor_text"]) | set(hpairs["positive_text"])
        for c in neg_cols:
            texts |= set(hpairs[c])
        unique_texts = list(texts)
        logger.info("Unique texts: %d", len(unique_texts))
        text_to_emb = compute_embeddings(unique_texts, Path(args.emb_cache),
                                         args.force_reembed, args.embed_batch_size)

        keep = hpairs["anchor_text"].isin(text_to_emb) & hpairs["positive_text"].isin(text_to_emb)
        for c in neg_cols:
            keep &= hpairs[c].isin(text_to_emb)
        hpairs = hpairs[keep].reset_index(drop=True)
        logger.info("Valid hard-neg rows: %d", len(hpairs))

        anchor_embs   = np.stack([text_to_emb[t] for t in hpairs["anchor_text"]])
        positive_embs = np.stack([text_to_emb[t] for t in hpairs["positive_text"]])
        hardneg_embs  = np.stack(
            [np.stack([text_to_emb[t] for t in hpairs[c]]) for c in neg_cols], axis=1
        )  # [P, N, D]

        rng = np.random.default_rng(42)
        idx = rng.permutation(len(hpairs))
        split = int(len(idx) * 0.85)
        tr, va = idx[:split], idx[split:]
        train_ds = HardNegPairDataset(anchor_embs[tr], positive_embs[tr], hardneg_embs[tr])
        val_ds   = PrerequisitePairDataset(anchor_embs[va], positive_embs[va])
        logger.info("Train pairs: %d | Val pairs: %d | Mode: HARD-NEGATIVE (%d negs/pair)",
                    len(train_ds), len(val_ds), len(neg_cols))
    else:
        # ── STANDARD MODE (in-batch random negatives) ─────────────────────
        pairs_path = Path(args.pairs)
        if not pairs_path.exists():
            logger.error("Pairs file not found: %s", pairs_path)
            sys.exit(1)
        pairs = pd.read_parquet(pairs_path)
        logger.info("Loaded %d pairs (all sources)", len(pairs))

        # Filter to expert-curated sources only — synthetic pairs (~73%) are noise
        if getattr(args, "real_only", True):
            REAL_SOURCES = {"AL-CPL", "LectureBank"}
            before = len(pairs)
            pairs = pairs[pairs["source"].isin(REAL_SOURCES)].reset_index(drop=True)
            logger.info("Filtered to real pairs only (%s): %d → %d pairs",
                        ", ".join(sorted(REAL_SOURCES)), before, len(pairs))

        unique_texts = list(set(pairs["anchor_text"].tolist() + pairs["positive_text"].tolist()))
        logger.info("Unique texts: %d", len(unique_texts))
        text_to_emb = compute_embeddings(unique_texts, Path(args.emb_cache),
                                         args.force_reembed, args.embed_batch_size)

        valid = pairs["anchor_text"].isin(text_to_emb) & pairs["positive_text"].isin(text_to_emb)
        pairs = pairs[valid].reset_index(drop=True)
        logger.info("Valid pairs: %d", len(pairs))

        anchor_embs = np.stack([text_to_emb[t] for t in pairs["anchor_text"]])
        positive_embs = np.stack([text_to_emb[t] for t in pairs["positive_text"]])

        rng = np.random.default_rng(42)
        idx = rng.permutation(len(pairs))
        split = int(len(idx) * 0.85)
        train_idx, val_idx = idx[:split], idx[split:]

        train_ds = PrerequisitePairDataset(anchor_embs[train_idx], positive_embs[train_idx])
        val_ds   = PrerequisitePairDataset(anchor_embs[val_idx], positive_embs[val_idx])
        logger.info("Train pairs: %d | Val pairs: %d | Mode: STANDARD", len(train_ds), len(val_ds))

    train_loader = DataLoader(train_ds, batch_size=args.batch, shuffle=True,
                              drop_last=False, num_workers=0, pin_memory=(device.type == "cuda"))

    # 4. Model, loss, optim, scheduler
    model = ResonanceProjectorV3(input_dim=EMB_DIM, output_dim=PROJ_DIM).to(device)
    if args.resume and Path(args.resume).exists():
        logger.info("Loading checkpoint from %s", args.resume)
        model.load_checkpoint(args.resume)

    criterion = HardNegInfoNCELoss(temperature=args.tau) if use_hard else InfoNCELoss(temperature=args.tau)
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=1e-4)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=args.epochs,
                                                           eta_min=args.lr * 0.01)
    scaler = torch.amp.GradScaler() if device.type == "cuda" else None

    # 5. Training loop
    output_dir = Path(args.output)
    output_dir.mkdir(parents=True, exist_ok=True)
    checkpoint_path = output_dir / ResonanceProjectorV3.CHECKPOINT_FILENAME
    best_gap = -1.0
    patience_counter = 0
    metrics_history = []

    for epoch in range(1, args.epochs + 1):
        model.train()
        total_loss = 0.0
        t0 = time.time()

        for batch in train_loader:
            optimizer.zero_grad(set_to_none=True)
            with torch.amp.autocast(device_type="cuda", enabled=scaler is not None):
                if use_hard:
                    anc, pos, hn = batch
                    anc, pos, hn = anc.to(device), pos.to(device), hn.to(device)
                    z_anc = model(anc)
                    z_pos = model(pos)
                    B, N, D = hn.shape
                    z_hn = model(hn.reshape(B * N, D)).reshape(B, N, -1)
                    loss = criterion(z_anc, z_pos, z_hn)
                else:
                    anc, pos = batch
                    anc, pos = anc.to(device), pos.to(device)
                    z_anc = model(anc)
                    z_pos = model(pos)
                    loss = criterion(z_anc, z_pos)

            if scaler:
                scaler.scale(loss).backward()
                scaler.unscale_(optimizer)
                nn.utils.clip_grad_norm_(model.parameters(), args.max_grad_norm)
                scaler.step(optimizer)
                scaler.update()
            else:
                loss.backward()
                nn.utils.clip_grad_norm_(model.parameters(), args.max_grad_norm)
                optimizer.step()

            total_loss += loss.item()

        scheduler.step()
        avg_loss = total_loss / len(train_loader)
        epoch_time = time.time() - t0

        # Validation
        recall, mean_pos, mean_neg, gap = evaluate_cosine_gap(model, val_ds, device, n_neg=9)
        logger.info("Epoch %02d | loss: %.4f | recall@1: %.3f | pos_cos: %.3f | neg_cos: %.3f | gap: %.4f | lr: %.2e | %.1fs",
                    epoch, avg_loss, recall, mean_pos, mean_neg, gap, scheduler.get_last_lr()[0], epoch_time)

        metrics_history.append({
            "epoch": epoch,
            "loss": avg_loss,
            "recall_at_1": recall,
            "cosine_gap": gap,
            "lr": scheduler.get_last_lr()[0]
        })

        # Checkpoint if cosine gap improved and meets gate
        if gap > best_gap:
            best_gap = gap
            patience_counter = 0
            if gap >= args.min_cos_gap:
                model.save_checkpoint(str(checkpoint_path), val_accuracy=gap, epoch=epoch)
                logger.info("✅ Checkpoint saved (gap=%.4f ≥ %.4f)", gap, args.min_cos_gap)
            else:
                logger.info("⚠️  gap=%.4f < gate=%.4f — checkpoint BLOCKED", gap, args.min_cos_gap)
        else:
            patience_counter += 1
            logger.info("No improvement. Patience: %d/%d", patience_counter, args.patience)

        if patience_counter >= args.patience:
            logger.info("Early stopping triggered.")
            break

    # 6. Final report
    print("\n" + "=" * 60)
    print("TRAINING COMPLETE")
    print("=" * 60)
    print(f"  Best cosine gap: {best_gap:.4f}")
    if Path(checkpoint_path).exists():
        size_mb = Path(checkpoint_path).stat().st_size / 1e6
        print(f"  Checkpoint: {checkpoint_path} ({size_mb:.1f} MB)")
        print("  Status: READY")
        # Save metrics
        with open(output_dir / "training_metrics.json", "w") as f:
            json.dump(metrics_history, f, indent=2)
    else:
        print("  Checkpoint: NOT SAVED")
        print(f"  Suggestions: lower --min-cos-gap (current {args.min_cos_gap}), more epochs, or more data")
    print("=" * 60)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def parse_args():
    p = argparse.ArgumentParser(description="Train ResonanceProjectorV3")
    p.add_argument("--pairs", default=str(DEFAULT_PAIRS), help="Parquet file with prerequisite pairs")
    p.add_argument("--emb-cache", default=str(DEFAULT_EMB_CACHE), help="Cache file for embeddings")
    p.add_argument("--output", default=str(DEFAULT_OUTPUT), help="Directory for checkpoints")
    p.add_argument("--epochs", type=int, default=30)
    p.add_argument("--batch", type=int, default=64)
    p.add_argument("--lr", type=float, default=1e-4)
    p.add_argument("--tau", type=float, default=0.10, help="InfoNCE temperature")
    p.add_argument("--min-cos-gap", type=float, default=0.05, help="Minimum cosine gap to save checkpoint")
    p.add_argument("--patience", type=int, default=5)
    p.add_argument("--real-only", action="store_true", default=True,
                   help="Use only expert-curated sources (AL-CPL, LectureBank) — excludes synthetic pairs")
    p.add_argument("--embed-batch-size", type=int, default=32, help="Batch size for embedding computation")
    p.add_argument("--force-reembed", action="store_true")
    p.add_argument("--max-grad-norm", type=float, default=1.0, help="Gradient clipping norm")
    p.add_argument("--resume", type=str, default="", help="Path to checkpoint to resume from")
    p.add_argument("--hard-pairs", type=str, default="",
                   help="Parquet of hard-negative triplets (anchor/positive/hard_neg_*) "
                        "from scripts/generate_hard_negatives.py. Enables hard-negative training.")
    return p.parse_args()

if __name__ == "__main__":
    train(parse_args())