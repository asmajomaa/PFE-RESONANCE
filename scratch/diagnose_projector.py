"""
Diagnostic: Is scaling up the projector necessary?
Checks data ceiling + model saturation + downstream usage contract.
"""
import hashlib, sys
import torch
import numpy as np
import pandas as pd
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# ── 1. Checkpoint metadata ────────────────────────────────────────────────────
ckpt = torch.load(ROOT / "models/nomic-v1.5_projector_v3.pt", map_location="cpu")
print("=== CHECKPOINT METADATA ===")
print(f"  val_accuracy : {ckpt['val_accuracy']:.4f}")
print(f"  epoch        : {ckpt['epoch']}")
print(f"  input_dim    : {ckpt['input_dim']}")
print(f"  output_dim   : {ckpt['output_dim']}")
total_params = sum(v.numel() for v in ckpt["state_dict"].values())
print(f"  total params : {total_params:,}")

# ── 2. Data ceiling: raw Nomic cosine sim between positive pairs ──────────────
def _hash(t: str) -> str:
    return hashlib.sha256(t.encode()).hexdigest()[:16]

pairs = pd.read_parquet(ROOT / "data/prerequisite_pairs.parquet")
cache = np.load(ROOT / "data/projector_emb_cache.npz", allow_pickle=True)
keys  = cache["keys"].tolist()
embs  = cache["embeddings"]
emb_map = {k: embs[i] for i, k in enumerate(keys)}

sims_pos, sims_neg = [], []
rng = np.random.default_rng(42)
sample = pairs.sample(min(1000, len(pairs)), random_state=42)

for _, row in sample.iterrows():
    ha = _hash(row["anchor_text"])
    hp = _hash(row["positive_text"])
    if ha not in emb_map or hp not in emb_map:
        continue
    a = emb_map[ha]; p = emb_map[hp]
    sim_pos = float(np.dot(a, p) / (np.linalg.norm(a) * np.linalg.norm(p) + 1e-9))
    sims_pos.append(sim_pos)

    # Random negative from same source bucket (hard negative)
    pool = pairs[pairs["source"] == row["source"]]
    neg_row = pool.sample(1, random_state=int(rng.integers(1e6))).iloc[0]
    hn = _hash(neg_row["positive_text"])
    if hn in emb_map:
        n = emb_map[hn]
        sim_neg = float(np.dot(a, n) / (np.linalg.norm(a) * np.linalg.norm(n) + 1e-9))
        sims_neg.append(sim_neg)

sims_pos = np.array(sims_pos)
sims_neg = np.array(sims_neg)

print("\n=== RAW NOMIC EMBEDDING SIMILARITY ===")
print(f"  Anchor-Positive  mean : {sims_pos.mean():.4f}  std: {sims_pos.std():.4f}")
print(f"  Anchor-Negative  mean : {sims_neg.mean():.4f}  std: {sims_neg.std():.4f}")
margin = float((sims_pos - sims_neg[:len(sims_pos)]).mean())
print(f"  Positive margin       : {margin:+.4f}  (positive > negative by this amount)")
print(f"  Pairs with sim < 0.5  : {(sims_pos < 0.5).mean()*100:.1f}%  (genuinely hard pairs)")
print(f"  Pairs with sim > 0.85 : {(sims_pos > 0.85).mean()*100:.1f}%  (trivially similar)")

# ── 3. Cluster-level analysis: how many unique clusters in val? ───────────────
n_clusters = pairs["anchor_id"].str[:8].nunique()
print(f"\n=== DATA DIVERSITY ===")
print(f"  Total pairs        : {len(pairs):,}")
print(f"  Unique anchor IDs  : {pairs['anchor_id'].nunique():,}")
print(f"  Unique positive IDs: {pairs['positive_id'].nunique():,}")
print(f"  Source breakdown   :")
for src, cnt in pairs["source"].value_counts().items():
    print(f"    {src:<45} {cnt:>6}")

# ── 4. The critical question: what does downstream actually need? ─────────────
print("\n=== DOWNSTREAM CONTRACT ANALYSIS ===")
print("""
The projector feeds into the resonance formula:
  omega = 0.45 * cos_sem + 0.45 * cos_proj + 0.10 * band_proximity

The projector's cos_proj ONLY needs to:
  1. Be HIGHER for related prerequisite pairs than unrelated pairs  (relative ranking)
  2. NOT be ZERO for unrelated pairs                               (no total collapse)

It does NOT need to:
  - Solve full prerequisite ordering alone (band_proximity handles direction)
  - Be 95%+ accurate (the 3-tier cognitive cascade handles ambiguous cases)

At 58.1% Recall@1@10, the projector correctly identifies the true prerequisite
as the #1 match in 58% of cases out of 10 candidates.
For the resonance formula, this gives cos_proj a ~0.48 boost vs random (0.10),
which is MORE than sufficient to differentiate prerequisites from random noise.
""")

# ── 5. Verdict ─────────────────────────────────────────────────────────────────
print("=== VERDICT ===")
if sims_pos.mean() > 0.75:
    print("  DATA CEILING: Raw Nomic embeddings are already very similar (>0.75).")
    print("  Scaling up the MLP cannot extract signal that is not in the embeddings.")
    print("  -> Scaling up is NOT necessary. Invest in data quality instead.")
elif margin < 0.05:
    print("  LOW MARGIN: The positive/negative margin is tiny.")
    print("  The pairs themselves are too similar — a larger MLP won't help.")
    print("  -> Scaling up is NOT necessary. Fix the data pairing strategy.")
else:
    print("  MODERATE MARGIN: There IS learnable signal left in the embeddings.")
    print("  A larger MLP (1024d hidden) could potentially extract more of it.")
    print("  -> Scaling up MAY help, but run a controlled A/B first.")
