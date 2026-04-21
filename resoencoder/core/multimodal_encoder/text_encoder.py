"""
core/text_encoder.py - Production Edition
=========================================

Production-ready text encoder for educational content.
- Proper nn.Module integration (supports training & inference)
- Automatic device placement & gradient control
- Configurable pooling strategies (mean, cls, max)
- Efficient batching with CPU offloading & progress tracking
- Clean separation of training (forward) vs inference (encode)
"""

import torch
import torch.nn as nn
from transformers import AutoTokenizer, AutoModel
from typing import List, Optional, Literal, Union
import logging
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

@dataclass
class TextEncoderConfig:
    """Configuration for production text encoder."""
    model_name: str = "sentence-transformers/all-MiniLM-L6-v2"
    max_length: int = 512
    device: Optional[str] = None
    pooling_strategy: Literal["mean", "cls", "max"] = "mean"
    gradient_enabled: bool = False
    batch_size: int = 32
    return_numpy: bool = False

class TextEncoder(nn.Module):
    """
    Specialized text encoder for educational content.
    Supports fine-tuning, inference, and multi-device deployment.
    """
    
    def __init__(self, config: Optional[TextEncoderConfig] = None):
        super().__init__()
        self.cfg = config or TextEncoderConfig()
        
        # Auto-detect device
        self.device = torch.device(
            self.cfg.device if self.cfg.device else 
            ("cuda" if torch.cuda.is_available() else "cpu")
        )
        
        logger.info(f"📥 Initializing TextEncoder: {self.cfg.model_name} on {self.device}")
        
        # Load tokenizer & model
        self.tokenizer = AutoTokenizer.from_pretrained(self.cfg.model_name)
        self.model = AutoModel.from_pretrained(self.cfg.model_name)
        self.model.to(self.device)
        
        # Gradient control
        self.set_grad_mode(self.cfg.gradient_enabled)
        
        self.embedding_dim = self.model.config.hidden_size
        logger.info(f"✅ TextEncoder initialized | Dim: {self.embedding_dim} | Pooling: {self.cfg.pooling_strategy}")

    def set_grad_mode(self, enabled: bool) -> None:
        """Toggle gradient tracking for training/inference."""
        self.cfg.gradient_enabled = enabled
        for param in self.model.parameters():
            param.requires_grad = enabled
        if not enabled:
            self.model.eval()
        else:
            self.model.train()

    def forward(self, input_ids: torch.Tensor, attention_mask: torch.Tensor) -> torch.Tensor:
        """Standard PyTorch forward pass (supports training)."""
        outputs = self.model(input_ids=input_ids, attention_mask=attention_mask)
        return self._pool_embeddings(outputs, attention_mask)

    def _pool_embeddings(self, model_output, attention_mask: torch.Tensor) -> torch.Tensor:
        """Apply configured pooling strategy."""
        last_hidden = model_output.last_hidden_state
        if self.cfg.pooling_strategy == "mean":
            mask_expanded = attention_mask.unsqueeze(-1).expand(last_hidden.size()).float()
            return torch.sum(last_hidden * mask_expanded, 1) / torch.clamp(mask_expanded.sum(1), min=1e-9)
        elif self.cfg.pooling_strategy == "cls":
            return last_hidden[:, 0, :]
        elif self.cfg.pooling_strategy == "max":
            mask_expanded = attention_mask.unsqueeze(-1).expand(last_hidden.size()).float()
            last_hidden[mask_expanded == 0] = -1e9
            return torch.max(last_hidden, 1)[0]
        else:
            raise ValueError(f"Unknown pooling strategy: {self.cfg.pooling_strategy}")

    @torch.no_grad()
    def encode(
        self, 
        texts: List[str], 
        batch_size: Optional[int] = None, 
        show_progress: bool = True,
        convert_to_numpy: Optional[bool] = None
    ) -> Union[torch.Tensor, np.ndarray]:
        """High-throughput inference encoding with batching & device management."""
        if not texts:
            raise ValueError("Input texts list cannot be empty.")
            
        batch_size = batch_size or self.cfg.batch_size
        convert_to_numpy = convert_to_numpy if convert_to_numpy is not None else self.cfg.return_numpy
        device = self.device
        all_embeddings = []
        
        for i in range(0, len(texts), batch_size):
            batch = texts[i:i + batch_size]
            inputs = self.tokenizer(
                batch, 
                padding=True, 
                truncation=True, 
                max_length=self.cfg.max_length, 
                return_tensors="pt"
            ).to(device)
            
            embeddings = self.forward(inputs["input_ids"], inputs["attention_mask"])
            all_embeddings.append(embeddings.cpu())  # Offload to CPU to save GPU VRAM
            
        result = torch.cat(all_embeddings, dim=0)
        return result.numpy() if convert_to_numpy else result

    @property
    def output_dim(self) -> int:
        """Alias for embedding dimension."""
        return self.embedding_dim

# Factory function
def create_text_encoder(
    model_name: str = "sentence-transformers/all-MiniLM-L6-v2",
    device: Optional[str] = None,
    for_training: bool = False,
    pooling: Literal["mean", "cls", "max"] = "mean"
) -> TextEncoder:
    """Create a configured TextEncoder instance."""
    cfg = TextEncoderConfig(
        model_name=model_name,
        device=device,
        gradient_enabled=for_training,
        pooling_strategy=pooling
    )
    return TextEncoder(cfg)