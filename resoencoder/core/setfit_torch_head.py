"""
resoencoder/core/setfit_torch_head.py
=====================================
A portable, version-independent replacement for the SetFit Tier-1 classifier head.

The head was a sklearn MLPClassifier pickle (384 -> 256 -> 128 -> 5), which is
locked to the exact sklearn version it was trained on — a routine dependency bump
(sklearn 1.7.2 -> 1.8.0) silently corrupted it to ~3.6% accuracy with no error.

This module rebuilds the *same* weights as a plain torch nn.Sequential
(Linear + ReLU), so predictions are identical but the head is now a portable
state_dict: GPU-capable, version-independent, no sklearn at inference.
"""

from __future__ import annotations

from pathlib import Path
from typing import List, Optional, Union

import numpy as np
import torch
import torch.nn as nn


class TorchMLPHead(nn.Module):
    """ReLU MLP classifier head. forward() returns logits; predict_proba softmaxes."""

    def __init__(self, dims: List[int], classes: Optional[List[str]] = None):
        super().__init__()
        self.dims = list(dims)
        # Column->label order of the output layer. Critical: sklearn MLPClassifier
        # sorts string labels ALPHABETICALLY in classes_, so this is NOT the
        # taxonomy order. Always map probability columns through this list.
        self.classes: List[str] = list(classes) if classes else []
        layers: List[nn.Module] = []
        for i in range(len(dims) - 2):
            layers += [nn.Linear(dims[i], dims[i + 1]), nn.ReLU()]
        layers += [nn.Linear(dims[-2], dims[-1])]
        self.net = nn.Sequential(*layers)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.net(x)

    def _device(self) -> torch.device:
        return next(self.parameters()).device

    @torch.no_grad()
    def predict_proba(self, embeddings: np.ndarray) -> np.ndarray:
        """embeddings: [N, in_dim] numpy -> [N, C] softmax probabilities (numpy)."""
        x = torch.as_tensor(np.asarray(embeddings, dtype=np.float32), device=self._device())
        if x.ndim == 1:
            x = x.unsqueeze(0)
        return torch.softmax(self.forward(x), dim=1).cpu().numpy()

    @torch.no_grad()
    def predict(self, embeddings: np.ndarray) -> np.ndarray:
        return np.argmax(self.predict_proba(embeddings), axis=1)

    # ── Persistence ──────────────────────────────────────────────────────────
    def save(self, path: Union[str, Path]) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        torch.save({"state_dict": self.state_dict(), "dims": self.dims,
                    "classes": self.classes}, path)

    @classmethod
    def load(cls, path: Union[str, Path], device: str = "cpu") -> "TorchMLPHead":
        ckpt = torch.load(path, map_location=device)
        m = cls(ckpt["dims"], classes=ckpt.get("classes"))
        m.load_state_dict(ckpt["state_dict"])
        m.to(device)
        m.eval()
        return m

    # ── Conversion from sklearn MLPClassifier ────────────────────────────────
    @classmethod
    def from_sklearn(cls, mlp) -> "TorchMLPHead":
        """Copy a fitted sklearn MLPClassifier's weights into this torch module.

        sklearn coefs_[i] has shape [in, out]; torch Linear.weight is [out, in].
        classes_ is captured (alphabetical order) so probability columns can be
        mapped back to the correct band labels.
        """
        dims = [mlp.coefs_[0].shape[0]] + [c.shape[1] for c in mlp.coefs_]
        classes = [str(c) for c in getattr(mlp, "classes_", [])]
        model = cls(dims, classes=classes)
        linears = [layer for layer in model.net if isinstance(layer, nn.Linear)]
        assert len(linears) == len(mlp.coefs_), "layer count mismatch"
        with torch.no_grad():
            for lin, W, b in zip(linears, mlp.coefs_, mlp.intercepts_):
                lin.weight.copy_(torch.tensor(np.asarray(W).T, dtype=torch.float32))
                lin.bias.copy_(torch.tensor(np.asarray(b), dtype=torch.float32))
        model.eval()
        return model
