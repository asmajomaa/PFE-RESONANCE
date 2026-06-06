"""
scripts/download_dbe_kt22.py

Downloads DBE-KT22 from GitHub:
  https://github.com/ai-for-edu/Evaluating-Large-Language-Models-with-Educational-Knowledge-Graphs-on-Prerequisite-Relationships

Fetches data/DBE-KT22/DBE-KT22.graphml, parses the directed prerequisite edges
with networkx, and saves a normalised CSV.

Output:  data/raw/evaluation/dbe_kt22.csv
Columns: concept, prerequisite

NOTE: DBE-KT22 is evaluation-only — NEVER pass this to train_projector.py.

Usage:
    python scripts/download_dbe_kt22.py
"""

import argparse
import logging
import sys
import urllib.request
from pathlib import Path

import pandas as pd

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
logger = logging.getLogger("download_dbe_kt22")

GRAPHML_URL = (
    "https://raw.githubusercontent.com/ai-for-edu/"
    "Evaluating-Large-Language-Models-with-Educational-Knowledge-Graphs-on-Prerequisite-Relationships"
    "/main/data/DBE-KT22/DBE-KT22.graphml"
)
DEFAULT_OUT   = Path("data/raw/evaluation/dbe_kt22.csv")
DEFAULT_CACHE = Path("data/raw/evaluation/dbe_kt22.graphml")


def download_graphml(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    logger.info("Downloading DBE-KT22 from GitHub ...")
    try:
        urllib.request.urlretrieve(url, dest)
        logger.info("Saved GraphML to %s", dest)
    except Exception as e:
        logger.error("Download failed: %s", e)
        sys.exit(1)


def parse_graphml(graphml_path: Path, out_path: Path) -> pd.DataFrame:
    try:
        import networkx as nx
    except ImportError:
        logger.error("networkx not installed. Run: pip install networkx")
        sys.exit(1)

    logger.info("Parsing GraphML: %s", graphml_path)
    G = nx.read_graphml(str(graphml_path))
    logger.info("Graph: %d nodes, %d edges", G.number_of_nodes(), G.number_of_edges())

    if not G.is_directed():
        logger.warning("Graph is undirected — treating all edges as prerequisite → concept")

    def node_text(n):
        """Concept name; the GraphML stores human-readable names under 'name'."""
        attrs = G.nodes[n]
        return attrs.get("name") or attrs.get("label") or n

    def node_desc(n):
        return G.nodes[n].get("description", "")

    rows = []
    for src, dst in G.edges():
        # Edge direction: src → dst means src is prerequisite of dst
        rows.append({
            "concept":              node_text(dst),
            "prerequisite":         node_text(src),
            "concept_desc":         node_desc(dst),
            "prerequisite_desc":    node_desc(src),
        })

    df = pd.DataFrame(rows).dropna(subset=["concept", "prerequisite"]).drop_duplicates(
        subset=["concept", "prerequisite"]
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out_path, index=False)
    logger.info("Saved %d prerequisite pairs to %s", len(df), out_path)

    if len(df) < 20:
        logger.warning("Only %d pairs found — check edge direction in the GraphML.", len(df))
    else:
        logger.info("Validation passed: %d pairs (>= 20).", len(df))

    logger.info("Unique concepts: %d", df["concept"].nunique())
    logger.info("Unique prerequisites: %d", df["prerequisite"].nunique())
    return df


def main(out_path: Path = DEFAULT_OUT, cache_path: Path = DEFAULT_CACHE) -> None:
    if out_path.exists():
        df = pd.read_csv(out_path)
        logger.info("DBE-KT22 already present at %s (%d pairs). Nothing to do.", out_path, len(df))
        return

    if not cache_path.exists():
        download_graphml(GRAPHML_URL, cache_path)

    parse_graphml(cache_path, out_path)
    logger.info("Done. Run: python scripts/evaluate_projector.py")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Download and parse DBE-KT22 prerequisite graph")
    p.add_argument("--out",   type=Path, default=DEFAULT_OUT,   help="Output CSV path")
    p.add_argument("--cache", type=Path, default=DEFAULT_CACHE, help="Local GraphML cache path")
    args = p.parse_args()
    main(args.out, args.cache)
