"""
core/projections.py - Production Edition
=========================================

Enterprise-ready projection & fusion modules for the Resonance Engine:
- Fully vectorized content-aware routing (zero Python loops)
- Masked cross-modal attention with graceful missing-modality handling
- Gradient-stable complexity gating with normalization
- Config-driven architecture, proper weight init, device/dtype safety
- Structured logging, shape validation, and AMP/DDP compatibility
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from typing import List, Optional, Tuple, Dict, Any

import torch
import torch.nn as nn
import torch.nn.functional as F
from pydantic import BaseModel, Field, ConfigDict

# Configure structured logging
logging.basicConfig(
    level=logging.INFO,
    format='{"timestamp":"%(asctime)s","level":"%(levelname)s","logger":"%(name)s","message":"%(message)s"}',
    force=True
)
logger = logging.getLogger("resonance_projections")

# ------------------------------------------------------------------
# Configuration Schemas
# ------------------------------------------------------------------

class ProjectionConfig(BaseModel):
    """Centralized configuration for all projection modules."""
    model_config = ConfigDict(extra="ignore", frozen=True)
    
    # Shared
    hidden_dim: int = Field(default=512, ge=64, le=2048)
    dropout: float = Field(default=0.1, ge=0.0, le=0.5)
    activation: str = Field(default="gelu", pattern="^(gelu|relu|silu)$")
    
    # Content-Aware
    num_content_types: int = Field(default=5, ge=2, le=20)
    content_embed_dim: int = Field(default=64, ge=16, le=256)
    use_content_classifier: bool = True
    
    # Modality Fusion
    num_heads: int = Field(default=8, ge=1, le=16)
    attention_dropout: float = Field(default=0.1, ge=0.0, le=0.5)
    
    # Adaptive
    complexity_gate_dim: int = Field(default=128, ge=32, le=512)
    complexity_scale: float = Field(default=0.5, ge=0.0, le=2.0)
    
    def get_activation(self) -> nn.Module:
        return {"gelu": nn.GELU(), "relu": nn.ReLU(), "silu": nn.SiLU()}[self.activation]

# ------------------------------------------------------------------
# Content-Aware Projection V2 (Vectorized & Stable)
# ------------------------------------------------------------------

class ContentAwareProjectionV2(nn.Module):
    """
    Fully vectorized content-conditioned projection.
    Replaces Python-loop routing with FiLM-style modulation for GPU efficiency.
    """
    
    def __init__(self, input_dim: int, output_dim: int, config: Optional[ProjectionConfig] = None):
        super().__init__()
        self.cfg = config or ProjectionConfig()
        self.input_dim = input_dim
        self.output_dim = output_dim
        
        # Content type embedding
        self.content_embedding = nn.Embedding(self.cfg.num_content_types, self.cfg.content_embed_dim)
        
        # Shared base projection
        self.base_projection = nn.Sequential(
            nn.Linear(input_dim, self.cfg.hidden_dim),
            nn.LayerNorm(self.cfg.hidden_dim),
            self.cfg.get_activation(),
            nn.Dropout(self.cfg.dropout)
        )
        
        # FiLM-style conditioning network (replaces fragmented heads)
        self.film_generator = nn.Sequential(
            nn.Linear(self.cfg.content_embed_dim, self.cfg.hidden_dim),
            self.cfg.get_activation(),
            nn.Linear(self.cfg.hidden_dim, self.cfg.hidden_dim * 2)  # gamma & beta
        )
        
        # Final projection to output dim
        self.output_projection = nn.Sequential(
            nn.Linear(self.cfg.hidden_dim, output_dim),
            nn.LayerNorm(output_dim)
        )
        
        # Optional content classifier (detached from main gradient flow)
        if self.cfg.use_content_classifier:
            self.content_classifier = nn.Sequential(
                nn.Linear(input_dim, self.cfg.hidden_dim // 2),
                self.cfg.get_activation(),
                nn.Linear(self.cfg.hidden_dim // 2, self.cfg.num_content_types)
            )
        else:
            self.content_classifier = None
            
        self._init_weights()
        logger.info("ContentAwareProjectionV2 initialized | In: %d | Out: %d | Types: %d",
                    input_dim, output_dim, self.cfg.num_content_types)
        
    def _init_weights(self):
        for m in self.modules():
            if isinstance(m, nn.Linear):
                nn.init.kaiming_normal_(m.weight, nonlinearity='gelu')
                if m.bias is not None:
                    nn.init.zeros_(m.bias)
            elif isinstance(m, nn.Embedding):
                nn.init.normal_(m.weight, mean=0.0, std=0.02)
            elif isinstance(m, nn.LayerNorm):
                nn.init.ones_(m.weight)
                nn.init.zeros_(m.bias)
                
    def forward(self, x: torch.Tensor, content_type: Optional[torch.Tensor] = None) -> Tuple[torch.Tensor, Optional[torch.Tensor]]:
        """
        Args:
            x: [batch_size, input_dim]
            content_type: [batch_size] (optional, will be predicted if None)
        Returns:
            projected: [batch_size, output_dim]
            content_logits: [batch_size, num_content_types] (if classifier enabled)
        """
        if x.dim() != 2:
            raise ValueError(f"Expected 2D input tensor, got shape {x.shape}")
            
        batch_size = x.size(0)
        content_logits = None
        
        # Predict content type if not provided
        if content_type is None:
            if self.content_classifier is None:
                raise ValueError("content_type must be provided when use_content_classifier=False")
            content_logits = self.content_classifier(x.detach())  # Detach to avoid gradient interference
            content_type = torch.argmax(content_logits, dim=1)
            
        # Validate content_type bounds
        if content_type.max() >= self.cfg.num_content_types or content_type.min() < 0:
            raise ValueError(f"content_type indices out of bounds [0, {self.cfg.num_content_types-1}]")
            
        # Base features
        base_features = self.base_projection(x)  # [B, hidden]
        
        # Content conditioning via FiLM
        content_embeds = self.content_embedding(content_type)  # [B, embed_dim]
        film_params = self.film_generator(content_embeds)      # [B, hidden*2]
        gamma, beta = film_params.chunk(2, dim=-1)             # [B, hidden]
        
        # Apply modulation
        modulated = gamma * base_features + beta
        
        # Final projection
        projected = self.output_projection(modulated)
        
        return projected, content_logits

# ------------------------------------------------------------------
# Modality Fusion Network V2 (Masked & Robust)
# ------------------------------------------------------------------

class ModalityFusionNetworkV2(nn.Module):
    """
    Cross-modal attention fusion with proper masking for missing modalities.
    Handles variable modality presence per sample without shape errors.
    """
    
    def __init__(self, modality_dims: List[int], output_dim: int = 256, config: Optional[ProjectionConfig] = None):
        super().__init__()
        self.cfg = config or ProjectionConfig()
        self.modality_dims = modality_dims
        self.output_dim = output_dim
        self.num_modalities = len(modality_dims)
        
        if self.num_modalities == 0:
            raise ValueError("modality_dims cannot be empty")
            
        # Modality-specific projections to common space
        self.modality_projections = nn.ModuleList([
            nn.Sequential(
                nn.Linear(dim, self.cfg.hidden_dim),
                nn.LayerNorm(self.cfg.hidden_dim),
                self.cfg.get_activation(),
                nn.Linear(self.cfg.hidden_dim, output_dim),
                nn.LayerNorm(output_dim)
            ) for dim in modality_dims
        ])
        
        # Cross-modal self-attention
        self.cross_attention = nn.MultiheadAttention(
            embed_dim=output_dim,
            num_heads=self.cfg.num_heads,
            dropout=self.cfg.attention_dropout,
            batch_first=True
        )
        
        # Fusion head
        self.fusion_head = nn.Sequential(
            nn.Linear(output_dim, self.cfg.hidden_dim),
            nn.LayerNorm(self.cfg.hidden_dim),
            self.cfg.get_activation(),
            nn.Dropout(self.cfg.dropout),
            nn.Linear(self.cfg.hidden_dim, output_dim),
            nn.LayerNorm(output_dim)
        )
        
        self._init_weights()
        logger.info("ModalityFusionNetworkV2 initialized | Modalities: %d | Out: %d",
                    self.num_modalities, output_dim)
        
    def _init_weights(self):
        for m in self.modules():
            if isinstance(m, nn.Linear):
                nn.init.kaiming_normal_(m.weight, nonlinearity='gelu')
                if m.bias is not None:
                    nn.init.zeros_(m.bias)
            elif isinstance(m, nn.LayerNorm):
                nn.init.ones_(m.weight)
                nn.init.zeros_(m.bias)
                
    def forward(self, modality_embeddings: List[Optional[torch.Tensor]], 
                presence_mask: Optional[torch.Tensor] = None) -> torch.Tensor:
        """
        Args:
            modality_embeddings: List of [batch_size, dim_i] or None
            presence_mask: [batch_size, num_modalities] boolean (auto-generated if None)
        Returns:
            fused: [batch_size, output_dim]
        """
        batch_size = modality_embeddings[0].size(0) if modality_embeddings[0] is not None else 1
        
        # Auto-generate presence mask if not provided
        if presence_mask is None:
            presence_mask = torch.stack([
                torch.ones(batch_size, device=emb.device, dtype=torch.bool) if emb is not None 
                else torch.zeros(batch_size, device=emb.device if emb is not None else 'cpu', dtype=torch.bool)
                for emb in modality_embeddings
            ], dim=1)
            
        # Project available modalities
        projected = []
        for i, emb in enumerate(modality_embeddings):
            if emb is not None:
                proj = self.modality_projections[i](emb)  # [B, out_dim]
            else:
                # Zero tensor for missing modality (will be masked out)
                proj = torch.zeros(batch_size, self.output_dim, device=modality_embeddings[0].device if modality_embeddings[0] is not None else 'cpu')
            projected.append(proj.unsqueeze(1))  # [B, 1, out_dim]
            
        stacked = torch.cat(projected, dim=1)  # [B, num_mod, out_dim]
        
        # Create key padding mask for attention (True = ignore)
        key_padding_mask = ~presence_mask  # [B, num_mod]
        
        # Apply cross-modal attention with masking
        attended, _ = self.cross_attention(
            stacked, stacked, stacked,
            key_padding_mask=key_padding_mask
        )  # [B, num_mod, out_dim]
        
        # Masked mean pooling over modalities
        mask_float = presence_mask.unsqueeze(-1).float()  # [B, num_mod, 1]
        masked_sum = (attended * mask_float).sum(dim=1)   # [B, out_dim]
        modality_counts = mask_float.sum(dim=1).clamp(min=1.0)  # Avoid div by zero
        pooled = masked_sum / modality_counts
        
        # Final fusion
        fused = self.fusion_head(pooled)
        return fused

# ------------------------------------------------------------------
# Adaptive Projection V2 (Gradient-Stable Gating)
# ------------------------------------------------------------------

class AdaptiveProjectionV2(nn.Module):
    """
    Complexity-aware projection with stable, normalized multiplicative gating.
    Prevents gradient explosion via clamping and learnable scaling.
    """
    
    def __init__(self, input_dim: int, output_dim: int, config: Optional[ProjectionConfig] = None):
        super().__init__()
        self.cfg = config or ProjectionConfig()
        self.input_dim = input_dim
        self.output_dim = output_dim
        
        # Main projection
        self.layers = nn.Sequential(
            nn.Linear(input_dim, self.cfg.hidden_dim),
            nn.LayerNorm(self.cfg.hidden_dim),
            self.cfg.get_activation(),
            nn.Dropout(self.cfg.dropout),
            nn.Linear(self.cfg.hidden_dim, self.cfg.hidden_dim // 2),
            self.cfg.get_activation(),
            nn.Linear(self.cfg.hidden_dim // 2, output_dim),
            nn.LayerNorm(output_dim)
        )
        
        # Complexity gate
        self.complexity_gate = nn.Sequential(
            nn.Linear(input_dim, self.cfg.complexity_gate_dim),
            self.cfg.get_activation(),
            nn.Linear(self.cfg.complexity_gate_dim, output_dim),
            nn.Sigmoid()  # Bounded [0, 1]
        )
        
        # Learnable scale for gating strength
        self.gate_scale = nn.Parameter(torch.tensor(self.cfg.complexity_scale))
        
        self._init_weights()
        logger.info("AdaptiveProjectionV2 initialized | In: %d | Out: %d | Gate Scale: %.2f",
                    input_dim, output_dim, self.cfg.complexity_scale)
        
    def _init_weights(self):
        for m in self.modules():
            if isinstance(m, nn.Linear):
                nn.init.kaiming_normal_(m.weight, nonlinearity='gelu')
                if m.bias is not None:
                    nn.init.zeros_(m.bias)
            elif isinstance(m, nn.LayerNorm):
                nn.init.ones_(m.weight)
                nn.init.zeros_(m.bias)
                
    def forward(self, x: torch.Tensor, complexity: Optional[torch.Tensor] = None) -> torch.Tensor:
        """
        Args:
            x: [batch_size, input_dim]
            complexity: [batch_size] or [batch_size, 1], expected in [0, 1]
        """
        base_projection = self.layers(x)
        
        if complexity is not None:
            # Normalize & clamp complexity to [0, 1]
            if complexity.dim() == 1:
                complexity = complexity.unsqueeze(1)
            complexity = torch.clamp(complexity, 0.0, 1.0)
            
            # Stable gating
            gate_weights = self.complexity_gate(x)  # [B, out_dim] in [0, 1]
            modulation = 1.0 + self.gate_scale * complexity * gate_weights
            return base_projection * modulation
            
        return base_projection

class ResonanceProjectorV3(nn.Module):
    """
    256d Residual MLP with LayerNorm — Prerequisite Space Projector.

    Maps 768d Nomic semantic embeddings into a compact 256d prerequisite
    space where cosine similarity encodes prerequisite relationships.

    Architecture:
        input (768d) → fc1 (512d) + LayerNorm + GELU
                     → fc2 (256d) + LayerNorm
                     → + residual shortcut (768d → 256d)
                     → L2-normalize

    Training target: InfoNCE contrastive loss on prerequisite pairs
    from AL-CPL (2,383) + LectureBank (208) + Khan Academy (500-1,000).
    """

    MODEL_VERSION: str = "nomic-v1.5_projector_v3"
    CHECKPOINT_FILENAME: str = "nomic-v1.5_projector_v3.pt"

    def __init__(self, input_dim: int = 768, output_dim: int = 256):
        super().__init__()
        self.input_dim  = input_dim
        self.output_dim = output_dim

        # Main projection path
        self.fc1   = nn.Linear(input_dim, 512)
        self.norm1 = nn.LayerNorm(512)
        self.fc2   = nn.Linear(512, output_dim)
        self.norm2 = nn.LayerNorm(output_dim)

        # Residual shortcut bypasses the bottleneck
        self.res = nn.Linear(input_dim, output_dim, bias=False)
        self.act = nn.GELU()

        self._init_weights()
        logger.info(
            "ResonanceProjectorV3 initialized | "
            "In: %d → Hidden: 512 → Out: %d | Params: %s",
            input_dim, output_dim, f"{self.parameter_count:,}"
        )

    # ── Weight Initialization ─────────────────────────────────────────────
    def _init_weights(self) -> None:
        """Kaiming-normal init for GELU layers; ones/zeros for LayerNorm."""
        for m in self.modules():
            if isinstance(m, nn.Linear):
                nn.init.kaiming_normal_(m.weight, nonlinearity="relu")
                if m.bias is not None:
                    nn.init.zeros_(m.bias)
            elif isinstance(m, nn.LayerNorm):
                nn.init.ones_(m.weight)
                nn.init.zeros_(m.bias)

    # ── Forward Pass ─────────────────────────────────────────────────────
    def forward(self, x: torch.Tensor) -> torch.Tensor:
        """
        Args:
            x: [batch, input_dim] float tensor (L2-normalized Nomic embeddings).
        Returns:
            proj: [batch, output_dim] L2-normalized projected vectors.
        """
        h = self.act(self.norm1(self.fc1(x)))  # [B, 512]
        h = self.norm2(self.fc2(h))             # [B, 256]
        return F.normalize(h + self.res(x), dim=-1)  # L2 normalize

    # ── Convenience API ──────────────────────────────────────────────────
    @property
    def parameter_count(self) -> int:
        """Total trainable parameter count."""
        return sum(p.numel() for p in self.parameters() if p.requires_grad)

    @torch.no_grad()
    def project_batch(
        self,
        embeddings: List[List[float]],
        device: Optional[str] = None,
    ) -> List[List[float]]:
        """
        Project a batch of raw 768d float lists → 256d projected float lists.
        Handles device placement and no-grad context automatically.

        Args:
            embeddings : list of 768d embedding lists (e.g. from NodeSignature.embedding)
            device     : 'cuda' | 'cpu' | None (auto-detect)
        Returns:
            list of 256d projected float lists
        """
        if device is None:
            device = next(self.parameters()).device
        tensor = torch.tensor(embeddings, dtype=torch.float32, device=device)
        projected = self(tensor)
        return projected.cpu().numpy().tolist()

    # ── Checkpoint I/O ───────────────────────────────────────────────────
    def save_checkpoint(
        self,
        path: str,
        val_accuracy: Optional[float] = None,
        epoch: Optional[int] = None,
    ) -> None:
        """
        Save model state dict + metadata to disk.

        Args:
            path          : Full path to save the .pt file.
            val_accuracy  : Held-out prerequisite accuracy at checkpoint time.
            epoch         : Training epoch at checkpoint time.
        """
        payload = {
            "model_version": self.MODEL_VERSION,
            "input_dim":     self.input_dim,
            "output_dim":    self.output_dim,
            "state_dict":    self.state_dict(),
            "val_accuracy":  val_accuracy,
            "epoch":         epoch,
        }
        torch.save(payload, path)
        logger.info(
            "Saved ResonanceProjectorV3 checkpoint → %s "
            "(val_acc=%.4f, epoch=%s)",
            path, val_accuracy or 0.0, epoch or "?"
        )

    @classmethod
    def load_checkpoint(
        cls,
        path: str,
        device: str = "cpu",
        min_accuracy: float = 0.85,
    ) -> "ResonanceProjectorV3":
        """
        Load a ResonanceProjectorV3 from a checkpoint file.

        Enforces the validation gate: raises ValueError if the saved
        val_accuracy < min_accuracy (default 85%).

        Args:
            path         : Path to the .pt checkpoint file.
            device       : Torch device to map weights to.
            min_accuracy : Minimum acceptable held-out accuracy gate.
        Returns:
            Loaded and eval()-mode ResonanceProjectorV3 instance.
        Raises:
            ValueError if checkpoint fails the accuracy gate.
            FileNotFoundError if the file doesn't exist.
        """
        import os
        if not os.path.exists(path):
            raise FileNotFoundError(
                f"Projector checkpoint not found: {path}. "
                f"Run resoencoder/training/train_projector.py first."
            )

        payload = torch.load(path, map_location=device)

        # Accuracy gate — block bad checkpoints from entering production
        val_acc = payload.get("val_accuracy")
        if val_acc is not None and val_acc < min_accuracy:
            raise ValueError(
                f"Checkpoint rejected: val_accuracy={val_acc:.4f} < "
                f"required {min_accuracy:.4f}. Retrain the projector."
            )

        model = cls(
            input_dim=payload.get("input_dim", 768),
            output_dim=payload.get("output_dim", 256),
        )
        model.load_state_dict(payload["state_dict"])
        model.to(device)
        model.eval()

        logger.info(
            "Loaded ResonanceProjectorV3 v=%s | val_acc=%.4f | epoch=%s",
            payload.get("model_version", "?"),
            val_acc or 0.0,
            payload.get("epoch", "?"),
        )
        return model

