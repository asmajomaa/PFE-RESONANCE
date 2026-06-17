"""
resoencoder/core/conformal.py
=============================
Mondrian (class-conditional) split-conformal prediction for the SetFit Tier-1
classifier.

Why conformal (vs temperature/isotonic scaling):
  The SetFit head is badly miscalibrated (ECE ~0.37) and a single global
  temperature saturated (T=5.0). Conformal prediction is distribution-free: it
  gives a *prediction set* with a guaranteed coverage probability, without
  assuming the model's probabilities are trustworthy. For a guarded cascade this
  is exactly what we want:

      |set| == 1  → the model is unambiguous  → ACCEPT Tier 1
      |set| != 1  → ambiguous / abstain       → ESCALATE to Tier 2

Mondrian = a separate non-conformity threshold per true class, so the coverage
guarantee holds *per band* despite the heavy class imbalance (fundamental 119 vs
applied 580).

Score (LAC / "least ambiguous"): s_i = 1 - p_i[y_i] (one minus the softmax prob
of the true class). Per-class threshold q_c is the
ceil((n_c + 1)(1 - alpha)) / n_c empirical quantile of the class-c scores.
Prediction set for a new p: { c : 1 - p[c] <= q_c }  ==  { c : p[c] >= 1 - q_c }.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import List, Optional, Tuple, Union

import numpy as np


class ConformalGate:
    """Class-conditional split-conformal gate for cascade routing."""

    def __init__(self, labels: Optional[List[str]] = None, alpha: float = 0.10):
        self.labels = labels or []
        self.alpha = float(alpha)
        self.thresholds: Optional[np.ndarray] = None  # per-class q_c
        self.fitted = False
        # Inference-time widening knob. Multiplies the per-class thresholds so the
        # prediction set { c : 1 - p[c] <= q_c * scale } shrinks (scale < 1) toward
        # singletons → more Tier-1 acceptances, fewer escalations to the LLM.
        # NOTE: scale != 1.0 deliberately trades away the formal coverage guarantee
        # for cascade throughput; default 1.0 keeps the calibrated behaviour intact.
        self.threshold_scale = 1.0

    # ── Fit ────────────────────────────────────────────────────────────────
    def fit(self, probs: np.ndarray, y: np.ndarray) -> "ConformalGate":
        """probs: [N, C] softmax probabilities; y: [N] integer labels."""
        probs = np.asarray(probs, dtype=np.float64)
        y = np.asarray(y, dtype=np.int64)
        C = probs.shape[1]
        q = np.ones(C, dtype=np.float64)
        for c in range(C):
            mask = y == c
            n_c = int(mask.sum())
            if n_c == 0:
                q[c] = 1.0  # no data → always include (conservative)
                continue
            scores = 1.0 - probs[mask, c]                       # non-conformity of true class
            level = min(np.ceil((n_c + 1) * (1 - self.alpha)) / n_c, 1.0)
            q[c] = float(np.quantile(scores, level, method="higher"))
        self.thresholds = q
        self.fitted = True
        return self

    # ── Inference ──────────────────────────────────────────────────────────
    def prediction_set(self, p: np.ndarray) -> List[int]:
        if not self.fitted or self.thresholds is None:
            return [int(np.argmax(p))]
        p = np.asarray(p, dtype=np.float64)
        q = self.thresholds * self.threshold_scale
        S = [c for c in range(len(p)) if (1.0 - p[c]) <= q[c]]
        # A scaled-down threshold can empty the set; fall back to argmax so the
        # gate still yields a usable singleton instead of forcing an escalation.
        return S if S else [int(np.argmax(p))]

    def decide(self, p: np.ndarray) -> Tuple[bool, int, int]:
        """Return (accept_tier1, predicted_idx, set_size).

        accept_tier1 is True only when the conformal set is a singleton.
        predicted_idx is the set's element when singleton, else argmax(p) (for a
        graceful fallback band if downstream tiers are unavailable).
        """
        S = self.prediction_set(p)
        if len(S) == 1:
            return True, int(S[0]), 1
        return False, int(np.argmax(p)), len(S)

    # ── Persistence ──────────────────────────────────────────────────────────
    def save(self, path: Union[str, Path]) -> None:
        if not self.fitted or self.thresholds is None:
            raise RuntimeError("Cannot save an unfitted ConformalGate")
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({
            "labels": self.labels,
            "alpha": self.alpha,
            "thresholds": self.thresholds.tolist(),
            "fitted": True,
        }, indent=2), encoding="utf-8")

    @classmethod
    def load(cls, path: Union[str, Path]) -> "ConformalGate":
        state = json.loads(Path(path).read_text(encoding="utf-8"))
        g = cls(labels=state.get("labels", []), alpha=state.get("alpha", 0.10))
        g.thresholds = np.asarray(state["thresholds"], dtype=np.float64)
        g.fitted = bool(state.get("fitted", True))
        # Optional inference-time widening via env (default 1.0 = no change).
        try:
            g.threshold_scale = float(os.getenv("CONFORMAL_THRESHOLD_SCALE", "1.0"))
        except ValueError:
            g.threshold_scale = 1.0
        return g


# ── Evaluation helpers (used by the calibration script) ──────────────────────
def evaluate(gate: ConformalGate, probs: np.ndarray, y: np.ndarray) -> dict:
    """Empirical coverage, mean set size, singleton rate, and accuracy-when-singleton."""
    probs = np.asarray(probs); y = np.asarray(y)
    covered = sing = sing_correct = 0
    set_sizes = []
    for i in range(len(y)):
        S = gate.prediction_set(probs[i])
        set_sizes.append(len(S))
        if y[i] in S:
            covered += 1
        if len(S) == 1:
            sing += 1
            if S[0] == y[i]:
                sing_correct += 1
    n = len(y)
    return {
        "alpha": gate.alpha,
        "coverage": covered / n,
        "mean_set_size": float(np.mean(set_sizes)),
        "singleton_rate": sing / n,
        "singleton_accuracy": (sing_correct / sing) if sing else 0.0,
    }
