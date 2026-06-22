"""
Build & validate canonical-taxonomy band anchors (Level-3 dynamic mapping).

The legacy anchors in `.encoder_cache/band_anchors.pkl` use a Bloom-ish label set
(Fundamental/Procedural/Analytical/Evaluative/Creative) that does NOT match the
canonical bands used by the cascade/gate/graph
(fundamental/foundational/applied/analytical/creative). Rather than hand-map the
labels (lossy, arbitrary), we rebuild the anchors *natively* in the canonical
taxonomy by embedding short band descriptions + exemplar phrases with the SAME
Nomic text encoder the classifier uses.

This script is SAFE: it only writes a CANDIDATE file
(`.encoder_cache/band_anchors_canonical.pkl`) and prints a validation report. It
does NOT touch the live `band_anchors.pkl`. Swap is a separate, manual, reversible step.

Validation: SetFit (Tier-1, trained on the canonical taxonomy) is the reference.
We measure how often each anchor set agrees with SetFit's top band on sample
texts. Adopt the new anchors only if they agree at least as often as the
legacy anchors (after the static label-map).
"""
from __future__ import annotations

import json
import os
import pickle
from pathlib import Path

import numpy as np

CANON_DESCRIPTIONS = {
    "fundamental": [
        "Basic definitions and core facts to remember.",
        "What a concept is and why it matters, explained for a beginner.",
        "Recalling terminology and foundational knowledge.",
    ],
    "foundational": [
        "Core building-block skills that support later, harder topics.",
        "Essential prerequisite concepts learned early in a subject.",
        "Understanding the basic mechanism before applying it.",
    ],
    "applied": [
        "Applying a procedure or method to solve a concrete problem.",
        "Step-by-step how-to execution with worked examples.",
        "Using techniques and tools on real, practical tasks.",
    ],
    "analytical": [
        "Comparing ideas and reasoning about why something works.",
        "Critical evaluation, assumptions, trade-offs, and limitations.",
        "Logical deconstruction and analysis of evidence.",
    ],
    "creative": [
        "Designing novel solutions and synthesizing ideas in new ways.",
        "Open-ended creation combining concepts originally.",
        "Generating original work and justifying design choices.",
    ],
}

# Static label-map for the LEGACY anchors (the Level-1 baseline we're testing against).
LEGACY_TO_CANON = {
    "fundamental": "fundamental", "foundational": "foundational",
    "procedural": "applied", "applicative": "applied", "applied": "applied",
    "analytical": "analytical", "evaluative": "analytical", "creative": "creative",
}

CACHE = Path(".encoder_cache")
LEGACY_PKL = CACHE / "band_anchors.pkl"
CANDIDATE_PKL = CACHE / "band_anchors_canonical.pkl"


def _norm(v):
    v = np.asarray(v, dtype=np.float32).flatten()
    n = np.linalg.norm(v)
    return v / n if n > 1e-9 else v


def _classify(anchors, emb):
    """Nearest-anchor band for an already-Nomic-embedded, normalized vector."""
    best, best_s = None, -9.0
    for band, a in anchors.items():
        a = np.asarray(a, dtype=np.float32).flatten()
        m = min(len(emb), len(a))
        s = float(np.dot(emb[:m], a[:m]))
        if s > best_s:
            best_s, best = s, band
    return best


def main() -> int:
    print("Loading engine (encoder: Nomic + SetFit)...")
    from resoencoder.core.engine import create_resonance_engine
    engine = create_resonance_engine()
    enc = engine.encoder

    # 1. Build canonical prototype anchors (Nomic space, same as classify_band).
    new_anchors = {}
    for band, exemplars in CANON_DESCRIPTIONS.items():
        vecs = [_norm(enc.text_model.encode(t)) for t in exemplars]
        new_anchors[band] = _norm(np.mean(np.vstack(vecs), axis=0))
    print("Built canonical anchors:", list(new_anchors.keys()))

    # 2. Load legacy anchors.
    legacy = pickle.load(open(LEGACY_PKL, "rb")) if LEGACY_PKL.exists() else {}
    print("Legacy anchors:", list(legacy.keys()))

    # 3. Sample texts (reuse the real probe set if present, else a small fallback).
    texts = []
    if Path(".probe_texts.json").exists():
        try:
            data = json.load(open(".probe_texts.json", encoding="utf-8"))
            texts = data if isinstance(data, list) else list(data.values())
            texts = [t for t in texts if isinstance(t, str) and len(t) > 20][:60]
        except Exception:
            texts = []
    if not texts:
        texts = [
            "Photosynthesis is the process by which plants convert light into glucose.",
            "To solve a quadratic equation, apply the quadratic formula step by step.",
            "Compare supervised and unsupervised learning and discuss their trade-offs.",
            "Design a novel neural architecture and justify each design choice.",
            "A vector is an ordered list of numbers; this is a basic definition.",
        ]
    print(f"Validation on {len(texts)} sample texts.\n")

    # 4. SetFit reference band (canonical) per text.
    def setfit_band(text):
        emb = enc._setfit_model.model_body.encode([text], convert_to_numpy=True, show_progress_bar=False)
        probs = enc._setfit_head_torch.predict_proba(emb)[0]
        classes = getattr(enc._setfit_head_torch, "classes", None) or sorted(
            ["fundamental", "foundational", "applied", "analytical", "creative"]
        )
        return str(classes[int(np.argmax(probs))]).lower()

    agree_legacy = agree_new = total = 0
    for t in texts:
        e = _norm(enc.text_model.encode(t))
        ref = setfit_band(t)
        legacy_band = LEGACY_TO_CANON.get(_classify(legacy, e).lower(), "?") if legacy else "?"
        new_band = _classify(new_anchors, e)
        total += 1
        agree_legacy += int(legacy_band == ref)
        agree_new += int(new_band == ref)

    print(f"Agreement with SetFit (reference):")
    print(f"  legacy anchors + static map : {agree_legacy}/{total} = {agree_legacy/total:.1%}")
    print(f"  NEW canonical anchors       : {agree_new}/{total} = {agree_new/total:.1%}")

    # 5. Save candidate (never overwrite live anchors here).
    CACHE.mkdir(exist_ok=True)
    pickle.dump({k: v.tolist() for k, v in new_anchors.items()}, open(CANDIDATE_PKL, "wb"))
    verdict = "ADOPT (>= legacy)" if agree_new >= agree_legacy else "KEEP LEGACY (new is worse)"
    print(f"\nCandidate saved -> {CANDIDATE_PKL}")
    print(f"VERDICT: {verdict}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
