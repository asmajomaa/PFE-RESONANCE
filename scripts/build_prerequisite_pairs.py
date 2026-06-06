"""
scripts/build_prerequisite_pairs.py
====================================
Mines pedagogical prerequisite pairs.
Uses within-cluster band pairs + topically-grounded Bloom taxonomy pairs.
"""
import argparse, hashlib, logging, random, sys
from pathlib import Path
from typing import List, Set
import numpy as np
import pandas as pd
from tqdm import tqdm

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s",
                    handlers=[logging.StreamHandler(sys.stdout)])
logger = logging.getLogger("build_prerequisite_pairs")

MIN_TEXT  = 30
BLOOM_ORDER = ["Remember","Understand","Apply","Analyze","Evaluate","Create"]
CONCEPT_PAIRS_CSV = Path("data/raw/prerequisite/prerequisite_pairs_combined.csv")

def make_id(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:12]

def _filter_text(df: pd.DataFrame) -> pd.DataFrame:
    return df[df["text"].apply(lambda t: isinstance(t, str) and len(t.strip()) >= MIN_TEXT)].copy()

def get_significant_words(text: str) -> Set[str]:
    """Helper to extract unique lowercased words of length > 4 for topic matching."""
    return {w.strip(".,;:?!()\"'") for w in text.lower().split() if len(w) > 4}

def mine_band_pairs(df: pd.DataFrame, max_pairs: int = 15_000) -> pd.DataFrame:
    """
    For every cluster, generate ALL (anchor, positive) pairs where:
      adv_score_positive - fund_score_anchor > 0
    adv_score = analytical + creative
    This guarantees topical relatedness (same cluster) + cognitive ordering.
    """
    logger.info("Mining within-cluster band pairs from %d rows ...", len(df))
    df = _filter_text(df).copy()
    df["_adv"] = df["analytical"] + df["creative"]
    df["_fund"] = df["fundamental"]

    records: List[dict] = []
    for cid in tqdm(df["cluster_id"].dropna().unique(), desc="Clusters"):
        cl = df[df["cluster_id"] == cid].reset_index(drop=True)
        if len(cl) < 2:
            continue
        # Sort: most fundamental first, most adv last
        cl_sorted = cl.sort_values("_fund", ascending=False).reset_index(drop=True)
        n = len(cl_sorted)
        for i in range(n):
            a = cl_sorted.iloc[i]
            for j in range(i + 1, n):
                p = cl_sorted.iloc[j]
                gap = float(p["_adv"]) - float(a["_fund"])
                if gap <= 0:
                    continue
                if a["id"] == p["id"]:
                    continue
                conf = float(np.sqrt(float(a["confidence"]) * float(p["confidence"])))
                records.append({
                    "anchor_id":    a["id"],
                    "anchor_text":  a["text"].strip(),
                    "positive_id":  p["id"],
                    "positive_text": p["text"].strip(),
                    "source":       "band_within_cluster",
                    "difficulty_gap": round(gap, 4),
                    "confidence":   round(conf, 4),
                })

    out = pd.DataFrame(records)
    logger.info("  Band pairs mined: %d", len(out))
    if len(out) > max_pairs:
        out = out.sample(n=max_pairs, random_state=42).reset_index(drop=True)
    return out

def mine_bloom_pairs(bloom_csv: Path, max_pairs: int = 5_000) -> pd.DataFrame:
    """
    Mines Bloom pairs by ensuring they share at least 2 significant words.
    This guarantees we pair topically-related outcomes rather than random ones.
    """
    if not bloom_csv.exists():
        logger.warning("Bloom CSV not found: %s -- skipping.", bloom_csv)
        return pd.DataFrame()
    logger.info("Mining Bloom pairs from %s ...", bloom_csv)
    df = pd.read_csv(bloom_csv)
    col_map = {c.lower(): c for c in df.columns}
    text_col = next((col_map[k] for k in ["learning_outcome","text","outcome"] if k in col_map), None)
    if text_col is None:
        logger.warning("Cannot find text column in Bloom CSV -- skipping.")
        return pd.DataFrame()
    bloom_present = [c for c in BLOOM_ORDER if c in df.columns]
    if not bloom_present:
        return pd.DataFrame()
    df["_level"] = df[bloom_present].idxmax(axis=1).map({b: i for i, b in enumerate(BLOOM_ORDER)})
    df["_text"] = df[text_col].astype(str).str.strip()
    df = df[df["_text"].str.len() >= MIN_TEXT].copy()
    
    # Store word sets for fast overlap checking
    df["_words"] = df["_text"].apply(get_significant_words)

    grouped = {i: df[df["_level"] == i].to_dict("records") for i in range(len(BLOOM_ORDER))}
    records: List[dict] = []

    # Attempt to pair up outcomes with topic overlap
    for lo in range(len(BLOOM_ORDER) - 1):
        for hi in range(lo + 1, len(BLOOM_ORDER)):
            lo_rows, hi_rows = grouped[lo], grouped[hi]
            if not lo_rows or not hi_rows:
                continue
            
            # Simple randomized search with word overlap constraint
            random.shuffle(lo_rows)
            count = 0
            for a_row in lo_rows:
                if count >= 300:  # Cap per transition to keep it balanced
                    break
                w_anc = a_row["_words"]
                if not w_anc:
                    continue
                
                # Find matching high-level rows
                for p_row in hi_rows:
                    w_pos = p_row["_words"]
                    if len(w_anc.intersection(w_pos)) >= 2:  # Shared topic signature!
                        records.append({
                            "anchor_id": make_id(a_row["_text"]), "anchor_text": a_row["_text"],
                            "positive_id": make_id(p_row["_text"]), "positive_text": p_row["_text"],
                            "source": f"bloom_{BLOOM_ORDER[lo].lower()}->{BLOOM_ORDER[hi].lower()}",
                            "difficulty_gap": float(hi - lo), "confidence": 0.85,
                        })
                        count += 1
                        break

    out = pd.DataFrame(records).drop_duplicates(subset=["anchor_id","positive_id"])
    logger.info("  Bloom pairs mined with topic matching: %d", len(out))
    if len(out) > max_pairs:
        out = out.sample(n=max_pairs, random_state=42).reset_index(drop=True)
    return out

def mine_concept_pairs(csv_path: Path = CONCEPT_PAIRS_CSV) -> pd.DataFrame:
    """
    Converts the downloaded AL-CPL / LectureBank / Khan Academy concept pairs
    into (anchor_text, positive_text) rows compatible with train_projector.py.

    Each row in the CSV is: concept, prerequisite, source, domain
    → anchor_text = concept name (the advanced concept)
    → positive_text = prerequisite concept name (what must be learned first)

    These are gold-standard curriculum pairs so confidence is set to 0.95 and
    difficulty_gap to 1.0 (one curriculum level apart by definition).
    """
    if not csv_path.exists():
        logger.warning(
            "Concept pairs CSV not found: %s -- skipping. "
            "Run: python scripts/download_prerequisite_pairs.py",
            csv_path,
        )
        return pd.DataFrame()

    df = pd.read_csv(csv_path)
    required = {"concept", "prerequisite"}
    if not required.issubset(df.columns):
        logger.warning("Concept pairs CSV missing columns %s -- skipping.", required - set(df.columns))
        return pd.DataFrame()

    df = df.dropna(subset=["concept", "prerequisite"]).copy()
    df["concept"]      = df["concept"].astype(str).str.strip()
    df["prerequisite"] = df["prerequisite"].astype(str).str.strip()

    # Drop pairs where text is too short to produce a meaningful embedding
    df = df[
        (df["concept"].str.len() >= 3) &
        (df["prerequisite"].str.len() >= 3)
    ]

    records = []
    for _, row in df.iterrows():
        records.append({
            "anchor_id":    make_id(row["concept"]),
            "anchor_text":  row["concept"],
            "positive_id":  make_id(row["prerequisite"]),
            "positive_text": row["prerequisite"],
            "source":       row.get("source", "concept_pairs"),
            "difficulty_gap": 1.0,
            "confidence":   0.95,   # gold-standard curriculum pairs
        })

    out = pd.DataFrame(records).drop_duplicates(subset=["anchor_id", "positive_id"])
    logger.info(
        "  Concept pairs loaded: %d  |  sources: %s",
        len(out),
        out["source"].value_counts().to_dict(),
    )
    return out


def print_stats(df: pd.DataFrame) -> None:
    print("\n" + "="*60)
    print("PREREQUISITE PAIRS SUMMARY")
    print("="*60)
    print(f"  Total pairs:       {len(df):,}")
    print(f"  Sources:           {df['source'].value_counts().to_dict()}")
    print(f"  Avg band gap:      {df['difficulty_gap'].mean():.4f}")
    print(f"  Avg confidence:    {df['confidence'].mean():.4f}")
    print(f"  Unique anchors:    {df['anchor_id'].nunique():,}")
    print(f"  Unique positives:  {df['positive_id'].nunique():,}")
    collisions = (df["anchor_id"] == df["positive_id"]).sum()
    print(f"  Identity collisions: {collisions} ({'OK' if collisions == 0 else 'WARNING'})")
    print("="*60 + "\n")

def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--labeled",   type=Path, default=Path("data/mapping/final_labeled_dataset.parquet"))
    p.add_argument("--bloom",     type=Path, default=Path("data/raw/pedagogical/monash_edm2022_bloom_taxonomy.csv"))
    p.add_argument("--concepts",  type=Path, default=CONCEPT_PAIRS_CSV,
                   help="AL-CPL + LectureBank + Khan Academy combined CSV")
    p.add_argument("--output",    type=Path, default=Path("data/prerequisite_pairs.parquet"))
    p.add_argument("--max-pairs", type=int,  default=25_000)
    p.add_argument("--seed",      type=int,  default=42)
    args = p.parse_args()
    random.seed(args.seed); np.random.seed(args.seed)

    if not args.labeled.exists():
        logger.error("Labeled dataset not found: %s", args.labeled); sys.exit(1)

    df = pd.read_parquet(args.labeled)
    logger.info("Loaded %d rows from %s", len(df), args.labeled)

    # Budget: 70% band pairs, 15% Bloom pairs, 15% concept pairs
    max_band    = int(args.max_pairs * 0.70)
    max_bloom   = int(args.max_pairs * 0.15)
    max_concept = int(args.max_pairs * 0.15)

    band_pairs    = mine_band_pairs(df, max_pairs=max_band)
    bloom_pairs   = mine_bloom_pairs(args.bloom, max_pairs=max_bloom)
    concept_pairs = mine_concept_pairs(args.concepts)
    if len(concept_pairs) > max_concept:
        concept_pairs = concept_pairs.sample(n=max_concept, random_state=args.seed).reset_index(drop=True)

    all_pairs = pd.concat([p for p in [band_pairs, bloom_pairs, concept_pairs] if len(p) > 0], ignore_index=True)
    all_pairs = all_pairs.drop_duplicates(subset=["anchor_id","positive_id"]).reset_index(drop=True)
    if len(all_pairs) > args.max_pairs:
        all_pairs = all_pairs.sample(n=args.max_pairs, random_state=args.seed).reset_index(drop=True)

    if len(all_pairs) == 0:
        logger.error("No pairs generated."); sys.exit(1)

    print_stats(all_pairs)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    all_pairs.to_parquet(args.output, index=False)
    logger.info("Saved %d prerequisite pairs -> %s", len(all_pairs), args.output)

if __name__ == "__main__":
    main()
