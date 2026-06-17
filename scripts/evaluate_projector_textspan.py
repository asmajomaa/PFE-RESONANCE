"""
scripts/evaluate_projector_textspan.py
======================================
Phase 2.1 evaluation — score a ResonanceProjectorV3 checkpoint on DBE-KT22 using
the *description* of each concept (the text span the engine actually sees at
runtime), not the concept name. This is the fair, runtime-representative test.

DBE-KT22 already provides `concept_desc` / `prerequisite_desc` columns, so no
fetching is needed. Metrics mirror scripts/evaluate_projector.py (Table 4.7):
binary F1 / ROC-AUC / Avg-Precision (balanced link prediction) + Recall@1/3/5,
MRR, cosine gap.

Usage:
    python scripts/evaluate_projector_textspan.py --checkpoint models/textspan/nomic-v1.5_projector_v3.pt
    python scripts/evaluate_projector_textspan.py --checkpoint models/nomic-v1.5_projector_v3_OLD.pt
"""

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from sklearn.metrics import roc_auc_score, average_precision_score, f1_score

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from resoencoder.core.projection_networks import ResonanceProjectorV3

NOMIC_MODEL_ID = "nomic-ai/nomic-embed-text-v1.5"
DEFAULT_DBE = Path("data/raw/evaluation/dbe_kt22.csv")


def embed(texts, device):
    from sentence_transformers import SentenceTransformer
    m = SentenceTransformer(NOMIC_MODEL_ID, trust_remote_code=True, device=device)
    return m.encode(texts, batch_size=32, normalize_embeddings=True, convert_to_numpy=True,
                    show_progress_bar=False)


def recall_at_k(ranked, k):
    hits = total = 0
    for true_set, ranked_c in ranked:
        hits += len(set(ranked_c[:k]) & true_set); total += len(true_set)
    return hits / total if total else 0.0


def mrr(ranked):
    s = 0.0
    for true_set, ranked_c in ranked:
        for rank, c in enumerate(ranked_c, 1):
            if c in true_set:
                s += 1.0 / rank; break
    return s / len(ranked) if ranked else 0.0


def main(a):
    df = pd.read_csv(a.dbe_kt22)
    # concept -> description (use both columns to cover all nodes)
    desc = {}
    for _, r in df.iterrows():
        desc[str(r["concept"])] = str(r["concept_desc"]).strip()
        desc[str(r["prerequisite"])] = str(r["prerequisite_desc"]).strip()
    graph = {}
    for _, r in df.iterrows():
        graph.setdefault(str(r["concept"]), set()).add(str(r["prerequisite"]))

    nodes = sorted(desc.keys())
    idx = {n: i for i, n in enumerate(nodes)}
    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"DBE-KT22: {len(nodes)} concepts, {len(df)} edges | device={device} | ckpt={a.checkpoint}")

    raw = embed([desc[n] for n in nodes], device).astype(np.float32)  # [N,768]
    proj_model = ResonanceProjectorV3.load_checkpoint(a.checkpoint, device=device, min_accuracy=0.0)
    proj_model.eval()
    with torch.no_grad():
        P = proj_model(torch.from_numpy(raw).to(device)).cpu().numpy()  # [N,256]
    sim = P @ P.T

    # Ranking metrics
    ranked, tp_sims, ntp_sims = [], [], []
    for concept, prereqs in graph.items():
        if concept not in idx:
            continue
        ci = idx[concept]; s = sim[ci].copy(); s[ci] = -1
        ranked.append((prereqs, [nodes[i] for i in np.argsort(s)[::-1]]))
        for n in nodes:
            if n == concept:
                continue
            (tp_sims if n in prereqs else ntp_sims).append(float(sim[ci, idx[n]]))

    # Binary link prediction (balanced negatives) — same protocol as evaluate_projector.py
    true_edges = {(idx[c], idx[p]) for c, ps in graph.items() for p in ps if c in idx and p in idx}
    rng = np.random.default_rng(42); N = len(nodes); neg = set()
    while len(neg) < len(true_edges):
        x, y = rng.integers(0, N, 2)
        if x != y and (x, y) not in true_edges:
            neg.add((int(x), int(y)))
    y_true = np.array([1] * len(true_edges) + [0] * len(neg))
    scores = np.array([float(sim[x, y]) for x, y in true_edges] + [float(sim[x, y]) for x, y in neg])
    auc = roc_auc_score(y_true, scores); ap = average_precision_score(y_true, scores)
    best_f1, best_t = 0.0, 0.0
    for thr in np.linspace(scores.min(), scores.max(), 200):
        f = f1_score(y_true, (scores >= thr).astype(int), zero_division=0)
        if f > best_f1:
            best_f1, best_t = f, thr

    print(f"  Binary F1 (best thr={best_t:.3f}): {best_f1:.4f}")
    print(f"  ROC-AUC:            {auc:.4f}")
    print(f"  Avg Precision:      {ap:.4f}")
    print(f"  Recall@1 / @3 / @5: {recall_at_k(ranked,1):.4f} / {recall_at_k(ranked,3):.4f} / {recall_at_k(ranked,5):.4f}")
    print(f"  MRR:                {mrr(ranked):.4f}")
    print(f"  Cosine gap:         {np.mean(tp_sims)-np.mean(ntp_sims):.4f}  (pos={np.mean(tp_sims):.3f}, neg={np.mean(ntp_sims):.3f})")


def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--checkpoint", required=True)
    p.add_argument("--dbe-kt22", default=str(DEFAULT_DBE))
    return p.parse_args()


if __name__ == "__main__":
    main(parse_args())
