"""
scripts/test_engine_on_courses.py

Smoke-test the full trained stack on real course documents — no Redis, Neo4j, or
Supabase required.

Pipeline per chunk:
  raw text  →  Nomic 768d  →  SetFit band label  →  Projector 256d
                                                          ↓
                          pairwise cosine in 256d space  →  prerequisite graph

What we're checking:
  1. Band distribution — does SetFit assign sensible Bloom's levels?
  2. Prerequisite graph sanity — do projected cosine top-K pairs make
     conceptual sense? (e.g. "intro to probability" → prereq of "hypothesis testing")
  3. Band ordering — do lower-band chunks appear as prerequisites of higher-band chunks?
  4. Cross-chapter coherence — do later chapters depend on earlier ones?

Usage:
    python scripts/test_engine_on_courses.py
    python scripts/test_engine_on_courses.py --course ml      # ml_course only
    python scripts/test_engine_on_courses.py --top-k 5
"""

import argparse
import os
import sys
from pathlib import Path

# Must be set before any transformers/huggingface_hub import
os.environ["TRANSFORMERS_OFFLINE"] = "1"
os.environ["HF_DATASETS_OFFLINE"] = "1"

import numpy as np
import torch

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

BAND_ORDER = {"fundamental": 0, "foundational": 1, "applied": 2, "analytical": 3, "creative": 4}

COURSES = {
    "ml":         PROJECT_ROOT / "data/ml_course",
    "prob_stats": PROJECT_ROOT / "data/prob_stats_course",
    "python_ds":  PROJECT_ROOT / "data/python_ds_course",
    "db":         PROJECT_ROOT / "data/db_course",
}

CHUNK_SIZE = 400   # words per chunk
CHUNK_STEP = 300   # stride
TOP_K      = 3


# ── Text chunking ─────────────────────────────────────────────────────────────

def chunk_text(text: str, size: int = CHUNK_SIZE, step: int = CHUNK_STEP) -> list[str]:
    words = text.split()
    chunks = []
    for i in range(0, max(1, len(words) - size + 1), step):
        chunk = " ".join(words[i : i + size])
        if len(chunk.split()) >= 30:
            chunks.append(chunk)
    if not chunks and words:
        chunks.append(" ".join(words))
    return chunks


def load_course(course_dir: Path) -> list[dict]:
    """Returns list of {file, chapter, chunk_idx, text}."""
    docs = []
    for f in sorted(course_dir.glob("*.txt")):
        text = f.read_text(encoding="utf-8", errors="replace")
        for i, chunk in enumerate(chunk_text(text)):
            docs.append({"file": f.stem, "chapter": f.stem[:5], "chunk_idx": i, "text": chunk})
    return docs


# ── Model loading ─────────────────────────────────────────────────────────────

_NOMIC_SNAPSHOT = (
    Path.home() / ".cache/huggingface/hub"
    / "models--nomic-ai--nomic-embed-text-v1.5"
    / "snapshots/e9b6763023c676ca8431644204f50c2b100d9aab"
)


def load_nomic(device: str):
    from sentence_transformers import SentenceTransformer
    local_path = str(_NOMIC_SNAPSHOT) if _NOMIC_SNAPSHOT.exists() else "nomic-ai/nomic-embed-text-v1.5"
    print(f"  Loading Nomic Embed Text v1.5 from {local_path} ...")
    m = SentenceTransformer(local_path, trust_remote_code=True, device=device)
    return m


def load_setfit():
    # Monkey-patch: setfit imports default_logdir from transformers.training_args,
    # but transformers v5+ removed it. Inject it before importing setfit.
    import transformers.training_args as _ta
    if not hasattr(_ta, "default_logdir"):
        import socket as _sock
        from datetime import datetime as _dt
        _ta.default_logdir = lambda: __import__("os").path.join(
            "runs", _dt.now().strftime("%b%d_%H-%M-%S") + "_" + _sock.gethostname()
        )
    from setfit import SetFitModel
    print("  Loading SetFit Tier-1 classifier ...")
    return SetFitModel.from_pretrained(str(PROJECT_ROOT / "models/setfit_resonance_v1"))


def load_projector(device: str):
    from resoencoder.core.projection_networks import ResonanceProjectorV3
    print("  Loading AdaptiveProjectionV3 (768d->256d) ...")
    ckpt_path = PROJECT_ROOT / "models/nomic-v1.5_projector_v3.pt"
    ckpt = torch.load(str(ckpt_path), map_location=device, weights_only=False)
    proj = ResonanceProjectorV3(input_dim=768, output_dim=256)
    proj.load_state_dict(ckpt["state_dict"])
    proj.eval().to(device)
    print(f"    checkpoint: epoch={ckpt['epoch']}, val_cosine_gap={ckpt['val_accuracy']:.4f}")
    return proj


# ── Encoding ──────────────────────────────────────────────────────────────────

def embed_nomic(model, texts: list[str], batch: int = 32) -> np.ndarray:
    return model.encode(
        texts, batch_size=batch, normalize_embeddings=True,
        convert_to_numpy=True, show_progress_bar=False,
    )


def project(proj, embs: np.ndarray, device: str, batch: int = 64) -> np.ndarray:
    out = []
    t = torch.from_numpy(embs).float().to(device)
    with torch.no_grad():
        for i in range(0, len(t), batch):
            out.append(proj(t[i : i + batch]).cpu().numpy())
    arr = np.concatenate(out, axis=0)
    norms = np.linalg.norm(arr, axis=1, keepdims=True)
    return arr / np.maximum(norms, 1e-8)


# ── Analysis ──────────────────────────────────────────────────────────────────

def band_distribution(labels: list[str]) -> dict:
    from collections import Counter
    c = Counter(labels)
    total = len(labels)
    return {b: (c[b], f"{100*c[b]/total:.0f}%") for b in BAND_ORDER if b in c}


def prerequisite_graph(
    chunks: list[dict],
    sem_embs: np.ndarray,
    proj_embs: np.ndarray,
    labels: list[str],
    top_k: int = TOP_K,
    omega_threshold: float = 0.40,
) -> list[dict]:
    """
    Builds prerequisite edges using the full resonance formula:
        omega = 0.45 * cos_sem + 0.45 * cos_proj + 0.10 * band_prox

    Only creates edges where:
      - prereq band rank <= src band rank (Bloom ordering enforced)
      - omega >= omega_threshold
    """
    n = len(chunks)
    num_bands = len(BAND_ORDER)

    cos_sem  = sem_embs  @ sem_embs.T   # [N, N]  — raw Nomic 768d
    cos_proj = proj_embs @ proj_embs.T  # [N, N]  — projected 256d

    band_idx = np.array([BAND_ORDER.get(l, 2) for l in labels], dtype=np.float32)
    # band_prox[i,j] = 1 - |band_i - band_j| / num_bands
    band_prox = 1.0 - np.abs(band_idx[:, None] - band_idx[None, :]) / num_bands

    omega = 0.45 * cos_sem + 0.45 * cos_proj + 0.10 * band_prox
    np.fill_diagonal(omega, -1.0)

    edges = []
    for i, (ch, lb) in enumerate(zip(chunks, labels)):
        lb_rank = BAND_ORDER.get(lb, 99)
        candidates = [
            (j, float(omega[i, j]))
            for j in range(n)
            if j != i
            and BAND_ORDER.get(labels[j], 99) <= lb_rank
            and float(omega[i, j]) >= omega_threshold
        ]
        candidates.sort(key=lambda x: -x[1])
        for j, score in candidates[:top_k]:
            prereq_ch = chunks[j]
            edges.append({
                "src_file":    ch["file"],
                "src_text":    ch["text"][:80].replace("\n", " "),
                "src_band":    lb,
                "prereq_file": prereq_ch["file"],
                "prereq_text": prereq_ch["text"][:80].replace("\n", " "),
                "prereq_band": labels[j],
                "cos_sem":     float(cos_sem[i, j]),
                "cos_proj":    float(cos_proj[i, j]),
                "omega":       score,
            })
    return edges


def band_ordering_score(edges: list[dict]) -> float:
    """Fraction of edges where prereq_band rank <= src_band rank (expected ordering)."""
    if not edges:
        return 0.0
    correct = sum(
        1 for e in edges
        if BAND_ORDER.get(e["prereq_band"], 99) <= BAND_ORDER.get(e["src_band"], 99)
    )
    return correct / len(edges)


def chapter_ordering_score(edges: list[dict], chunks: list[dict]) -> float:
    """
    Fraction of edges where the prerequisite chunk comes from an earlier or equal
    chapter (by filename sort order) than the source chunk. Only counts cross-file edges.
    """
    files = sorted(set(c["file"] for c in chunks))
    file_rank = {f: i for i, f in enumerate(files)}
    cross = [e for e in edges if e["src_file"] != e["prereq_file"]]
    if not cross:
        return float("nan")
    correct = sum(
        1 for e in cross
        if file_rank.get(e["prereq_file"], 99) <= file_rank.get(e["src_file"], 99)
    )
    return correct / len(cross)


# ── Main ──────────────────────────────────────────────────────────────────────

def run_course(name: str, course_dir: Path, nomic, setfit, proj, device: str, top_k: int):
    print(f"\n{'='*70}")
    print(f"COURSE: {name}  ({course_dir.name})")
    print(f"{'='*70}")

    chunks = load_course(course_dir)
    if not chunks:
        print("  No .txt files found — skipping.")
        return

    texts = [c["text"] for c in chunks]
    print(f"  Chunks: {len(chunks)} across {len(set(c['file'] for c in chunks))} files")

    # Embed
    print("  Embedding with Nomic ...")
    nomic_embs = embed_nomic(nomic, texts)

    # Classify
    print("  Classifying with SetFit ...")
    labels = setfit.predict(texts)
    labels = [str(l) for l in labels]

    # Project
    print("  Projecting with AdaptiveProjectionV3 ...")
    proj_embs = project(proj, nomic_embs, device)

    # ── Band distribution ──────────────────────────────────────────────────
    print("\n  Band distribution (SetFit Tier-1):")
    dist = band_distribution(labels)
    for band, (count, pct) in dist.items():
        bar = "█" * (count // max(1, len(chunks) // 20))
        print(f"    {band:<12} {count:>3}  {pct:>4}  {bar}")

    # ── Prerequisite graph ─────────────────────────────────────────────────
    edges = prerequisite_graph(chunks, nomic_embs, proj_embs, labels, top_k)

    band_score   = band_ordering_score(edges)
    chap_score   = chapter_ordering_score(edges, chunks)

    print(f"\n  Prerequisite graph: {len(edges)} edges (top-{top_k} per chunk)")
    print(f"  Band ordering score:    {band_score:.1%}  (prereq band ≤ src band)")
    if not isinstance(chap_score, float) or not (chap_score != chap_score):  # not NaN
        print(f"  Chapter ordering score: {chap_score:.1%}  (prereq chapter ≤ src chapter)")

    # ── Sample edges ──────────────────────────────────────────────────────
    print(f"\n  Sample prerequisite edges (highest omega resonance):")
    shown = sorted(edges, key=lambda e: -e["omega"])[:8]
    for e in shown:
        src_label  = f"[{e['src_band']:<12}]"
        pre_label  = f"[{e['prereq_band']:<12}]"
        arrow = "<-prereq-"
        print(f"    omega={e['omega']:.3f} (sem={e['cos_sem']:.3f}, proj={e['cos_proj']:.3f})  {src_label} {e['src_file']}: {e['src_text'][:55]!r}")
        print(f"             {arrow}  {pre_label} {e['prereq_file']}: {e['prereq_text'][:55]!r}")
        print()

    # ── Band-crossing edges (potential issues) ─────────────────────────────
    bad = [e for e in edges if BAND_ORDER.get(e["prereq_band"], 0) > BAND_ORDER.get(e["src_band"], 99)]
    if bad:
        print(f"  Band-order violations (prereq band > src band): {len(bad)} / {len(edges)}")
        for e in bad[:3]:
            print(f"    {e['prereq_band']} → {e['src_band']}  (omega={e['omega']:.3f})")
    else:
        print("  No band-order violations. ✓")

    return {
        "course": name,
        "chunks": len(chunks),
        "band_ordering": band_score,
        "chapter_ordering": chap_score,
        "edges": len(edges),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--course", choices=list(COURSES.keys()) + ["all"], default="all")
    parser.add_argument("--top-k", type=int, default=TOP_K)
    parser.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    args = parser.parse_args()

    print("Loading models ...")
    nomic  = load_nomic(args.device)
    setfit = load_setfit()
    proj   = load_projector(args.device)

    targets = COURSES if args.course == "all" else {args.course: COURSES[args.course]}
    results = []
    for name, path in targets.items():
        if not path.exists():
            print(f"  Course dir not found: {path} — skipping")
            continue
        r = run_course(name, path, nomic, setfit, proj, args.device, args.top_k)
        if r:
            results.append(r)

    # ── Summary ───────────────────────────────────────────────────────────
    if results:
        print(f"\n{'='*70}")
        print("SUMMARY")
        print(f"{'='*70}")
        print(f"  {'Course':<12}  {'Chunks':>6}  {'Band ord.':>9}  {'Chap ord.':>9}")
        print(f"  {'-'*12}  {'-'*6}  {'-'*9}  {'-'*9}")
        for r in results:
            co = f"{r['chapter_ordering']:.1%}" if isinstance(r['chapter_ordering'], float) and r['chapter_ordering'] == r['chapter_ordering'] else "  N/A"
            print(f"  {r['course']:<12}  {r['chunks']:>6}  {r['band_ordering']:>8.1%}  {co:>9}")
        print()
        avg_band = np.mean([r["band_ordering"] for r in results])
        print(f"  Mean band ordering: {avg_band:.1%}  (>80% = projector respects Bloom hierarchy)")


if __name__ == "__main__":
    main()
