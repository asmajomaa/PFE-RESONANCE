import torch
import torch.nn as nn
from typing import List, Optional

class ContentAwareProjection(nn.Module):
    """
    Content-aware projection network that adapts based on content type
    """
    
    def __init__(self, input_dim: int, output_dim: int, num_content_types: int = 5):
        super().__init__()
        self.input_dim = input_dim
        self.output_dim = output_dim
        self.num_content_types = num_content_types
        
        # Content type embedding
        self.content_embedding = nn.Embedding(num_content_types, 64)
        
        # Shared base projection
        self.base_projection = nn.Sequential(
            nn.Linear(input_dim, 512),
            nn.LayerNorm(512),
            nn.GELU(),
            nn.Dropout(0.1)
        )
        
        # Content-specific projections
        self.content_projections = nn.ModuleList([
            nn.Sequential(
                nn.Linear(512 + 64, 256),  # +64 for content embedding
                nn.GELU(),
                nn.Linear(256, output_dim),
                nn.LayerNorm(output_dim)
            ) for _ in range(num_content_types)
        ])
        
        # Content type classifier (simple MLP)
        self.content_classifier = nn.Sequential(
            nn.Linear(input_dim, 256),
            nn.GELU(),
            nn.Linear(256, num_content_types)
        )
    
    def forward(self, x: torch.Tensor, content_type: Optional[torch.Tensor] = None) -> torch.Tensor:
        """
        Args:
            x: Input tensor [batch_size, input_dim]
            content_type: Optional content type indices [batch_size]
        """
        batch_size = x.shape[0]
        
        # If content_type not provided, predict it
        if content_type is None:
            content_logits = self.content_classifier(x)
            content_type = torch.argmax(content_logits, dim=1)
        
        # Base projection
        base_features = self.base_projection(x)
        
        # Get content embeddings
        content_embeds = self.content_embedding(content_type)  # [batch_size, 64]
        
        # Combine with base features
        combined = torch.cat([base_features, content_embeds], dim=1)
        
        # Apply content-specific projection
        outputs = []
        for i in range(batch_size):
            content_idx = content_type[i].item()
            projected = self.content_projections[content_idx](combined[i].unsqueeze(0))
            outputs.append(projected)
        
        return torch.cat(outputs, dim=0)

class ModalityFusionNetwork(nn.Module):
    """
    Fuses multiple modalities into unified resonance space
    """
    
    def __init__(self, modality_dims: List[int], output_dim: int = 256):
        super().__init__()
        self.modality_dims = modality_dims
        self.output_dim = output_dim
        self.num_modalities = len(modality_dims)
        
        # Modality-specific projections to common space
        self.modality_projections = nn.ModuleList([
            nn.Sequential(
                nn.Linear(dim, 256),
                nn.LayerNorm(256),
                nn.GELU(),
                nn.Linear(256, output_dim)
            ) for dim in modality_dims
        ])
        
        # Cross-modal attention
        self.cross_attention = nn.MultiheadAttention(
            embed_dim=output_dim,
            num_heads=8,
            dropout=0.1,
            batch_first=True
        )
        
        # Fusion layer
        self.fusion = nn.Sequential(
            nn.Linear(output_dim * self.num_modalities, 512),
            nn.LayerNorm(512),
            nn.GELU(),
            nn.Dropout(0.1),
            nn.Linear(512, output_dim),
            nn.LayerNorm(output_dim)
        )
    
    def forward(self, modality_embeddings: List[torch.Tensor]) -> torch.Tensor:
        """
        Args:
            modality_embeddings: List of tensors from different modalities
        """
        # Project each modality to common space
        projected_modalities = []
        for i, embedding in enumerate(modality_embeddings):
            if embedding is not None:
                projected = self.modality_projections[i](embedding)
                projected_modalities.append(projected.unsqueeze(1))  # [batch, 1, dim]
        
        if not projected_modalities:
            return torch.zeros(len(modality_embeddings[0]), self.output_dim)
        
        # Stack for cross-attention
        stacked = torch.cat(projected_modalities, dim=1)  # [batch, num_mod, dim]
        
        # Apply cross-modal attention
        attended, _ = self.cross_attention(stacked, stacked, stacked)
        
        # Flatten and fuse
        batch_size = attended.shape[0]
        flattened = attended.view(batch_size, -1)  # [batch, num_mod * dim]
        
        fused = self.fusion(flattened)
        return fused

class AdaptiveProjection(nn.Module):
    """
    Adaptive projection that learns optimal mapping for educational content
    """
    
    def __init__(self, input_dim: int, output_dim: int, complexity_aware: bool = True):
        super().__init__()
        self.input_dim = input_dim
        self.output_dim = output_dim
        self.complexity_aware = complexity_aware
        
        # Main projection network
        self.layers = nn.Sequential(
            nn.Linear(input_dim, 512),
            nn.LayerNorm(512),
            nn.GELU(),
            nn.Dropout(0.1),
            nn.Linear(512, 256),
            nn.GELU(),
            nn.Linear(256, output_dim),
            nn.LayerNorm(output_dim)
        )
        
        # Complexity gate (optional)
        if complexity_aware:
            self.complexity_gate = nn.Sequential(
                nn.Linear(input_dim, 128),
                nn.GELU(),
                nn.Linear(128, output_dim),
                nn.Sigmoid()
            )
    
    def forward(self, x: torch.Tensor, complexity: Optional[torch.Tensor] = None) -> torch.Tensor:
        base_projection = self.layers(x)
        
        if self.complexity_aware and complexity is not None:
            gate_weights = self.complexity_gate(x)
            # Adjust projection based on complexity
            adjusted_projection = base_projection * (1 + complexity.unsqueeze(1) * gate_weights)
            return adjusted_projection
        
        return base_projection

# Factory functions
def create_content_aware_projection(input_dim: int, output_dim: int) -> ContentAwareProjection:
    return ContentAwareProjection(input_dim, output_dim)

def create_modality_fusion(modality_dims: List[int], output_dim: int = 256) -> ModalityFusionNetwork:
    return ModalityFusionNetwork(modality_dims, output_dim)

def create_adaptive_projection(input_dim: int, output_dim: int, complexity_aware: bool = True) -> AdaptiveProjection:
    """
    Creates an adaptive projection network with specified dimensions
    
    Args:
        input_dim: Input dimension
        output_dim: Output dimension
        complexity_aware: Whether to use complexity-aware gating
        
    Returns:
        An AdaptiveProjection instance
    """
    return AdaptiveProjection(input_dim, output_dim, complexity_aware)