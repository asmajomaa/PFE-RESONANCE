"""
scripts/generate_hard_negatives.py
==================================
Builds a hard-negative training set for the prerequisite projector.

Problem this solves:
  InfoNCE with in-batch RANDOM negatives is too easy — a model wins it by
  preserving raw semantic similarity, so the projector becomes a near-identity
  map (lift over raw Nomic was only +0.018 AUC on DBE-KT22). Hard negatives
  force the projector to push apart pairs that look similar but are NOT
  prerequisites.

Mining strategy (windowed, to avoid false negatives):
  For each positive pair (anchor → prerequisite) we rank all other concepts by
  raw cosine to the anchor, drop the anchor / positive / any known prerequisite
  (either direction), then RANDOMLY SAMPLE n_neg from the top-`knn` eligible
  neighbours. We deliberately do NOT take the single closest neighbours: the
  graph is incomplete, so the very hardest neighbour is often an UNLABELLED true
  prerequisite (a false negative). Sampling from a top-K window keeps negatives
  hard while avoiding that trap (cf. RocketQA / ANCE). Use --hardest to override.

Input:   data/prerequisite_pairs.parquet  (real sources only: AL-CPL, LectureBank)
Output:  data/prerequisite_pairs_hard.parquet
         columns: anchor_text, positive_text, hard_neg_1 .. hard_neg_N

Usage:
    python scripts/generate_hard_negatives.py
    python scripts/generate_hard_negatives.py --n-neg 3 --knn 20 --seed 42
    python scripts/generate_hard_negatives.py --hardest      # take top-n_neg (risky)
"""

import argparse
import hashlib
import logging
import sys
from pathlib import Path

import numpy as np
import pandas as pd

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
logger = logging.getLogger("generate_hard_negatives")

REAL_SOURCES   = {"AL-CPL", "LectureBank"}
DEFAULT_PAIRS  = Path("data/prerequisite_pairs.parquet")
DEFAULT_CACHE  = Path("data/projector_emb_cache.npz")
DEFAULT_OUT    = Path("data/prerequisite_pairs_hard.parquet")
NOMIC_MODEL_ID = "nomic-ai/nomic-embed-text-v1.5"


def _hash(t: str) -> str:
    return hashlib.sha256(t.encode()).hexdigest()[:16]


def load_or_compute_embeddings(texts: list[str], cache_path: Path) -> dict[str, np.ndarray]:
    """Load raw Nomic embeddings from cache; compute+persist any that are missing."""
    cache: dict[str, np.ndarray] = {}
    if cache_path.exists():
        data = np.load(cache_path, allow_pickle=True)
        for k, e in zip(data["keys"], data["embeddings"]):
            cache[k] = e
        logger.info("Loaded %d cached embeddings", len(cache))

    missing = [t for t in texts if _hash(t) not in cache]
    if missing:
        logger.info("Computing %d missing embeddings with Nomic ...", len(missing))
        try:
            import torch
            from sentence_transformers import SentenceTransformer
        except ImportError:
            logger.error("sentence-transformers/torch required to embed missing texts.")
            sys.exit(1)
        device = "cuda" if torch.cuda.is_available() else "cpu"
        model = SentenceTransformer(NOMIC_MODEL_ID, trust_remote_code=True, device=device)
        embs = model.encode(missing, batch_size=32, normalize_embeddings=True,
                            convert_to_numpy=True, show_progress_bar=True)
        for t, e in zip(missing, embs):
            cache[_hash(t)] = e.astype(np.float32)
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(cache_path,
                            keys=list(cache.keys()),
                            embeddings=np.array(list(cache.values()), dtype=np.float32))
        logger.info("Cache updated -> %s", cache_path)

    return {t: cache[_hash(t)] for t in texts}


def main(args):
    pairs_path = Path(args.pairs)
    if not pairs_path.exists():
        logger.error("Pairs file not found: %s", pairs_path); sys.exit(1)

    df = pd.read_parquet(pairs_path)
    real = df[df["source"].isin(REAL_SOURCES)].reset_index(drop=True)
    logger.info("Real pairs (%s): %d", ", ".join(sorted(REAL_SOURCES)), len(real))

    concepts = sorted(set(real["anchor_text"]) | set(real["positive_text"]))
    logger.info("Unique concepts: %d", len(concepts))

    if len(concepts) <= args.n_neg + 1:
        logger.error("Too few concepts (%d) to mine %d negatives.", len(concepts), args.n_neg)
        sys.exit(1)

    # Embeddings already L2-normalised by Nomic (normalize_embeddings=True) — no re-norm.
    emb_map = load_or_compute_embeddings(concepts, Path(args.emb_cache))
    idx_of  = {c: i for i, c in enumerate(concepts)}
    E = np.stack([emb_map[c] for c in concepts]).astype(np.float32)  # [C, 768], unit vectors
    sim = E @ E.T                                                     # [C, C] cosine

    # Forbidden set: concepts with a true prerequisite link to the anchor in EITHER
    # direction. The projector learns an *undirected* relatedness signal, so a real
    # prereq is genuinely "close" — sampling it as a negative would be a false negative.
    forbidden: dict[str, set] = {c: set() for c in concepts}
    for a, p in zip(real["anchor_text"], real["positive_text"]):
        forbidden[a].add(p)
        forbidden[p].add(a)

    rng = np.random.default_rng(args.seed)
    rows = []
    skipped = 0
    all_hard_cos = []

    for _, r in real.iterrows():
        a, p = r["anchor_text"], r["positive_text"]
        a_idx = idx_of[a]

        # Eligible neighbours, ranked by cosine to the anchor (descending).
        order = np.argsort(sim[a_idx])[::-1]
        eligible = [concepts[j] for j in order
                    if concepts[j] != a and concepts[j] != p and concepts[j] not in forbidden[a]]

        if len(eligible) < args.n_neg:
            skipped += 1
            continue

        if args.hardest:
            # Take the single closest eligible neighbours (maximally hard; false-negative risk).
            picked = eligible[:args.n_neg]
        else:
            # Sample n_neg from the top-`knn` eligible window — hard but robust to
            # unlabelled true prerequisites sitting at rank 1.
            pool = eligible[:max(args.knn, args.n_neg)]
            choose = rng.choice(len(pool), size=args.n_neg, replace=False)
            picked = [pool[k] for k in choose]

        for hn in picked:
            all_hard_cos.append(float(sim[a_idx, idx_of[hn]]))

        row = {"anchor_text": a, "positive_text": p}
        for k, hn in enumerate(picked, start=1):
            row[f"hard_neg_{k}"] = hn
        rows.append(row)

    out_df = pd.DataFrame(rows)
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_df.to_parquet(out_path, index=False)

    # ── Report ────────────────────────────────────────────────────────────
    print("\n" + "=" * 60)
    print("HARD-NEGATIVE GENERATION COMPLETE")
    print("=" * 60)
    print(f"  Input real pairs:     {len(real)}")
    print(f"  Pairs with negatives: {len(out_df)}  (skipped {skipped})")
    print(f"  Negatives per pair:   {args.n_neg}")
    print(f"  Mining mode:          {'hardest top-n' if args.hardest else f'sample from top-{args.knn}'}")
    print(f"  Output:               {out_path}")

    if all_hard_cos:
        avg_hard = float(np.mean(all_hard_cos))
        mask = ~np.eye(len(concepts), dtype=bool)
        avg_random = float(sim[mask].mean())
        print(f"\n  Hardness verification:")
        print(f"    Avg cosine(anchor, hard_neg): {avg_hard:.4f}")
        print(f"    Avg cosine(random pair):      {avg_random:.4f}")
        print(f"    Hard/Random ratio:            {avg_hard / max(avg_random, 1e-6):.2f}x  (>1 = genuinely hard)")

    if len(out_df):
        s = out_df.iloc[0]
        ai = idx_of[s["anchor_text"]]
        print(f"\n  Sample pair:")
        print(f"    anchor:       {s['anchor_text']}")
        print(f"    positive:     {s['positive_text']}  (cos={sim[ai, idx_of[s['positive_text']]]:.3f})")
        for k in range(1, args.n_neg + 1):
            hn = s[f"hard_neg_{k}"]
            print(f"    hard_neg_{k}:   {hn}  (cos={sim[ai, idx_of[hn]]:.3f})")
    print("=" * 60)
    print("Next: python resoencoder/training/train_projector.py --hard-pairs", out_path)


def parse_args():
    p = argparse.ArgumentParser(description="Mine hard negatives for the prerequisite projector")
    p.add_argument("--pairs",     default=str(DEFAULT_PAIRS))
    p.add_argument("--emb-cache", default=str(DEFAULT_CACHE))
    p.add_argument("--out",       default=str(DEFAULT_OUT))
    p.add_argument("--n-neg",     type=int, default=3, help="Hard negatives per positive pair")
    p.add_argument("--knn",       type=int, default=20, help="Top-K window to sample negatives from")
    p.add_argument("--seed",      type=int, default=42, help="Random seed for sampling")
    p.add_argument("--hardest",   action="store_true",
                   help="Take the absolute closest neighbours (max hardness, false-negative risk)")
    return p.parse_args()


if __name__ == "__main__":
    main(parse_args())
