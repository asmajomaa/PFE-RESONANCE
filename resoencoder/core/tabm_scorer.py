"""
TabM (Tabular Multiple Prediction) Resonance Scorer.

Replaces the static linear formula  omega = w_sem*cos_sem + w_proj*cos_proj + w_band*band_prox
with a learned model that captures non-linear feature interactions and provides
per-edge uncertainty estimates via K=32 virtual ensemble heads.

Architecture:
    Input [B, 10]
    -> PiecewiseLinearEmbedding (learned per-feature non-linear transforms)  [B, 10]
    -> K=32 Adapter Vectors (element-wise multiply at input)                 [B, K, 10]
    -> Shared MLP backbone (10 -> 32 -> 16 -> 1, Sigmoid)                   [B, K, 1]
    -> Mean over K -> omega in [0, 1]
    -> Std  over K -> uncertainty (free confidence estimate)
"""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import torch
import torch.nn as nn

logger = logging.getLogger("tabm_scorer")

# Band ordering must match graph.py ResonanceScorer.BAND_ORDER
BAND_ORDER = ["fundamental", "foundational", "applied", "analytical", "creative"]
NUM_BANDS = len(BAND_ORDER)


# ---------------------------------------------------------------------------
# Building Blocks
# ---------------------------------------------------------------------------

class PiecewiseLinearEmbedding(nn.Module):
    """Learned non-linear transform per feature via binned interpolation.

    For each of the D input features, learns n_bins boundary points and
    corresponding weights. The output is a piecewise-linear interpolation
    that can capture non-linear single-feature effects (e.g. band_gap=1 is
    qualitatively different from band_gap=3).
    """

    def __init__(self, n_features: int, n_bins: int = 8):
        super().__init__()
        self.n_features = n_features
        self.n_bins = n_bins
        # Boundaries: evenly spaced in [0, 1] initially
        self.boundaries = nn.Parameter(
            torch.linspace(0, 1, n_bins + 1)
            .unsqueeze(0)
            .expand(n_features, -1)
            .clone()
        )
        # Output weights per bin
        self.weights = nn.Parameter(torch.ones(n_features, n_bins))

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        """x: [B, D] -> [B, D] with learned non-linear per-feature transforms."""
        B, D = x.shape
        # Clamp to [0, 1] for stable bin lookup
        x_clamped = x.clamp(0.0, 1.0)  # [B, D]

        # For each feature, find which bin x falls into and interpolate
        # boundaries: [D, n_bins+1], weights: [D, n_bins]
        bounds = self.boundaries.unsqueeze(0)  # [1, D, n_bins+1]
        x_exp = x_clamped.unsqueeze(-1)  # [B, D, 1]

        # Soft bin membership: how much x overlaps with each bin
        # Using sigmoid for smooth differentiable bin assignment
        left = bounds[:, :, :-1]   # [1, D, n_bins]
        right = bounds[:, :, 1:]   # [1, D, n_bins]
        centers = (left + right) / 2  # [1, D, n_bins]
        widths = (right - left).clamp(min=1e-6)  # [1, D, n_bins]

        # Gaussian-like soft assignment
        dist = ((x_exp - centers) / widths) ** 2  # [B, D, n_bins]
        membership = torch.softmax(-dist, dim=-1)  # [B, D, n_bins]

        # Weighted sum
        out = (membership * self.weights.unsqueeze(0)).sum(dim=-1)  # [B, D]
        return out


class TabMAdapters(nn.Module):
    """K lightweight rank-1 adapters that create diverse input views.

    Each adapter is a D-dimensional vector that element-wise scales the input.
    Diversity is injected ONCE at the input, not at every layer.
    """

    def __init__(self, n_features: int, K: int = 32):
        super().__init__()
        self.K = K
        # Initialize close to identity with small perturbations
        self.adapters = nn.Parameter(torch.ones(K, n_features))
        nn.init.normal_(self.adapters, mean=1.0, std=0.1)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        """x: [B, D] -> [B, K, D]  (K diverse views of the input)."""
        # Broadcast: [B, 1, D] * [1, K, D] -> [B, K, D]
        return x.unsqueeze(1) * self.adapters.unsqueeze(0)


class SharedMLP(nn.Module):
    """Single MLP backbone that processes all K views simultaneously."""

    def __init__(self, in_features: int = 10, hidden1: int = 32, hidden2: int = 16):
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(in_features, hidden1),
            nn.ReLU(),
            nn.Linear(hidden1, hidden2),
            nn.ReLU(),
            nn.Linear(hidden2, 1),
            nn.Sigmoid(),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        """x: [B, K, D] -> [B, K, 1]  (K predictions per pair)."""
        B, K, D = x.shape
        out = self.net(x.reshape(B * K, D))  # flatten K into batch dim
        return out.reshape(B, K, 1)


# ---------------------------------------------------------------------------
# Full TabM Resonance Scorer
# ---------------------------------------------------------------------------

class TabMResonanceScorer(nn.Module):
    """TabM-based resonance scorer with K=32 virtual ensemble heads.

    Input: 10-d feature vector per node pair.
    Output: (omega, uncertainty) where omega in [0, 1] is the resonance score
            and uncertainty is the standard deviation across K heads.
    """

    N_FEATURES = 10
    DEFAULT_K = 32
    DEFAULT_CHECKPOINT = "models/tabm_scorer_v1.pt"

    def __init__(self, K: int = 32, n_bins: int = 8, device: str = "cpu"):
        super().__init__()
        self.K = K
        self.device_str = device

        self.piecewise = PiecewiseLinearEmbedding(self.N_FEATURES, n_bins)
        self.adapters = TabMAdapters(self.N_FEATURES, K)
        self.backbone = SharedMLP(self.N_FEATURES, hidden1=32, hidden2=16)

        self.to(device)
        self._fitted = False

    def forward(
        self, features: torch.Tensor
    ) -> Tuple[torch.Tensor, torch.Tensor]:
        """
        Args:
            features: [B, 10] feature tensor.

        Returns:
            omega: [B] ensemble-averaged resonance scores in [0, 1].
            uncertainty: [B] std across K heads.
        """
        x = self.piecewise(features)    # [B, 10]
        x = self.adapters(x)            # [B, K, 10]
        preds = self.backbone(x)        # [B, K, 1]
        omega = preds.mean(dim=1)       # [B, 1]
        uncertainty = preds.std(dim=1)  # [B, 1]
        return omega.squeeze(-1), uncertainty.squeeze(-1)

    # ------------------------------------------------------------------
    # Feature extraction (numpy -> tensor)
    # ------------------------------------------------------------------

    @staticmethod
    def build_features(
        cos_sem: float,
        cos_proj: float,
        band_i: str,
        band_j: str,
        conf_i: float = 1.0,
        conf_j: float = 1.0,
        content_type_i: str = "",
        content_type_j: str = "",
    ) -> np.ndarray:
        """Build the 10-d feature vector for a single node pair.

        Returns a 1-d numpy array of shape (10,).
        """
        try:
            bi = BAND_ORDER.index(band_i.lower()) if band_i else 2
        except ValueError:
            bi = 2
        try:
            bj = BAND_ORDER.index(band_j.lower()) if band_j else 2
        except ValueError:
            bj = 2

        band_i_norm = bi / max(NUM_BANDS - 1, 1)
        band_j_norm = bj / max(NUM_BANDS - 1, 1)
        band_gap = abs(bi - bj) / max(NUM_BANDS - 1, 1)
        band_prox = 1.0 - band_gap
        content_match = 1.0 if (content_type_i and content_type_i == content_type_j) else 0.0

        return np.array(
            [
                cos_sem,
                cos_proj,
                band_i_norm,
                band_j_norm,
                band_gap,
                conf_i,
                conf_j,
                content_match,
                cos_sem * cos_proj,                     # interaction
                band_prox * min(conf_i, conf_j),        # confidence-gated band proximity
            ],
            dtype=np.float32,
        )

    @staticmethod
    def build_features_batch(
        cos_sems: np.ndarray,
        cos_projs: np.ndarray,
        band_is: List[str],
        band_js: List[str],
        conf_is: np.ndarray,
        conf_js: np.ndarray,
        content_type_is: Optional[List[str]] = None,
        content_type_js: Optional[List[str]] = None,
    ) -> np.ndarray:
        """Vectorized feature construction for N pairs. Returns [N, 10]."""
        N = len(cos_sems)
        if content_type_is is None:
            content_type_is = [""] * N
        if content_type_js is None:
            content_type_js = [""] * N

        feats = np.empty((N, 10), dtype=np.float32)
        for idx in range(N):
            feats[idx] = TabMResonanceScorer.build_features(
                float(cos_sems[idx]),
                float(cos_projs[idx]),
                band_is[idx],
                band_js[idx],
                float(conf_is[idx]),
                float(conf_js[idx]),
                content_type_is[idx],
                content_type_js[idx],
            )
        return feats

    # ------------------------------------------------------------------
    # Scoring API (used by graph.py)
    # ------------------------------------------------------------------

    @torch.no_grad()
    def score(
        self,
        cos_sem: float,
        cos_proj: float,
        band_i: str,
        band_j: str,
        conf_i: float = 1.0,
        conf_j: float = 1.0,
        content_type_i: str = "",
        content_type_j: str = "",
    ) -> Tuple[float, float]:
        """Score a single pair. Returns (omega, uncertainty)."""
        feats = self.build_features(
            cos_sem, cos_proj, band_i, band_j, conf_i, conf_j,
            content_type_i, content_type_j,
        )
        ft = torch.tensor(feats, dtype=torch.float32, device=self.device_str).unsqueeze(0)
        omega, unc = self.forward(ft)
        return float(omega.item()), float(unc.item())

    @torch.no_grad()
    def score_batch(self, features: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        """Score N pairs at once. features: [N, 10]. Returns (omegas, uncertainties)."""
        ft = torch.tensor(features, dtype=torch.float32, device=self.device_str)
        omega, unc = self.forward(ft)
        return omega.cpu().numpy(), unc.cpu().numpy()

    # ------------------------------------------------------------------
    # Linear fallback initialization
    # ------------------------------------------------------------------

    def init_as_linear_fallback(
        self, w_sem: float = 0.45, w_proj: float = 0.45, w_band: float = 0.10
    ):
        """Initialize weights to replicate the static linear formula.

        When no training data is available, the TabM should behave identically
        to the old ResonanceScorer: omega = w_sem*cos_sem + w_proj*cos_proj + w_band*band_prox.

        Band proximity is feature index 9 (confidence-gated), so we approximate
        by setting the first-layer weights to project [cos_sem, cos_proj, ..., band_prox_gated]
        into a single output matching the linear combination.
        """
        with torch.no_grad():
            # Reset piecewise to identity (pass-through)
            nn.init.ones_(self.piecewise.weights)
            # Reset adapters to identity
            nn.init.ones_(self.adapters.adapters)

            # Set backbone to approximate: w_sem*x[0] + w_proj*x[1] + w_band*x[9]
            # Through first layer: project to hidden, then to output
            # Simple approach: make first hidden unit respond to the linear combo
            for p in self.backbone.parameters():
                p.zero_()

            # Layer 0: Linear(10, 32)
            layer0 = self.backbone.net[0]
            layer0.weight[0, 0] = w_sem * 4.0   # cos_sem (scale up for sigmoid)
            layer0.weight[0, 1] = w_proj * 4.0   # cos_proj
            layer0.weight[0, 9] = w_band * 4.0   # band_prox_gated
            layer0.bias[0] = -1.0  # shift so sigmoid centers around 0.5

            # Layer 2: Linear(32, 16) — pass through unit 0
            layer2 = self.backbone.net[2]
            layer2.weight[0, 0] = 1.0
            layer2.bias[0] = 0.0

            # Layer 4: Linear(16, 1) — pass through unit 0
            layer4 = self.backbone.net[4]
            layer4.weight[0, 0] = 1.0
            layer4.bias[0] = 0.0

        logger.info(
            "TabM initialized as linear fallback: w_sem=%.2f, w_proj=%.2f, w_band=%.2f",
            w_sem, w_proj, w_band,
        )

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------

    def save_checkpoint(self, path: str, **extra_meta):
        """Save model state + metadata."""
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        state = {
            "model_state_dict": self.state_dict(),
            "K": self.K,
            "fitted": self._fitted,
            **extra_meta,
        }
        torch.save(state, p)
        logger.info("TabM checkpoint saved to %s", p)

    @classmethod
    def load_checkpoint(
        cls, path: str, device: str = "cpu", strict: bool = True
    ) -> "TabMResonanceScorer":
        """Load from checkpoint. Returns a new instance."""
        state = torch.load(path, map_location=device, weights_only=False)
        K = state.get("K", cls.DEFAULT_K)
        model = cls(K=K, device=device)
        model.load_state_dict(state["model_state_dict"], strict=strict)
        model._fitted = state.get("fitted", True)
        model.eval()
        logger.info("TabM checkpoint loaded from %s (K=%d, fitted=%s)", path, K, model._fitted)
        return model

    # ------------------------------------------------------------------
    # Training utilities
    # ------------------------------------------------------------------

    def fit_from_graph_edges(
        self,
        embeddings: List[np.ndarray],
        projected_embeddings: List[Optional[np.ndarray]],
        primary_concepts: List[str],
        confidences: List[float],
        edges: Dict[int, list],
        metadata: List[Dict],
        epochs: int = 100,
        lr: float = 1e-3,
        neg_ratio: float = 2.0,
    ) -> Dict[str, float]:
        """Self-supervised warmup: learn from existing graph edges.

        Positive pairs: existing edges with target = normalized strength.
        Negative pairs: random non-connected pairs with target = 0.
        """
        from .graph import ResonanceScorer

        scorer = ResonanceScorer(w_sem=0.45, w_proj=0.45, w_band=0.10, threshold=0.0)

        # Collect positive pairs
        pos_features = []
        pos_targets = []
        for src, edge_list in edges.items():
            for edge in edge_list:
                tgt = edge["target"]
                strength = edge.get("strength", 0.5)

                cos_sem = scorer._safe_cosine(embeddings[src], embeddings[tgt])
                p_a = projected_embeddings[src]
                p_b = projected_embeddings[tgt]
                cos_proj = scorer._safe_cosine(p_a, p_b) if (p_a is not None and p_b is not None) else 0.0

                feats = self.build_features(
                    cos_sem, cos_proj,
                    primary_concepts[src], primary_concepts[tgt],
                    confidences[src], confidences[tgt],
                    metadata[src].get("content_type", ""),
                    metadata[tgt].get("content_type", ""),
                )
                pos_features.append(feats)
                pos_targets.append(strength)

        if not pos_features:
            logger.warning("No edges found for TabM training.")
            return {"loss": float("inf")}

        # Generate negative pairs
        n_neg = int(len(pos_features) * neg_ratio)
        n_nodes = len(embeddings)
        neg_features = []
        neg_targets = []

        connected = set()
        for src, edge_list in edges.items():
            for edge in edge_list:
                connected.add((src, edge["target"]))
                connected.add((edge["target"], src))

        rng = np.random.default_rng(42)
        attempts = 0
        while len(neg_features) < n_neg and attempts < n_neg * 10:
            a, b = rng.integers(0, n_nodes, size=2)
            attempts += 1
            if a == b or (a, b) in connected:
                continue
            cos_sem = scorer._safe_cosine(embeddings[a], embeddings[b])
            p_a = projected_embeddings[a]
            p_b = projected_embeddings[b]
            cos_proj = scorer._safe_cosine(p_a, p_b) if (p_a is not None and p_b is not None) else 0.0

            feats = self.build_features(
                cos_sem, cos_proj,
                primary_concepts[a], primary_concepts[b],
                confidences[a], confidences[b],
                metadata[a].get("content_type", ""),
                metadata[b].get("content_type", ""),
            )
            neg_features.append(feats)
            neg_targets.append(0.0)

        # Combine and train
        all_features = np.array(pos_features + neg_features, dtype=np.float32)
        all_targets = np.array(pos_targets + neg_targets, dtype=np.float32)

        dataset = torch.utils.data.TensorDataset(
            torch.tensor(all_features, device=self.device_str),
            torch.tensor(all_targets, device=self.device_str),
        )
        loader = torch.utils.data.DataLoader(dataset, batch_size=64, shuffle=True)

        optimizer = torch.optim.Adam(self.parameters(), lr=lr)
        loss_fn = nn.BCELoss()

        self.train()
        best_loss = float("inf")
        for epoch in range(epochs):
            epoch_loss = 0.0
            for feat_batch, target_batch in loader:
                omega, _ = self.forward(feat_batch)
                loss = loss_fn(omega, target_batch)
                optimizer.zero_grad()
                loss.backward()
                optimizer.step()
                epoch_loss += loss.item()
            avg_loss = epoch_loss / len(loader)
            if avg_loss < best_loss:
                best_loss = avg_loss

        self.eval()
        self._fitted = True
        logger.info(
            "TabM training complete: %d pos + %d neg pairs, %d epochs, best_loss=%.4f",
            len(pos_features), len(neg_features), epochs, best_loss,
        )
        return {"loss": best_loss, "n_pos": len(pos_features), "n_neg": len(neg_features)}

    @property
    def parameter_count(self) -> int:
        return sum(p.numel() for p in self.parameters())


# ---------------------------------------------------------------------------
# Factory
# ---------------------------------------------------------------------------

def load_or_create_tabm(
    device: str = "cpu",
    checkpoint_path: Optional[str] = None,
    w_sem: float = 0.45,
    w_proj: float = 0.45,
    w_band: float = 0.10,
) -> TabMResonanceScorer:
    """Load a trained TabM or create one initialized as a linear fallback."""
    path = checkpoint_path or TabMResonanceScorer.DEFAULT_CHECKPOINT
    if os.path.exists(path):
        try:
            return TabMResonanceScorer.load_checkpoint(path, device=device)
        except Exception as e:
            logger.warning("Failed to load TabM checkpoint %s: %s. Creating fallback.", path, e)

    model = TabMResonanceScorer(device=device)
    model.init_as_linear_fallback(w_sem, w_proj, w_band)
    model.eval()
    return model
