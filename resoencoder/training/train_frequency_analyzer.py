"""
Professional Training System for Educational Frequency Analyzer with mHC Stabilization
Version 2.0 - Production-Ready Training Pipeline

Features:
- Multi-GPU/TPU distributed training
- Mixed precision training
- Comprehensive logging (TensorBoard, MLflow, Weights & Biases)
- Advanced metrics and visualizations
- Hyperparameter optimization with Optuna
- Model checkpointing and early stopping
- Curriculum learning
- Gradient accumulation and clipping
- Learning rate scheduling with warmup
- Automated model export and deployment
"""

import torch
import torch.nn as nn
import torch.optim as optim
from torch.utils.data import Dataset, DataLoader, random_split
from torch.utils.tensorboard import SummaryWriter
from torch.cuda.amp import autocast, GradScaler
from torch.nn.parallel import DistributedDataParallel as DDP
from torch.distributed import init_process_group, destroy_process_group
import torch.multiprocessing as mp
import torch.distributed as dist

import json
import sys
import os
import logging
import time
import pickle
from pathlib import Path
from typing import Dict, List, Tuple, Optional, Union, Any, Callable
from datetime import datetime, timedelta
from collections import defaultdict, deque
from dataclasses import dataclass, asdict
from enum import Enum
import random
import numpy as np
import polars as pl
from tqdm import tqdm
import warnings
warnings.filterwarnings('ignore')

# Fix import paths
sys.path.append(str(Path(__file__).parent.parent.parent))
from resoencoder.core.calibration import CalibrationConfig, CalibrationPipeline

# Pydantic imports
from pydantic import (
    BaseModel, 
    Field, 
    validator, 
    field_validator,
    confloat, 
    conint, 
    ValidationError,
    root_validator,
    ConfigDict
)
from pydantic_settings import BaseSettings

# Optional imports for advanced features
try:
    import mlflow
    MLFLOW_AVAILABLE = True
except ImportError:
    MLFLOW_AVAILABLE = False

try:
    import wandb
    WANDB_AVAILABLE = True
except ImportError:
    WANDB_AVAILABLE = False

try:
    import optuna
    OPTUNA_AVAILABLE = True
except ImportError:
    OPTUNA_AVAILABLE = False

# Add parent directory to path
sys.path.append(str(Path(__file__).parent.parent.parent))

from resoencoder.core.frequency_analyzer import EducationalFrequencyAnalyzer
from resoencoder.core.encoder import ResonanceEncoder

# ============================================================================
# Logging Configuration
# ============================================================================

def setup_training_logging(log_dir: Path, log_level: str = "INFO") -> logging.Logger:
    """Configure comprehensive logging for training."""
    log_dir.mkdir(parents=True, exist_ok=True)
    
    # Create logger
    logger = logging.getLogger("EducationalFrequencyTrainer")
    logger.setLevel(getattr(logging, log_level.upper()))
    
    # Remove existing handlers
    logger.handlers.clear()
    
    # Console handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_format = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    console_handler.setFormatter(console_format)
    logger.addHandler(console_handler)
    
    # File handler
    log_file = log_dir / f"training_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
    file_handler = logging.FileHandler(log_file, encoding='utf-8')
    file_format = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    file_handler.setFormatter(file_format)
    logger.addHandler(file_handler)
    
    return logger

logger = setup_training_logging(Path("logs"))


# ============================================================================
# Pydantic Models for Configuration
# ============================================================================

class EducationalBand(str, Enum):
    """Educational taxonomy bands."""
    FUNDAMENTAL = "fundamental"
    PROCEDURAL = "procedural"
    ANALYTICAL = "analytical"
    APPLICATIVE = "applicative"
    CREATIVE = "creative"


class TrainingConfig(BaseSettings):
    """Comprehensive training configuration with validation."""
    
    # Paths
    data_path: str = Field(..., description="Path to training data JSON")
    output_dir: str = Field("./training_output", description="Output directory")
    checkpoint_dir: str = Field("./checkpoints", description="Checkpoint directory")
    log_dir: str = Field("./logs", description="Log directory")
    
    # Training parameters
    num_epochs: conint(ge=1, le=1000) = Field(100, description="Number of epochs")
    batch_size: conint(ge=1, le=1024) = Field(32, description="Batch size")
    learning_rate: confloat(ge=1e-6, le=1e-1) = Field(5e-4, description="Learning rate")
    weight_decay: confloat(ge=0.0, le=1e-1) = Field(1e-5, description="Weight decay")
    gradient_clip: confloat(ge=0.0, le=10.0) = Field(1.0, description="Gradient clipping norm")
    
    # Model parameters
    input_dim: conint(ge=128, le=4096) = Field(384, description="Input embedding dimension")
    num_frequency_bands: conint(ge=32, le=512) = Field(128, description="Number of frequency bands")
    hidden_dim: conint(ge=128, le=2048) = Field(512, description="Hidden dimension")
    num_layers: conint(ge=1, le=10) = Field(3, description="Number of layers")
    dropout: confloat(ge=0.0, le=0.5) = Field(0.1, description="Dropout rate")
    
    # Loss weights
    kl_weight: confloat(ge=0.0, le=10.0) = Field(2.0, description="KL divergence weight")
    manifold_weight: confloat(ge=0.0, le=10.0) = Field(0.1, description="Manifold constraint weight")
    difficulty_weight: confloat(ge=0.0, le=10.0) = Field(0.1, description="Difficulty prediction weight")
    regularization_weight: confloat(ge=0.0, le=10.0) = Field(1e-4, description="L2 regularization weight")
    
    # Optimization
    optimizer: str = Field("adamw", pattern="^(adam|adamw|sgd|rmsprop)$")
    scheduler: str = Field("cosine", pattern="^(cosine|step|plateau|exponential|onecycle)$")
    warmup_epochs: conint(ge=0, le=50) = Field(5, description="Warmup epochs")
    min_lr: confloat(ge=1e-7, le=1e-3) = Field(1e-6, description="Minimum learning rate")
    
    # Training settings
    device: str = Field("cuda", pattern="^(cuda|cpu|mps)$")
    num_workers: conint(ge=0, le=64) = Field(4, description="DataLoader workers")
    seed: conint(ge=0, le=2**32-1) = Field(42, description="Random seed")
    use_amp: bool = Field(True, description="Use Automatic Mixed Precision")
    gradient_accumulation: conint(ge=1, le=32) = Field(1, description="Gradient accumulation steps")
    
    # Validation & Checkpointing
    validation_split: confloat(ge=0.0, le=0.5) = Field(0.2, description="Validation split ratio")
    early_stopping_patience: conint(ge=0, le=100) = Field(10, description="Early stopping patience")
    checkpoint_frequency: conint(ge=1, le=100) = Field(5, description="Checkpoint frequency (epochs)")
    save_best_only: bool = Field(True, description="Save only best model")
    
    # Distributed training
    distributed: bool = Field(False, description="Use distributed training")
    world_size: conint(ge=1, le=64) = Field(1, description="Number of processes for DDP")
    backend: str = Field("nccl", pattern="^(nccl|gloo|mpi)$")
    
    # Logging & Monitoring
    log_level: str = Field("INFO", pattern="^(DEBUG|INFO|WARNING|ERROR|CRITICAL)$")
    use_tensorboard: bool = Field(True, description="Use TensorBoard")
    use_mlflow: bool = Field(False, description="Use MLflow")
    use_wandb: bool = Field(False, description="Use Weights & Biases")
    wandb_project: str = Field("educational-frequency-analyzer", description="W&B project name")
    wandb_entity: Optional[str] = Field(None, description="W&B entity/username")
    
    # Advanced features
    curriculum_learning: bool = Field(False, description="Use curriculum learning")
    curriculum_stages: conint(ge=1, le=10) = Field(3, description="Curriculum stages")
    label_smoothing: confloat(ge=0.0, le=0.5) = Field(0.0, description="Label smoothing epsilon")
    mixup_alpha: confloat(ge=0.0, le=1.0) = Field(0.0, description="Mixup alpha parameter")
    
    # Calibration
    calibration: CalibrationConfig = Field(default_factory=CalibrationConfig)
    
    model_config = ConfigDict(
        env_prefix="TRAINING_",
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore"
    )
    
    @field_validator('data_path')
    @classmethod
    def validate_data_path(cls, v):
        """Validate that data path exists."""
        if not Path(v).exists():
            raise ValueError(f"Data path does not exist: {v}")
        return v
    
    @validator('output_dir', 'checkpoint_dir', 'log_dir')
    def create_directories(cls, v):
        """Create directories if they don't exist."""
        Path(v).mkdir(parents=True, exist_ok=True)
        return v
    
    @validator('device')
    def validate_device(cls, v, values):
        """Validate device availability."""
        if v == 'cuda' and not torch.cuda.is_available():
            logger.warning("CUDA not available, falling back to CPU")
            return 'cpu'
        elif v == 'mps' and not hasattr(torch.backends, 'mps'):
            logger.warning("MPS not available, falling back to CPU")
            return 'cpu'
        return v
    
    @root_validator(skip_on_failure=True)
    def validate_distributed_settings(cls, values):
        """Validate distributed training settings."""
        if values.get('distributed', False) and values.get('world_size', 1) == 1:
            logger.warning("Distributed training requires world_size > 1, disabling distributed")
            values['distributed'] = False
        return values


class ExperimentMetadata(BaseModel):
    """Metadata for tracking experiments."""
    experiment_id: str = Field(default_factory=lambda: f"exp_{datetime.now().strftime('%Y%m%d_%H%M%S')}")
    experiment_name: str = Field("educational_frequency_training")
    description: Optional[str] = Field(None)
    git_commit: Optional[str] = Field(None)
    created_at: datetime = Field(default_factory=datetime.now)
    config: TrainingConfig = Field(...)
    metrics: Dict[str, List[float]] = Field(default_factory=dict)
    best_metrics: Dict[str, float] = Field(default_factory=dict)
    artifacts: Dict[str, str] = Field(default_factory=dict)
    
    model_config = ConfigDict(
        json_encoders={datetime: lambda v: v.isoformat()}
    )
    
    def add_metric(self, name: str, value: float, epoch: int):
        """Add metric value for tracking."""
        if name not in self.metrics:
            self.metrics[name] = []
        
        # Ensure list is long enough
        while len(self.metrics[name]) <= epoch:
            self.metrics[name].append(None)
        
        self.metrics[name][epoch] = value
    
    def update_best_metric(self, name: str, value: float, mode: str = 'min'):
        """Update best metric value."""
        if name not in self.best_metrics:
            self.best_metrics[name] = value
        elif mode == 'min' and value < self.best_metrics[name]:
            self.best_metrics[name] = value
        elif mode == 'max' and value > self.best_metrics[name]:
            self.best_metrics[name] = value
    
    def save(self, path: Path):
        """Save metadata to JSON file."""
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(self.model_dump(), f, indent=2, ensure_ascii=False)
    
    @classmethod
    def load(cls, path: Path) -> 'ExperimentMetadata':
        """Load metadata from JSON file."""
        with open(path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        return cls(**data)


# ============================================================================
# Enhanced Dataset Classes
# ============================================================================

class EducationalDocumentDataset(Dataset):
    """Enhanced dataset for labeled educational content with advanced features."""
    
    def __init__(
        self, 
        data_path: Union[str, Path],
        encoder: ResonanceEncoder,
        config: TrainingConfig,
        split: str = 'train',
        transform: Optional[Callable] = None
    ):
        """
        Args:
            data_path: Path to JSON data file
            encoder: Pre-trained ResonanceEncoder
            config: Training configuration
            split: 'train', 'val', or 'test'
            transform: Optional data augmentation transform
        """
        self.config = config
        self.encoder = encoder
        self.split = split
        self.transform = transform
        
        # Load data
        if str(data_path).endswith('.parquet'):
            self.df = pl.read_parquet(data_path)
            # Process polars dataframe
            self.documents = self._process_polars_df(self.df)
        else:
            with open(data_path, 'r', encoding='utf-8') as f:
                raw_data = json.load(f)
            # Filter and process documents
            self.documents = self._process_documents(raw_data['documents'])
        
        # Pre-compute embeddings (can be memory intensive)
        self.embeddings = self._precompute_embeddings()
        
        # Curriculum learning: sort by difficulty
        if config.curriculum_learning and split == 'train':
            self._apply_curriculum_sorting()
        
        logger.info(f"Loaded {len(self.documents)} documents for {split} split")
    
    def _process_polars_df(self, df: pl.DataFrame) -> List[Dict]:
        """Process documents from Polars DataFrame."""
        documents = []
        
        # Check if cognitive columns exist
        cognitive_cols = ['fundamental', 'procedural', 'analytical', 'applicative', 'creative']
        has_labels = all(col in df.columns for col in cognitive_cols)
        
        for row in df.to_dicts():
            try:
                if not row.get('text') or len(str(row['text']).strip()) < 10:
                    continue
                
                doc = {
                    'text': str(row['text']),
                    'difficulty': float(row.get('difficulty', 5.0))
                }
                
                if has_labels:
                    doc['labels'] = {col: float(row[col]) for col in cognitive_cols}
                elif 'labels' in row and isinstance(row['labels'], dict):
                    doc['labels'] = row['labels']
                else:
                    # Fallback for unlabeled data - should not happen with our calibrated dataset
                    continue
                
                documents.append(doc)
            except Exception as e:
                continue
                
        return documents

    def _process_documents(self, raw_documents: List[Dict]) -> List[Dict]:
        """Process and validate documents."""
        processed = []
        
        for doc in raw_documents:
            try:
                # Validate required fields
                if 'text' not in doc or len(doc['text'].strip()) < 10:
                    continue
                
                if 'labels' not in doc:
                    continue
                
                # Ensure labels exist and sum to ~1.0
                labels = doc['labels']
                required_labels = ['fundamental', 'procedural', 'analytical', 'applicative', 'creative']
                
                if not all(label in labels for label in required_labels):
                    continue
                
                # Normalize labels
                label_sum = sum(labels[label] for label in required_labels)
                if abs(label_sum - 1.0) > 0.01:
                    # Normalize
                    for label in required_labels:
                        labels[label] = labels[label] / label_sum
                
                # Add difficulty with default
                if 'difficulty' not in doc:
                    doc['difficulty'] = 5.0
                
                processed.append(doc)
                
            except Exception as e:
                logger.debug(f"Error processing document: {e}")
                continue
        
        return processed
    
    def _precompute_embeddings(self) -> torch.Tensor:
        """Pre-compute embeddings for all documents."""
        logger.info(f"Pre-computing embeddings for {len(self.documents)} documents...")
        
        all_embeddings = []
        
        # Process in batches for efficiency
        batch_size = 32
        texts = [doc['text'] for doc in self.documents]
        
        for i in range(0, len(texts), batch_size):
            batch_texts = texts[i:i+batch_size]
            
            with torch.no_grad():
                # Use encoder's underlying model (now with correct attribute check)
                if hasattr(self.encoder, 'text_model'):
                    embeddings_np = self.encoder.text_model.encode(
                        batch_texts, 
                        convert_to_tensor=False,
                        show_progress_bar=False
                    )
                elif hasattr(self.encoder, 'text_encoder'):
                    embeddings_np = self.encoder.text_encoder.encode(
                        batch_texts, 
                        convert_to_tensor=False,
                        show_progress_bar=False
                    )
                else:
                    # Fallback should be more explicit if possible
                    logger.warning("No text_model found in encoder, using fallback encoding")
                    embeddings_list = []
                    for txt in batch_texts:
                        sig = self.encoder.encode_text(txt)
                        embeddings_list.append(sig['embedding'])
                    embeddings_np = np.stack(embeddings_list)
                
                embeddings = torch.tensor(embeddings_np, dtype=torch.float32)
                all_embeddings.append(embeddings)
            
            if (i // batch_size) % 10 == 0:
                logger.debug(f"  Processed {min(i+batch_size, len(texts))}/{len(texts)} documents")
        
        return torch.cat(all_embeddings, dim=0)
    
    def _apply_curriculum_sorting(self):
        """Sort documents by difficulty for curriculum learning."""
        difficulties = [doc['difficulty'] for doc in self.documents]
        sorted_indices = np.argsort(difficulties)
        
        # Reorder documents and embeddings
        self.documents = [self.documents[i] for i in sorted_indices]
        self.embeddings = self.embeddings[sorted_indices]
        
        logger.info(f"Curriculum learning: sorted {len(self.documents)} documents by difficulty")
    
    def __len__(self) -> int:
        return len(self.documents)
    
    def __getitem__(self, idx: int) -> Tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
        """Get embedding, labels, and difficulty."""
        doc = self.documents[idx]
        
        # Get embedding
        embedding = self.embeddings[idx]
        
        # Apply data augmentation if specified
        if self.transform and self.split == 'train':
            embedding = self.transform(embedding)
        
        # Get labels
        labels = torch.tensor([
            doc['labels']['fundamental'],
            doc['labels']['procedural'],
            doc['labels']['analytical'],
            doc['labels']['applicative'],
            doc['labels']['creative']
        ], dtype=torch.float32)
        
        # Apply label smoothing if specified
        if self.config.label_smoothing > 0 and self.split == 'train':
            eps = self.config.label_smoothing
            labels = (1 - eps) * labels + eps / labels.size(0)
        
        # Get difficulty
        difficulty = torch.tensor([doc['difficulty']], dtype=torch.float32).squeeze()
        
        # Apply mixup if specified
        if self.config.mixup_alpha > 0 and self.split == 'train' and random.random() < 0.5:
            mixup_idx = random.randint(0, len(self) - 1)
            lam = np.random.beta(self.config.mixup_alpha, self.config.mixup_alpha)
            
            mixup_embedding = self.embeddings[mixup_idx]
            mixup_labels = torch.tensor([
                self.documents[mixup_idx]['labels']['fundamental'],
                self.documents[mixup_idx]['labels']['procedural'],
                self.documents[mixup_idx]['labels']['analytical'],
                self.documents[mixup_idx]['labels']['applicative'],
                self.documents[mixup_idx]['labels']['creative']
            ], dtype=torch.float32)
            mixup_difficulty = torch.tensor(
                [self.documents[mixup_idx]['difficulty']], 
                dtype=torch.float32
            ).squeeze()
            
            embedding = lam * embedding + (1 - lam) * mixup_embedding
            labels = lam * labels + (1 - lam) * mixup_labels
            difficulty = lam * difficulty + (1 - lam) * mixup_difficulty
        
        return embedding, labels, difficulty, idx
    
    def get_difficulty_distribution(self) -> Dict[str, float]:
        """Get difficulty distribution statistics."""
        difficulties = [doc['difficulty'] for doc in self.documents]
        return {
            'min': min(difficulties),
            'max': max(difficulties),
            'mean': np.mean(difficulties),
            'std': np.std(difficulties),
            'median': np.median(difficulties)
        }
    
    def get_label_distribution(self) -> Dict[str, Dict[str, float]]:
        """Get label distribution statistics."""
        bands = ['fundamental', 'procedural', 'analytical', 'applicative', 'creative']
        distributions = {}
        
        for band in bands:
            values = [doc['labels'][band] for doc in self.documents]
            distributions[band] = {
                'min': min(values),
                'max': max(values),
                'mean': np.mean(values),
                'std': np.std(values)
            }
        
        return distributions


class DataAugmentation:
    """Data augmentation techniques for educational embeddings."""
    
    @staticmethod
    def random_noise(embedding: torch.Tensor, noise_level: float = 0.01) -> torch.Tensor:
        """Add random Gaussian noise."""
        if noise_level <= 0:
            return embedding
        
        noise = torch.randn_like(embedding) * noise_level
        return embedding + noise
    
    @staticmethod
    def dropout(embedding: torch.Tensor, dropout_rate: float = 0.1) -> torch.Tensor:
        """Random dropout of embedding dimensions."""
        if dropout_rate <= 0:
            return embedding
        
        mask = torch.rand_like(embedding) > dropout_rate
        return embedding * mask.float()
    
    @staticmethod
    def mixup(embedding1: torch.Tensor, embedding2: torch.Tensor, alpha: float = 0.2) -> torch.Tensor:
        """Mix two embeddings."""
        lam = np.random.beta(alpha, alpha)
        return lam * embedding1 + (1 - lam) * embedding2
    
    @staticmethod
    def random_scaling(embedding: torch.Tensor, scale_range: Tuple[float, float] = (0.9, 1.1)) -> torch.Tensor:
        """Random scaling of embedding."""
        scale = random.uniform(*scale_range)
        return embedding * scale


# ============================================================================
# Enhanced Loss Functions
# ============================================================================

class AdvancedResonanceLoss(nn.Module):
    """
    Enhanced loss function with multiple components for robust training.
    
    Components:
    1. KL Divergence for distribution matching
    2. Manifold energy constraint (mHC)
    3. Difficulty prediction MSE
    4. Label correlation penalty
    5. Frequency band regularization
    6. Orthogonality constraint
    """
    
    def __init__(
        self,
        config: TrainingConfig,
        band_ranges: Optional[Dict[str, Tuple[int, int]]] = None
    ):
        super().__init__()
        self.config = config
        
        # Default band ranges if not provided
        if band_ranges is None:
            self.band_ranges = {
                EducationalBand.FUNDAMENTAL: (0, int(0.1875 * config.num_frequency_bands)),
                EducationalBand.PROCEDURAL: (int(0.1875 * config.num_frequency_bands), int(0.4375 * config.num_frequency_bands)),
                EducationalBand.ANALYTICAL: (int(0.4375 * config.num_frequency_bands), int(0.6875 * config.num_frequency_bands)),
                EducationalBand.APPLICATIVE: (int(0.6875 * config.num_frequency_bands), int(0.875 * config.num_frequency_bands)),
                EducationalBand.CREATIVE: (int(0.875 * config.num_frequency_bands), config.num_frequency_bands)
            }
        else:
            self.band_ranges = band_ranges
        
        # Loss components
        self.kl_div = nn.KLDivLoss(reduction='batchmean')
        self.mse = nn.MSELoss()
        self.cos_sim = nn.CosineSimilarity(dim=0)
        
        # Difficulty weights (based on educational theory)
        self.difficulty_weights = torch.tensor([0.2, 0.4, 0.7, 0.6, 0.9])
    
    def manifold_energy_constraint(self, frequencies: torch.Tensor) -> torch.Tensor:
        """
        mHC-inspired manifold constraint.
        Ensures frequencies lie on a smooth energy manifold.
        """
        # Clamp frequencies to prevent extreme values
        frequencies = torch.clamp(frequencies, 0, 10.0)
        
        # Total energy per sample
        energy_per_sample = torch.sum(frequencies, dim=1)
        
        # Energy should follow a smooth distribution
        # Penalize deviations from expected energy profile
        expected_energy = torch.ones_like(energy_per_sample)
        
        # L2 penalty with small epsilon
        energy_loss = torch.mean((energy_per_sample - expected_energy) ** 2 + 1e-8)
        
        # Smoothness constraint: neighboring bands should have similar energies
        if frequencies.size(1) > 1:
            smoothness_loss = torch.mean((frequencies[:, 1:] - frequencies[:, :-1]) ** 2)
            energy_loss += 0.1 * smoothness_loss
        
        return energy_loss
    
    def contradiction_penalty(self, predicted_labels: torch.Tensor) -> torch.Tensor:
        """
        Penalty for 'Impossible' or 'Contradictory' label combinations.
        Example: High Fundamental + High Creative is very unlikely for the same paragraph.
        This is MUCH more numerically stable than calculating correlations.
        """
        # Contradiction Matrix (higher values = more impossible)
        # 0: Fundamental, 1: Procedural, 2: Analytical, 3: Applicative, 4: Creative
        # Fundamental and Creative (indices 0 and 4) are highly contradictory
        penalty_matrix = torch.tensor([
            [0.0, 0.1, 0.3, 0.2, 0.8],  # Fundamental
            [0.1, 0.0, 0.2, 0.1, 0.4],  # Procedural
            [0.3, 0.2, 0.0, 0.2, 0.2],  # Analytical
            [0.2, 0.1, 0.2, 0.0, 0.3],  # Applicative
            [0.8, 0.4, 0.2, 0.3, 0.0]   # Creative
        ], device=predicted_labels.device)
        
        # Compute pair-wise activation cross-product scaled by penalty matrix
        # (batch, 5, 1) * (batch, 1, 5) -> (batch, 5, 5)
        activations = predicted_labels.unsqueeze(2) @ predicted_labels.unsqueeze(1)
        
        # Weighted sum of contradictions
        contradiction = torch.sum(activations * penalty_matrix.unsqueeze(0)) / predicted_labels.size(0)
        
        return contradiction
    
    def frequency_band_regularization(self, frequencies: torch.Tensor) -> torch.Tensor:
        """
        Regularize frequency bands to prevent collapse or explosion.
        """
        # Prevent vanishing bands
        min_activation = torch.mean(torch.min(frequencies, dim=1)[0] ** 2)
        
        # Prevent exploding bands
        max_activation = torch.mean(torch.max(frequencies, dim=1)[0] ** 2)
        
        # Encourage diversity across bands with stabilization
        var_per_band = torch.var(frequencies, dim=0, unbiased=False)
        std_per_band = torch.sqrt(var_per_band + 1e-8)
        diversity_loss = -torch.mean(std_per_band)  # Negative because we want high diversity
        
        return 0.1 * min_activation + 0.1 * max_activation + 0.01 * diversity_loss
    
    def forward(
        self,
        frequencies: torch.Tensor,
        target_labels: torch.Tensor,
        predicted_difficulty: torch.Tensor,
        true_difficulty: torch.Tensor
    ) -> Tuple[torch.Tensor, Dict[str, float]]:
        """
        Compute total loss with all components.
        
        Args:
            frequencies: (batch, num_bands) - Raw frequency outputs
            target_labels: (batch, 5) - Target distribution over 5 cognitive bands
            predicted_difficulty: (batch,) - Predicted difficulty
            true_difficulty: (batch,) - Ground truth difficulty
            
        Returns:
            total_loss: Scalar tensor
            loss_dict: Dictionary with individual loss components
        """
        batch_size = frequencies.size(0)
        
        # 1. Aggregate frequencies to match 5 cognitive bands
        aggregated = torch.zeros(batch_size, 5, device=frequencies.device)
        
        for i, (band_name, (start, end)) in enumerate(self.band_ranges.items()):
            # Use mean instead of sum to remain scale-invariant across band widths
            aggregated[:, i] = torch.mean(frequencies[:, start:end], dim=1)
        
        # Normalize to distribution using numerically stable log_softmax
        # LogSoftmax is much more stable than log(softmax)
        log_aggregated = torch.log_softmax(aggregated, dim=1)
        
        # 2. KL divergence for distribution matching
        # Set reduction='batchmean' as per PyTorch docs for KLDivLoss
        kl_loss = nn.KLDivLoss(reduction='batchmean')(
            log_aggregated,
            target_labels
        )
        
        # Guard against potential NaNs in KL divergence if something still goes wrong
        if torch.isnan(kl_loss):
            kl_loss = torch.tensor(0.0, device=frequencies.device, requires_grad=True)
        
        # 3. Manifold constraint
        manifold_loss = self.manifold_energy_constraint(frequencies)
        
        # 4. Difficulty prediction
        difficulty_loss = self.mse(predicted_difficulty, true_difficulty)
        
        # 5. Contradiction penalty (Replaced unstable correlation)
        contradiction_loss = self.contradiction_penalty(aggregated)
        
        # 6. Frequency band regularization
        regularization_loss = self.frequency_band_regularization(frequencies)
        
        # 7. Total loss with weights
        total_loss = (
            self.config.kl_weight * kl_loss +
            self.config.manifold_weight * manifold_loss +
            self.config.difficulty_weight * difficulty_loss +
            0.5 * contradiction_loss +  # Adjusted weight for stability
            self.config.regularization_weight * regularization_loss
        )
        
        # Compose loss dictionary
        loss_dict = {
            'total': total_loss.item(),
            'kl': kl_loss.item(),
            'manifold': manifold_loss.item(),
            'difficulty': difficulty_loss.item(),
            'contradiction': contradiction_loss.item(),
            'regularization': regularization_loss.item()
        }
        
        return total_loss, loss_dict
    
    def compute_metrics(
        self,
        frequencies: torch.Tensor,
        target_labels: torch.Tensor,
        predicted_difficulty: torch.Tensor,
        true_difficulty: torch.Tensor
    ) -> Dict[str, float]:
        """Compute evaluation metrics."""
        with torch.no_grad():
            # Aggregate frequencies
            aggregated = torch.zeros(frequencies.size(0), 5, device=frequencies.device)
            for i, (band_name, (start, end)) in enumerate(self.band_ranges.items()):
                aggregated[:, i] = torch.mean(frequencies[:, start:end], dim=1)
            aggregated = torch.softmax(aggregated, dim=1)
            
            # Compute metrics
            metrics = {}
            
            # KL divergence
            kl_div = nn.KLDivLoss(reduction='batchmean')(
                torch.log(aggregated + 1e-8),
                target_labels
            ).item()
            metrics['kl_div'] = kl_div
            
            # Label accuracy (top-1)
            _, pred_indices = torch.max(aggregated, dim=1)
            _, target_indices = torch.max(target_labels, dim=1)
            accuracy = (pred_indices == target_indices).float().mean().item()
            metrics['accuracy'] = accuracy
            
            # Mean Absolute Error for labels
            mae_labels = torch.mean(torch.abs(aggregated - target_labels)).item()
            metrics['mae_labels'] = mae_labels
            
            # Difficulty MAE and RMSE
            diff_mae = torch.mean(torch.abs(predicted_difficulty - true_difficulty)).item()
            diff_rmse = torch.sqrt(torch.mean((predicted_difficulty - true_difficulty) ** 2)).item()
            metrics['difficulty_mae'] = diff_mae
            metrics['difficulty_rmse'] = diff_rmse
            
            # Pearson correlation for difficulty
            if len(predicted_difficulty) > 1:
                diff_corr = torch.corrcoef(
                    torch.stack([predicted_difficulty, true_difficulty])
                )[0, 1].item()
                metrics['difficulty_correlation'] = diff_corr
            
            # Per-band metrics
            for i, band_name in enumerate(self.band_ranges.keys()):
                band_mae = torch.mean(torch.abs(aggregated[:, i] - target_labels[:, i])).item()
                metrics[f'{band_name}_mae'] = band_mae
            
            # Energy statistics
            energy_per_sample = torch.sum(frequencies, dim=1)
            metrics['energy_mean'] = torch.mean(energy_per_sample).item()
            metrics['energy_std'] = torch.std(energy_per_sample).item()
            
            # Sparsity measure
            sparsity = torch.mean((frequencies > 0.01).float()).item()
            metrics['sparsity'] = sparsity
            
            return metrics


# ============================================================================
# Optimizers and Schedulers
# ============================================================================

def create_optimizer(model: nn.Module, config: TrainingConfig) -> optim.Optimizer:
    """Create optimizer with parameter grouping."""
    # Separate parameters for different learning rates
    param_groups = []
    
    # Main model parameters
    param_groups.append({
        'params': model.parameters(),
        'lr': config.learning_rate,
        'weight_decay': config.weight_decay
    })
    
    # Choose optimizer
    if config.optimizer.lower() == 'adam':
        optimizer = optim.Adam(param_groups)
    elif config.optimizer.lower() == 'adamw':
        optimizer = optim.AdamW(param_groups)
    elif config.optimizer.lower() == 'sgd':
        optimizer = optim.SGD(param_groups, momentum=0.9)
    elif config.optimizer.lower() == 'rmsprop':
        optimizer = optim.RMSprop(param_groups)
    else:
        raise ValueError(f"Unknown optimizer: {config.optimizer}")
    
    return optimizer


def create_scheduler(optimizer: optim.Optimizer, config: TrainingConfig, 
                     total_steps: int) -> optim.lr_scheduler._LRScheduler:
    """Create learning rate scheduler."""
    if config.scheduler.lower() == 'cosine':
        scheduler = optim.lr_scheduler.CosineAnnealingLR(
            optimizer,
            T_max=config.num_epochs,
            eta_min=config.min_lr
        )
    elif config.scheduler.lower() == 'step':
        scheduler = optim.lr_scheduler.StepLR(
            optimizer,
            step_size=config.num_epochs // 3,
            gamma=0.1
        )
    elif config.scheduler.lower() == 'plateau':
        scheduler = optim.lr_scheduler.ReduceLROnPlateau(
            optimizer,
            mode='min',
            factor=0.5,
            patience=5,
            min_lr=config.min_lr
        )
    elif config.scheduler.lower() == 'exponential':
        scheduler = optim.lr_scheduler.ExponentialLR(
            optimizer,
            gamma=0.95
        )
    elif config.scheduler.lower() == 'onecycle':
        scheduler = optim.lr_scheduler.OneCycleLR(
            optimizer,
            max_lr=config.learning_rate,
            total_steps=total_steps,
            pct_start=config.warmup_epochs / config.num_epochs
        )
    else:
        raise ValueError(f"Unknown scheduler: {config.scheduler}")
    
    return scheduler


def create_warmup_scheduler(
    optimizer: optim.Optimizer,
    warmup_steps: int,
    initial_lr: float,
    target_lr: float
) -> Callable:
    """Create warmup scheduler function."""
    def warmup_lr_scheduler(step: int) -> float:
        if step < warmup_steps:
            return initial_lr + (target_lr - initial_lr) * (step / warmup_steps)
        return target_lr
    
    return warmup_lr_scheduler


# ============================================================================
# Training Utilities
# ============================================================================

class GradientAccumulator:
    """Utility for gradient accumulation."""
    
    def __init__(self, accumulation_steps: int = 1):
        self.accumulation_steps = accumulation_steps
        self.step_count = 0
    
    def should_step(self) -> bool:
        """Check if it's time to perform optimizer step."""
        self.step_count += 1
        return self.step_count % self.accumulation_steps == 0
    
    def reset(self):
        """Reset step counter."""
        self.step_count = 0


class EarlyStopping:
    """Early stopping utility."""
    
    def __init__(self, patience: int = 10, min_delta: float = 1e-4, mode: str = 'min'):
        self.patience = patience
        self.min_delta = min_delta
        self.mode = mode
        self.counter = 0
        self.best_score = None
        self.early_stop = False
        
        if mode == 'min':
            self.compare = lambda a, b: a < b - min_delta
        else:  # mode == 'max'
            self.compare = lambda a, b: a > b + min_delta
    
    def __call__(self, score: float) -> bool:
        """Check if training should stop early."""
        if self.best_score is None:
            self.best_score = score
            return False
        
        if self.compare(score, self.best_score):
            self.best_score = score
            self.counter = 0
            return False
        else:
            self.counter += 1
            if self.counter >= self.patience:
                self.early_stop = True
            return self.early_stop
    
    def reset(self):
        """Reset early stopping state."""
        self.counter = 0
        self.best_score = None
        self.early_stop = False


class CheckpointManager:
    """Manage model checkpoints."""
    
    def __init__(self, checkpoint_dir: Path, save_best_only: bool = True):
        self.checkpoint_dir = checkpoint_dir
        self.save_best_only = save_best_only
        self.best_metric = float('inf')
        self.checkpoint_dir.mkdir(parents=True, exist_ok=True)
    
    def save_checkpoint(
        self,
        epoch: int,
        model: nn.Module,
        optimizer: optim.Optimizer,
        scheduler: Optional[optim.lr_scheduler._LRScheduler],
        metrics: Dict[str, float],
        config: TrainingConfig,
        metadata: ExperimentMetadata,
        is_best: bool = False,
        filename: Optional[str] = None
    ) -> Path:
        """Save model checkpoint."""
        if filename is None:
            if is_best:
                filename = "best_model.pt"
            else:
                filename = f"checkpoint_epoch_{epoch:03d}.pt"
        
        checkpoint_path = self.checkpoint_dir / filename
        
        # Prepare checkpoint data
        checkpoint = {
            'epoch': epoch,
            'model_state_dict': model.state_dict(),
            'optimizer_state_dict': optimizer.state_dict(),
            'scheduler_state_dict': scheduler.state_dict() if scheduler else None,
            'metrics': metrics,
            'config': config.model_dump(),
            'metadata': metadata.model_dump(),
            'timestamp': datetime.now().isoformat()
        }
        
        # Save checkpoint
        torch.save(checkpoint, checkpoint_path)
        
        # Also save model in separate file for easy loading
        if is_best:
            model_path = self.checkpoint_dir / "model_final.pt"
            torch.save(model.state_dict(), model_path)
        
        return checkpoint_path
    
    def load_checkpoint(self, checkpoint_path: Path, device: torch.device) -> Dict:
        """Load model checkpoint."""
        checkpoint = torch.load(checkpoint_path, map_location=device)
        return checkpoint
    
    def get_latest_checkpoint(self) -> Optional[Path]:
        """Get the latest checkpoint file."""
        checkpoint_files = list(self.checkpoint_dir.glob("checkpoint_epoch_*.pt"))
        if not checkpoint_files:
            return None
        
        # Sort by epoch number
        checkpoint_files.sort(key=lambda x: int(x.stem.split('_')[-1]))
        return checkpoint_files[-1]


class TrainingMetrics:
    """Track and compute training metrics."""
    
    def __init__(self):
        self.metrics = defaultdict(list)
        self.current_epoch = 0
    
    def update(self, metric_dict: Dict[str, float]):
        """Update metrics for current batch/epoch."""
        for key, value in metric_dict.items():
            self.metrics[key].append(value)
    
    def compute_epoch_metrics(self) -> Dict[str, float]:
        """Compute average metrics for the current epoch."""
        epoch_metrics = {}
        for key, values in self.metrics.items():
            if values:  # Check if list is not empty
                epoch_metrics[key] = np.mean(values[-self.current_epoch:])
        
        self.current_epoch += 1
        return epoch_metrics
    
    def reset_epoch(self):
        """Reset metrics for new epoch."""
        self.current_epoch = 0
        for key in self.metrics:
            self.metrics[key] = []
    
    def get_history(self) -> Dict[str, List[float]]:
        """Get metric history."""
        return dict(self.metrics)


# ============================================================================
# Logger Classes
# ============================================================================

class TrainingLogger:
    """Comprehensive training logger with multiple backends."""
    
    def __init__(
        self,
        config: TrainingConfig,
        experiment_metadata: ExperimentMetadata,
        log_dir: Path
    ):
        self.config = config
        self.metadata = experiment_metadata
        self.log_dir = log_dir
        
        # TensorBoard
        self.tensorboard_writer = None
        if config.use_tensorboard:
            tb_dir = log_dir / "tensorboard"
            tb_dir.mkdir(parents=True, exist_ok=True)
            self.tensorboard_writer = SummaryWriter(str(tb_dir))
        
        # MLflow
        self.mlflow_run = None
        if config.use_mlflow and MLFLOW_AVAILABLE:
            mlflow.set_experiment(experiment_metadata.experiment_name)
            self.mlflow_run = mlflow.start_run(run_name=experiment_metadata.experiment_id)
            
            # Log config
            mlflow.log_params(config.model_dump())
            if experiment_metadata.description:
                mlflow.log_param("description", experiment_metadata.description)
        
        # Weights & Biases
        self.wandb_run = None
        if config.use_wandb and WANDB_AVAILABLE:
            wandb.init(
                project=config.wandb_project,
                entity=config.wandb_entity,
                name=experiment_metadata.experiment_id,
                config=config.model_dump(),
                notes=experiment_metadata.description
            )
            self.wandb_run = wandb
    
    def log_metrics(self, metrics: Dict[str, float], step: int, prefix: str = ""):
        """Log metrics to all enabled backends."""
        # Add prefix to metric names
        prefixed_metrics = {
            f"{prefix}_{k}" if prefix else k: v 
            for k, v in metrics.items()
        }
        
        # TensorBoard
        if self.tensorboard_writer:
            for key, value in prefixed_metrics.items():
                self.tensorboard_writer.add_scalar(key, value, step)
        
        # MLflow
        if self.mlflow_run:
            mlflow.log_metrics(prefixed_metrics, step=step)
        
        # Weights & Biases
        if self.wandb_run:
            self.wandb_run.log(prefixed_metrics, step=step)
        
        # Update metadata
        for key, value in metrics.items():
            full_key = f"{prefix}_{key}" if prefix else key
            self.metadata.add_metric(full_key, value, step)
    
    def log_model(self, model: nn.Module, artifact_path: str):
        """Log model artifact."""
        model_path = self.log_dir / artifact_path
        
        # Save model
        torch.save(model.state_dict(), model_path)
        
        # Log to MLflow
        if self.mlflow_run:
            mlflow.log_artifact(str(model_path))
        
        # Log to W&B
        if self.wandb_run:
            self.wandb_run.save(str(model_path))
    
    def log_config(self):
        """Log configuration."""
        config_path = self.log_dir / "config.json"
        with open(config_path, 'w') as f:
            json.dump(self.config.model_dump(), f, indent=2)
        
        # Log to backends
        if self.mlflow_run:
            mlflow.log_artifact(str(config_path))
        if self.wandb_run:
            self.wandb_run.save(str(config_path))
    
    def log_histogram(self, name: str, values: torch.Tensor, step: int):
        """Log histogram of values."""
        if self.tensorboard_writer:
            self.tensorboard_writer.add_histogram(name, values, step)
        
        if self.wandb_run:
            self.wandb_run.log({name: wandb.Histogram(values.cpu().numpy())}, step=step)
    
    def close(self):
        """Close all loggers."""
        if self.tensorboard_writer:
            self.tensorboard_writer.close()
        
        if self.mlflow_run:
            mlflow.end_run()
        
        if self.wandb_run:
            self.wandb_run.finish()


# ============================================================================
# Main Trainer Class
# ============================================================================

class EducationalFrequencyTrainer:
    """Main training class for Educational Frequency Analyzer."""
    
    def __init__(self, config: TrainingConfig):
        self.config = config
        self.device = self._setup_device()
        self.experiment_metadata = None
        self.logger = None
        self.checkpoint_manager = None
        self.early_stopping = None
        self.scaler = None
        self.model = None
        self.encoder = None
        self.train_dataset = None
        self.val_dataset = None
        self.train_loader = None
        self.val_loader = None
        self.optimizer = None
        self.scheduler = None
        self.criterion = None
        self.gradient_accumulator = None
        self.calibration_pipeline = None
        
        # Set random seeds for reproducibility
        self._set_seeds()
    
    def _setup_device(self) -> torch.device:
        """Setup device for training."""
        if self.config.device == 'cuda' and torch.cuda.is_available():
            device = torch.device('cuda')
            logger.info(f"Using CUDA device: {torch.cuda.get_device_name(0)}")
            logger.info(f"CUDA device count: {torch.cuda.device_count()}")
        elif self.config.device == 'mps' and hasattr(torch.backends, 'mps') and torch.backends.mps.is_available():
            device = torch.device('mps')
            logger.info("Using MPS device")
        else:
            device = torch.device('cpu')
            logger.info("Using CPU device")
        
        return device
    
    def _set_seeds(self):
        """Set random seeds for reproducibility."""
        random.seed(self.config.seed)
        np.random.seed(self.config.seed)
        torch.manual_seed(self.config.seed)
        
        if self.device.type == 'cuda':
            torch.cuda.manual_seed(self.config.seed)
            torch.cuda.manual_seed_all(self.config.seed)
            torch.backends.cudnn.deterministic = True
            torch.backends.cudnn.benchmark = False
        
        logger.info(f"Set random seed: {self.config.seed}")
    
    def setup_experiment(self):
        """Setup experiment metadata and logging."""
        # Create experiment metadata
        self.experiment_metadata = ExperimentMetadata(
            experiment_name="educational_frequency_analyzer",
            description="Training Educational Frequency Analyzer with mHC stabilization",
            config=self.config
        )
        
        # Create directories
        experiment_dir = Path(self.config.output_dir) / self.experiment_metadata.experiment_id
        experiment_dir.mkdir(parents=True, exist_ok=True)
        
        checkpoint_dir = Path(self.config.checkpoint_dir) / self.experiment_metadata.experiment_id
        log_dir = Path(self.config.log_dir) / self.experiment_metadata.experiment_id
        
        # Setup logger
        self.logger = TrainingLogger(self.config, self.experiment_metadata, log_dir)
        
        # Setup checkpoint manager
        self.checkpoint_manager = CheckpointManager(
            checkpoint_dir, 
            self.config.save_best_only
        )
        
        # Setup early stopping
        self.early_stopping = EarlyStopping(
            patience=self.config.early_stopping_patience,
            mode='min'
        )
        
        # Setup gradient scaler for mixed precision
        if self.config.use_amp:
            self.scaler = GradScaler()
        
        # Setup gradient accumulator
        self.gradient_accumulator = GradientAccumulator(
            self.config.gradient_accumulation
        )
        
        # Setup calibration pipeline
        self.calibration_pipeline = CalibrationPipeline(
            self.config.calibration,
            device=self.device
        )
        
        logger.info(f"Experiment ID: {self.experiment_metadata.experiment_id}")
        logger.info(f"Experiment directory: {experiment_dir}")
    
    def setup_data(self):
        """Setup datasets and data loaders."""
        logger.info("Setting up data...")
        
        # Load pre-trained encoder
        logger.info("Loading pre-trained encoder...")
        self.encoder = ResonanceEncoder(device='cpu')  # Keep on CPU for embedding
        self.encoder.eval()
        
        # Create dataset
        logger.info(f"Loading dataset from {self.config.data_path}...")
        full_dataset = EducationalDocumentDataset(
            data_path=self.config.data_path,
            encoder=self.encoder,
            config=self.config,
            split='train'
        )
        
        # Split into train and validation
        val_size = int(len(full_dataset) * self.config.validation_split)
        train_size = len(full_dataset) - val_size
        
        self.train_dataset, self.val_dataset = random_split(
            full_dataset,
            [train_size, val_size],
            generator=torch.Generator().manual_seed(self.config.seed)
        )
        
        # Apply curriculum learning to training dataset
        if self.config.curriculum_learning:
            self._apply_curriculum_to_subset(self.train_dataset)
        
        # Create data loaders
        self.train_loader = DataLoader(
            self.train_dataset,
            batch_size=self.config.batch_size,
            shuffle=not self.config.curriculum_learning,  # Don't shuffle if using curriculum
            num_workers=self.config.num_workers,
            pin_memory=self.device.type == 'cuda',
            drop_last=True
        )
        
        self.val_loader = DataLoader(
            self.val_dataset,
            batch_size=self.config.batch_size,
            shuffle=False,
            num_workers=self.config.num_workers,
            pin_memory=self.device.type == 'cuda'
        )
        
        # Log dataset statistics
        logger.info(f"Training samples: {len(self.train_dataset)}")
        logger.info(f"Validation samples: {len(self.val_dataset)}")
        
        # Get dataset statistics
        train_stats = self._get_dataset_statistics(self.train_dataset)
        val_stats = self._get_dataset_statistics(self.val_dataset)
        
        logger.info("Dataset statistics:")
        logger.info(f"  Train difficulty: {train_stats['difficulty']['mean']:.2f} ± {train_stats['difficulty']['std']:.2f}")
        logger.info(f"  Val difficulty: {val_stats['difficulty']['mean']:.2f} ± {val_stats['difficulty']['std']:.2f}")
    
    def _apply_curriculum_to_subset(self, subset):
        """Apply curriculum learning to dataset subset."""
        # Get difficulties
        difficulties = []
        for i in range(len(subset)):
            _, _, difficulty, _ = subset[i]
            difficulties.append(difficulty.item())
        
        # Sort indices by difficulty
        sorted_indices = np.argsort(difficulties)
        
        # Reorder subset (this is a bit hacky but works)
        subset.indices = [subset.indices[i] for i in sorted_indices]
        
        # Split into curriculum stages
        stage_size = len(subset) // self.config.curriculum_stages
        logger.info(f"Curriculum learning: {self.config.curriculum_stages} stages, ~{stage_size} samples per stage")
    
    def _get_dataset_statistics(self, dataset) -> Dict:
        """Get statistics for a dataset."""
        difficulties = []
        label_sums = np.zeros(5)
        
        for i in range(min(1000, len(dataset))):  # Sample for efficiency
            _, labels, difficulty, _ = dataset[i]
            difficulties.append(difficulty.item())
            label_sums += labels.numpy()
        
        return {
            'difficulty': {
                'mean': np.mean(difficulties),
                'std': np.std(difficulties),
                'min': np.min(difficulties),
                'max': np.max(difficulties)
            },
            'label_means': (label_sums / min(1000, len(dataset))).tolist()
        }
    
    def setup_model(self):
        """Setup model, optimizer, criterion, and scheduler."""
        logger.info("Setting up model...")
        
        # Create model
        self.model = EducationalFrequencyAnalyzer(
            input_dim=self.config.input_dim,
            num_frequency_bands=self.config.num_frequency_bands,
            hidden_dim=self.config.hidden_dim,
            num_layers=self.config.num_layers,
            dropout=self.config.dropout
        ).to(self.device)
        
        # Log model architecture
        logger.info(f"Model architecture: {self.model}")
        total_params = sum(p.numel() for p in self.model.parameters())
        trainable_params = sum(p.numel() for p in self.model.parameters() if p.requires_grad)
        logger.info(f"Total parameters: {total_params:,}")
        logger.info(f"Trainable parameters: {trainable_params:,}")
        
        # Create optimizer
        self.optimizer = create_optimizer(self.model, self.config)
        
        # Create scheduler
        total_steps = len(self.train_loader) * self.config.num_epochs
        self.scheduler = create_scheduler(self.optimizer, self.config, total_steps)
        
        # Create criterion
        self.criterion = AdvancedResonanceLoss(self.config)
        
        # Load checkpoint if exists
        latest_checkpoint = self.checkpoint_manager.get_latest_checkpoint()
        if latest_checkpoint:
            logger.info(f"Loading checkpoint: {latest_checkpoint}")
            checkpoint = self.checkpoint_manager.load_checkpoint(latest_checkpoint, self.device)
            
            # Load model state
            self.model.load_state_dict(checkpoint['model_state_dict'])
            
            # Load optimizer state
            self.optimizer.load_state_dict(checkpoint['optimizer_state_dict'])
            
            # Load scheduler state
            if self.scheduler and checkpoint['scheduler_state_dict']:
                self.scheduler.load_state_dict(checkpoint['scheduler_state_dict'])
            
            # Load metadata
            self.experiment_metadata = ExperimentMetadata(**checkpoint['metadata'])
            
            start_epoch = checkpoint['epoch'] + 1
            logger.info(f"Resuming from epoch {start_epoch}")
        else:
            start_epoch = 0
        
        return start_epoch
    
    def train_epoch(self, epoch: int) -> Dict[str, float]:
        """Train for one epoch."""
        self.model.train()
        metrics = TrainingMetrics()
        
        # Progress bar
        pbar = tqdm(
            self.train_loader,
            desc=f"Epoch {epoch+1}/{self.config.num_epochs} [Train]",
            leave=False
        )
        
        for batch_idx, (embeddings, labels, difficulties, _) in enumerate(pbar):
            # Move data to device
            embeddings = embeddings.to(self.device, non_blocking=True)
            labels = labels.to(self.device, non_blocking=True)
            difficulties = difficulties.to(self.device, non_blocking=True)
            
            # Forward pass with mixed precision
            with autocast(enabled=self.config.use_amp):
                frequencies = self.model(embeddings)
                
                # Calculate predicted difficulty
                difficulty_weights = torch.tensor(
                    [0.2, 0.4, 0.7, 0.6, 0.9], 
                    device=self.device
                )
                
                # Aggregate frequencies to 5 bands for difficulty calculation
                band_ranges = [
                    (0, int(0.1875 * self.config.num_frequency_bands)),
                    (int(0.1875 * self.config.num_frequency_bands), int(0.4375 * self.config.num_frequency_bands)),
                    (int(0.4375 * self.config.num_frequency_bands), int(0.6875 * self.config.num_frequency_bands)),
                    (int(0.6875 * self.config.num_frequency_bands), int(0.875 * self.config.num_frequency_bands)),
                    (int(0.875 * self.config.num_frequency_bands), self.config.num_frequency_bands)
                ]
                
                aggregated = torch.zeros(embeddings.size(0), 5, device=self.device)
                for i, (start, end) in enumerate(band_ranges):
                    aggregated[:, i] = torch.sum(frequencies[:, start:end], dim=1)
                
                predicted_difficulty = torch.sum(aggregated * difficulty_weights, dim=1)
                
                # Compute loss
                loss, loss_dict = self.criterion(
                    frequencies, 
                    labels, 
                    predicted_difficulty, 
                    difficulties
                )
                
                # Check for NaNs with detailed diagnostics
                if torch.isnan(loss):
                    logger.error(f"NaN loss detected at Epoch {epoch+1}, Step {batch_idx}!")
                    
                    # Log breakdown of components
                    nan_components = []
                    for k, v in loss_dict.items():
                        if isinstance(v, float) and np.isnan(v):
                            nan_components.append(k)
                    
                    logger.error(f"  FAILED COMPONENTS: {', '.join(nan_components)}")
                    
                    # Log input tensor statistics
                    logger.debug(f"  Input Embeddings: mean={embeddings.mean().item():.4e}, std={embeddings.std().item():.4e}, min={embeddings.min().item():.4e}, max={embeddings.max().item():.4e}")
                    logger.debug(f"  Model Frequencies: mean={frequencies.mean().item():.4e}, std={frequencies.std().item():.4e}, min={frequencies.min().item():.4e}, max={frequencies.max().item():.4e}")
                    logger.debug(f"  Target Labels: mean={labels.mean().item():.4e}, sum={labels.sum().item():.4f}")
                    
                    # Recovery strategy
                    if self.config.gradient_accumulation > 1:
                        logger.warning("  Attempting to skip batch (zeroing gradient contribution)...")
                        loss = torch.tensor(0.0, device=self.device, requires_grad=True)
                    else:
                        raise ValueError(f"CRITICAL: NaN loss in {', '.join(nan_components)}. Training aborted.")

                # Scale loss for gradient accumulation
                loss = loss / self.config.gradient_accumulation
            
            # Backward pass
            if self.config.use_amp:
                self.scaler.scale(loss).backward()
            else:
                loss.backward()
            
            # Compute accuracy for training metrics
            with torch.no_grad():
                batch_metrics = self.criterion.compute_metrics(
                    frequencies, labels, predicted_difficulty, difficulties
                )
            
            # Update metrics
            batch_metrics.update(loss_dict)
            batch_metrics['learning_rate'] = self.optimizer.param_groups[0]['lr']
            metrics.update(batch_metrics)
            
            # Update progress bar with component breakdown for debugging
            pbar.set_postfix({
                'L': f"{loss_dict['total']:.2f}",
                'KL': f"{loss_dict.get('kl', 0):.2f}",
                'Dif': f"{loss_dict.get('difficulty', 0):.2f}",
                'acc': f"{batch_metrics.get('accuracy', 0):.3f}"
            })
            
            # Gradient accumulation step
            if self.gradient_accumulator.should_step():
                # Gradient clipping
                if self.config.gradient_clip > 0:
                    if self.config.use_amp:
                        self.scaler.unscale_(self.optimizer)
                    torch.nn.utils.clip_grad_norm_(
                        self.model.parameters(), 
                        self.config.gradient_clip
                    )
                
                # Optimizer step
                if self.config.use_amp:
                    self.scaler.step(self.optimizer)
                    self.scaler.update()
                else:
                    self.optimizer.step()
                
                # Scheduler step (if step-based)
                if isinstance(self.scheduler, optim.lr_scheduler.OneCycleLR):
                    self.scheduler.step()
                
                # Zero gradients
                self.optimizer.zero_grad()
        
        # Compute epoch metrics
        epoch_metrics = metrics.compute_epoch_metrics()
        
        # Log metrics
        self.logger.log_metrics(epoch_metrics, epoch, prefix='train')
        
        return epoch_metrics
    
    @torch.no_grad()
    def validate_epoch(self, epoch: int) -> Dict[str, float]:
        """Validate for one epoch."""
        self.model.eval()
        metrics = TrainingMetrics()
        
        # Progress bar
        pbar = tqdm(
            self.val_loader,
            desc=f"Epoch {epoch+1}/{self.config.num_epochs} [Val]",
            leave=False
        )
        
        all_frequencies = []
        all_labels = []
        all_difficulties = []
        all_predicted_difficulties = []
        
        # Calibration data collection
        val_logits_list = []
        val_labels_list = []
        
        for batch_idx, (embeddings, labels, difficulties, _) in enumerate(pbar):
            # Move data to device
            embeddings = embeddings.to(self.device, non_blocking=True)
            labels = labels.to(self.device, non_blocking=True)
            difficulties = difficulties.to(self.device, non_blocking=True)
            
            # Forward pass
            frequencies = self.model(embeddings)
            
            # Calculate predicted difficulty
            difficulty_weights = torch.tensor(
                [0.2, 0.4, 0.7, 0.6, 0.9], 
                device=self.device
            )
            
            # Aggregate frequencies to 5 bands for difficulty calculation
            band_ranges = [
                (0, int(0.1875 * self.config.num_frequency_bands)),
                (int(0.1875 * self.config.num_frequency_bands), int(0.4375 * self.config.num_frequency_bands)),
                (int(0.4375 * self.config.num_frequency_bands), int(0.6875 * self.config.num_frequency_bands)),
                (int(0.6875 * self.config.num_frequency_bands), int(0.875 * self.config.num_frequency_bands)),
                (int(0.875 * self.config.num_frequency_bands), self.config.num_frequency_bands)
            ]
            
            aggregated = torch.zeros(embeddings.size(0), 5, device=self.device)
            for i, (start, end) in enumerate(band_ranges):
                aggregated[:, i] = torch.mean(frequencies[:, start:end], dim=1)
            
            predicted_difficulty = torch.sum(aggregated * difficulty_weights, dim=1)
            
            # Compute loss and metrics
            loss, loss_dict = self.criterion(
                frequencies, 
                labels, 
                predicted_difficulty, 
                difficulties
            )
            
            # Compute additional metrics
            batch_metrics = self.criterion.compute_metrics(
                frequencies, labels, predicted_difficulty, difficulties
            )
            batch_metrics.update(loss_dict)
            
            # Update metrics
            metrics.update(batch_metrics)
            
            # Collect for overall metrics
            all_frequencies.append(frequencies.cpu())
            all_labels.append(labels.cpu())
            all_difficulties.append(difficulties.cpu())
            all_predicted_difficulties.append(predicted_difficulty.cpu())
            
            # Update progress bar with component breakdown for debugging
            pbar.set_postfix({
                'L': f"{loss_dict['total']:.2f}",
                'KL': f"{loss_dict['kl']:.2f}",
                'Dif': f"{loss_dict['difficulty']:.2f}",
                'Mani': f"{loss_dict['manifold']:.2f}",
                'acc': f"{batch_metrics.get('accuracy', 0):.3f}"
            })
            
            # Collect data for calibration (cognitive band energies)
            val_logits_list.append(aggregated.detach().cpu().numpy())
            # Convert label distribution to hard labels for standard calibrators
            val_labels_list.append(torch.argmax(labels, dim=1).detach().cpu().numpy())
        
        # Compute epoch metrics
        epoch_metrics = metrics.compute_epoch_metrics()
        
        # Compute overall statistics
        all_frequencies = torch.cat(all_frequencies, dim=0)
        all_labels = torch.cat(all_labels, dim=0)
        all_difficulties = torch.cat(all_difficulties, dim=0)
        all_predicted_difficulties = torch.cat(all_predicted_difficulties, dim=0)
        
        # Log histograms
        self.logger.log_histogram("val/frequencies", all_frequencies.flatten(), epoch)
        self.logger.log_histogram("val/difficulties", all_difficulties, epoch)
        self.logger.log_histogram("val/predicted_difficulties", all_predicted_difficulties, epoch)
        
        # Log metrics
        self.logger.log_metrics(epoch_metrics, epoch, prefix='val')
        
        # Store validation data in pipeline for final calibration
        if self.config.calibration.enabled:
            v_logits = np.concatenate(val_logits_list, axis=0)
            v_labels = np.concatenate(val_labels_list, axis=0)
            # Use only a subset to avoid memory explosion if validation is huge
            for i in range(len(v_logits)):
                self.calibration_pipeline.collect_validation_data(v_logits[i], int(v_labels[i]))
        
        return epoch_metrics
    
    def train(self):
        """Main training loop."""
        logger.info("=" * 80)
        logger.info("STARTING TRAINING")
        logger.info("=" * 80)
        
        # Setup experiment
        self.setup_experiment()
        
        # Setup data
        self.setup_data()
        
        # Setup model
        start_epoch = self.setup_model()
        
        # Training loop
        best_val_loss = float('inf')
        training_history = []
        
        for epoch in range(start_epoch, self.config.num_epochs):
            epoch_start_time = time.time()
            
            # Train
            train_metrics = self.train_epoch(epoch)
            
            # Validate
            val_metrics = self.validate_epoch(epoch)
            
            # Update scheduler (if epoch-based)
            if not isinstance(self.scheduler, optim.lr_scheduler.OneCycleLR):
                if isinstance(self.scheduler, optim.lr_scheduler.ReduceLROnPlateau):
                    self.scheduler.step(val_metrics['total'])
                else:
                    self.scheduler.step()
            
            # Detailed epoch logging
            logger.info(
                f"Epoch {epoch:03d}/{self.config.num_epochs} | "
                f"Train L: {train_metrics['total']:.4f} | "
                f"Val L: {val_metrics['total']:.4f} | "
                f"Val Acc: {val_metrics['accuracy']:.4f}"
            )
            
            # Check early stopping
            if self.early_stopping(val_metrics['total']):
                logger.info(f"Early stopping triggered at epoch {epoch+1}")
                break
            
            # Save checkpoint
            is_best = val_metrics['total'] < best_val_loss
            if is_best:
                best_val_loss = val_metrics['total']
                self.experiment_metadata.update_best_metric('val_loss', best_val_loss, 'min')
            
            if (epoch + 1) % self.config.checkpoint_frequency == 0 or is_best:
                self.checkpoint_manager.save_checkpoint(
                    epoch=epoch,
                    model=self.model,
                    optimizer=self.optimizer,
                    scheduler=self.scheduler,
                    metrics=val_metrics,
                    config=self.config,
                    metadata=self.experiment_metadata,
                    is_best=is_best
                )
            
            # Log epoch summary
            epoch_time = time.time() - epoch_start_time
            logger.info(
                f"Epoch {epoch+1:03d}/{self.config.num_epochs} | "
                f"Time: {epoch_time:.1f}s | "
                f"Train Loss: {train_metrics['total']:.4f} | "
                f"Val Loss: {val_metrics['total']:.4f} | "
                f"Val Acc: {val_metrics.get('accuracy', 0):.4f} | "
                f"LR: {self.optimizer.param_groups[0]['lr']:.2e}"
            )
            
            # Save training history
            training_history.append({
                'epoch': epoch,
                'train_metrics': train_metrics,
                'val_metrics': val_metrics,
                'learning_rate': self.optimizer.param_groups[0]['lr']
            })
        
        # Run final calibration fitting
        if self.config.calibration.enabled:
            logger.info("Fitting multi-method calibration suite...")
            try:
                cal_stats = self.calibration_pipeline.fit()
                # Log final stats
                logger.info(f"Final Calibration Stats: ECE={cal_stats.ece:.4f}, MCE={cal_stats.mce:.4f}, NLL={cal_stats.nll:.4f}")
                # Log to tracking backends
                self.logger.log_metrics({
                    'ece': cal_stats.ece,
                    'mce': cal_stats.mce,
                    'nll': cal_stats.nll,
                    'brier': cal_stats.brier
                }, self.config.num_epochs, prefix='final_calibration')
                
                # Save calibration parameters
                cal_path = Path(self.config.output_dir) / self.experiment_metadata.experiment_id / "calibration.json"
                self.calibration_pipeline.save(cal_path)
            except Exception as e:
                logger.warning(f"Failed to fit calibration: {e}")

        # Save final model and metadata
        self.save_final_model()
        
        # Log training summary
        self.log_training_summary(training_history)
        
        # Close logger
        self.logger.close()
        
        logger.info("=" * 80)
        logger.info("TRAINING COMPLETE")
        logger.info("=" * 80)
    
    def save_final_model(self):
        """Save final model and artifacts."""
        logger.info("Saving final model...")
        
        # Save model
        model_path = Path(self.config.output_dir) / self.experiment_metadata.experiment_id / "model_final.pt"
        torch.save(self.model.state_dict(), model_path)
        
        # Save metadata
        metadata_path = Path(self.config.output_dir) / self.experiment_metadata.experiment_id / "metadata.json"
        self.experiment_metadata.save(metadata_path)
        
        # Save training history
        history_path = Path(self.config.output_dir) / self.experiment_metadata.experiment_id / "training_history.pkl"
        with open(history_path, 'wb') as f:
            pickle.dump(self.experiment_metadata.metrics, f)
        
        # Log artifacts
        self.logger.log_model(self.model, "model_final.pt")
        
        logger.info(f"Model saved to: {model_path}")
        logger.info(f"Metadata saved to: {metadata_path}")
    
    def log_training_summary(self, training_history: List[Dict]):
        """Log training summary."""
        if not training_history:
            return
        
        # Extract metrics
        epochs = [h['epoch'] for h in training_history]
        train_losses = [h['train_metrics']['total'] for h in training_history]
        val_losses = [h['val_metrics']['total'] for h in training_history]
        val_accuracies = [h['val_metrics'].get('accuracy', 0) for h in training_history]
        learning_rates = [h['learning_rate'] for h in training_history]
        
        # Find best epoch
        best_idx = np.argmin(val_losses)
        best_epoch = epochs[best_idx]
        best_val_loss = val_losses[best_idx]
        best_val_acc = val_accuracies[best_idx]
        
        # Log summary
        logger.info("\n" + "=" * 80)
        logger.info("TRAINING SUMMARY")
        logger.info("=" * 80)
        logger.info(f"Total epochs trained: {len(training_history)}")
        logger.info(f"Best epoch: {best_epoch + 1}")
        logger.info(f"Best validation loss: {best_val_loss:.4f}")
        logger.info(f"Best validation accuracy: {best_val_acc:.4f}")
        logger.info(f"Final learning rate: {learning_rates[-1]:.2e}")
        logger.info(f"Experiment ID: {self.experiment_metadata.experiment_id}")
        logger.info("=" * 80)
        
        # Update metadata
        self.experiment_metadata.best_metrics.update({
            'best_epoch': best_epoch + 1,
            'best_val_loss': best_val_loss,
            'best_val_accuracy': best_val_acc
        })


# ============================================================================
# Distributed Training Functions
# ============================================================================

def ddp_setup(rank: int, world_size: int, backend: str = "nccl"):
    """Setup distributed training."""
    os.environ['MASTER_ADDR'] = 'localhost'
    os.environ['MASTER_PORT'] = '12355'
    init_process_group(backend=backend, rank=rank, world_size=world_size)
    torch.cuda.set_device(rank)

def ddp_cleanup():
    """Cleanup distributed training."""
    destroy_process_group()

def train_distributed(rank: int, world_size: int, config_dict: Dict):
    """Distributed training function."""
    ddp_setup(rank, world_size, config_dict.get('backend', 'nccl'))
    
    # Update config for distributed training
    config_dict['distributed'] = True
    config_dict['world_size'] = world_size
    config = TrainingConfig(**config_dict)
    
    # Create trainer
    trainer = EducationalFrequencyTrainer(config)
    trainer.setup_experiment()
    trainer.setup_data()
    trainer.setup_model()
    
    # Wrap model with DDP
    trainer.model = DDP(
        trainer.model,
        device_ids=[rank],
        output_device=rank
    )
    
    # Train
    trainer.train()
    
    # Cleanup
    ddp_cleanup()


# ============================================================================
# Hyperparameter Optimization with Optuna
# ============================================================================

class HyperparameterOptimizer:
    """Hyperparameter optimization using Optuna."""
    
    def __init__(self, config: TrainingConfig, n_trials: int = 50):
        self.config = config
        self.n_trials = n_trials
        self.study = None
        
        if not OPTUNA_AVAILABLE:
            raise ImportError("Optuna is not installed. Install with: pip install optuna")
    
    def objective(self, trial: Any) -> float:
        """Objective function for hyperparameter optimization."""
        # Suggest hyperparameters
        suggested_config = {
            'learning_rate': trial.suggest_float('learning_rate', 1e-5, 1e-3, log=True),
            'batch_size': trial.suggest_categorical('batch_size', [16, 32, 64, 128]),
            'hidden_dim': trial.suggest_categorical('hidden_dim', [256, 512, 768, 1024]),
            'num_layers': trial.suggest_int('num_layers', 2, 6),
            'dropout': trial.suggest_float('dropout', 0.0, 0.3),
            'weight_decay': trial.suggest_float('weight_decay', 1e-6, 1e-3, log=True),
            'kl_weight': trial.suggest_float('kl_weight', 0.5, 2.0),
            'manifold_weight': trial.suggest_float('manifold_weight', 0.05, 0.2),
            'difficulty_weight': trial.suggest_float('difficulty_weight', 0.3, 0.8)
        }
        
        # Update config
        updated_config = self.config.model_dump()
        updated_config.update(suggested_config)
        config = TrainingConfig(**updated_config)
        
        # Train with suggested hyperparameters
        trainer = EducationalFrequencyTrainer(config)
        trainer.setup_experiment()
        trainer.setup_data()
        trainer.setup_model()
        
        # Short training for hyperparameter search
        original_epochs = config.num_epochs
        config.num_epochs = min(20, original_epochs)  # Reduced for speed
        
        # Train and get best validation loss
        best_val_loss = float('inf')
        
        for epoch in range(config.num_epochs):
            # Train
            trainer.train_epoch(epoch)
            
            # Validate
            val_metrics = trainer.validate_epoch(epoch)
            
            # Update best loss
            if val_metrics['total'] < best_val_loss:
                best_val_loss = val_metrics['total']
            
            # Early stopping for hyperparameter search
            if epoch > 5 and val_metrics['total'] > best_val_loss * 1.2:
                break
        
        return best_val_loss
    
    def optimize(self) -> Any:
        """Run hyperparameter optimization."""
        logger.info(f"Starting hyperparameter optimization with {self.n_trials} trials...")
        
        # Create study
        self.study = optuna.create_study(
            direction='minimize',
            study_name='educational_frequency_optimization',
            storage=None,  # In-memory storage
            load_if_exists=True
        )
        
        # Run optimization
        self.study.optimize(self.objective, n_trials=self.n_trials)
        
        # Log results
        logger.info("\n" + "=" * 80)
        logger.info("HYPERPARAMETER OPTIMIZATION RESULTS")
        logger.info("=" * 80)
        logger.info(f"Best trial: {self.study.best_trial.number}")
        logger.info(f"Best value (validation loss): {self.study.best_trial.value:.4f}")
        logger.info("Best hyperparameters:")
        for key, value in self.study.best_trial.params.items():
            logger.info(f"  {key}: {value}")
        
        # Plot optimization history
        try:
            fig = optuna.visualization.plot_optimization_history(self.study)
            fig.write_html(str(Path(self.config.output_dir) / "optimization_history.html"))
        except:
            pass
        
        return self.study
    
    def get_best_config(self) -> TrainingConfig:
        """Get best configuration from optimization."""
        if not self.study:
            raise ValueError("Run optimize() first")
        
        best_params = self.study.best_trial.params
        updated_config = self.config.model_dump()
        updated_config.update(best_params)
        
        return TrainingConfig(**updated_config)


# ============================================================================
# Model Evaluation and Analysis
# ============================================================================

class ModelEvaluator:
    """Comprehensive model evaluation and analysis."""
    
    def __init__(self, model_path: Path, config_path: Path, device: torch.device):
        self.device = device
        
        # Load config
        with open(config_path, 'r') as f:
            config_dict = json.load(f)
        self.config = TrainingConfig(**config_dict)
        
        # Load model
        self.model = EducationalFrequencyAnalyzer(
            input_dim=self.config.input_dim,
            num_frequency_bands=self.config.num_frequency_bands,
            hidden_dim=self.config.hidden_dim,
            num_layers=self.config.num_layers,
            dropout=self.config.dropout
        ).to(device)
        
        self.model.load_state_dict(torch.load(model_path, map_location=device))
        self.model.eval()
        
        # Load encoder
        self.encoder = ResonanceEncoder(device='cpu')
        self.encoder.eval()
    
    def evaluate_on_dataset(self, data_path: Path) -> Dict[str, Any]:
        """Evaluate model on a dataset."""
        dataset = EducationalDocumentDataset(
            data_path=data_path,
            encoder=self.encoder,
            config=self.config,
            split='test'
        )
        
        dataloader = DataLoader(
            dataset,
            batch_size=self.config.batch_size,
            shuffle=False,
            num_workers=self.config.num_workers
        )
        
        criterion = AdvancedResonanceLoss(self.config)
        all_metrics = defaultdict(list)
        
        with torch.no_grad():
            for embeddings, labels, difficulties, _ in tqdm(dataloader, desc="Evaluating"):
                embeddings = embeddings.to(self.device)
                labels = labels.to(self.device)
                difficulties = difficulties.to(self.device)
                
                frequencies = self.model(embeddings)
                
                # Calculate predicted difficulty
                difficulty_weights = torch.tensor([0.2, 0.4, 0.7, 0.6, 0.9], device=self.device)
                band_ranges = [
                    (0, int(0.1875 * self.config.num_frequency_bands)),
                    (int(0.1875 * self.config.num_frequency_bands), int(0.4375 * self.config.num_frequency_bands)),
                    (int(0.4375 * self.config.num_frequency_bands), int(0.6875 * self.config.num_frequency_bands)),
                    (int(0.6875 * self.config.num_frequency_bands), int(0.875 * self.config.num_frequency_bands)),
                    (int(0.875 * self.config.num_frequency_bands), self.config.num_frequency_bands)
                ]
                
                aggregated = torch.zeros(embeddings.size(0), 5, device=self.device)
                for i, (start, end) in enumerate(band_ranges):
                    aggregated[:, i] = torch.sum(frequencies[:, start:end], dim=1)
                
                predicted_difficulty = torch.sum(aggregated * difficulty_weights, dim=1)
                
                # Compute metrics
                batch_metrics = criterion.compute_metrics(
                    frequencies, labels, predicted_difficulty, difficulties
                )
                
                for key, value in batch_metrics.items():
                    all_metrics[key].append(value)
        
        # Aggregate metrics
        aggregated_metrics = {
            key: np.mean(values) for key, values in all_metrics.items()
        }
        
        return aggregated_metrics
    
    def analyze_frequency_bands(self, num_samples: int = 100) -> Dict[str, Any]:
        """Analyze frequency band activations."""
        # Generate random embeddings
        random_embeddings = torch.randn(num_samples, self.config.input_dim).to(self.device)
        
        with torch.no_grad():
            frequencies = self.model(random_embeddings)
        
        # Analyze band activations
        band_analysis = {
            'mean_activations': frequencies.mean(dim=0).cpu().numpy(),
            'std_activations': frequencies.std(dim=0).cpu().numpy(),
            'sparsity': (frequencies > 0.01).float().mean(dim=0).cpu().numpy(),
            'correlation_matrix': torch.corrcoef(frequencies.T).cpu().numpy()
        }
        
        return band_analysis
    
    def generate_report(self, eval_metrics: Dict[str, Any], 
                       band_analysis: Dict[str, Any]) -> str:
        """Generate comprehensive evaluation report."""
        report = []
        report.append("=" * 80)
        report.append("MODEL EVALUATION REPORT")
        report.append("=" * 80)
        report.append("")
        
        report.append("1. PERFORMANCE METRICS")
        report.append("-" * 40)
        for key, value in eval_metrics.items():
            report.append(f"  {key:25s}: {value:.4f}")
        
        report.append("")
        report.append("2. FREQUENCY BAND ANALYSIS")
        report.append("-" * 40)
        
        mean_activations = band_analysis['mean_activations']
        std_activations = band_analysis['std_activations']
        
        report.append("  Top 10 most active bands:")
        top_indices = np.argsort(mean_activations)[-10:][::-1]
        for idx in top_indices:
            report.append(f"    Band {idx:3d}: mean={mean_activations[idx]:.4f}, std={std_activations[idx]:.4f}")
        
        report.append("")
        report.append("  Band sparsity statistics:")
        sparsity = band_analysis['sparsity']
        report.append(f"    Mean sparsity: {sparsity.mean():.4f}")
        report.append(f"    Min sparsity: {sparsity.min():.4f} (band {np.argmin(sparsity)})")
        report.append(f"    Max sparsity: {sparsity.max():.4f} (band {np.argmax(sparsity)})")
        
        report.append("")
        report.append("3. MODEL INFORMATION")
        report.append("-" * 40)
        report.append(f"  Input dimension: {self.config.input_dim}")
        report.append(f"  Frequency bands: {self.config.num_frequency_bands}")
        report.append(f"  Hidden dimension: {self.config.hidden_dim}")
        report.append(f"  Number of layers: {self.config.num_layers}")
        
        report.append("")
        report.append("=" * 80)
        
        return "\n".join(report)


# ============================================================================
# Command Line Interface
# ============================================================================

def main():
    """Main command line interface."""
    import argparse
    
    parser = argparse.ArgumentParser(
        description="Professional Training System for Educational Frequency Analyzer",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s train --data ./data/training.json --epochs 100 --batch-size 32
  %(prog)s train --config config.json --device cuda
  %(prog)s optimize --data ./data/training.json --trials 50
  %(prog)s evaluate --model ./checkpoints/model_final.pt --data ./data/test.json
        """
    )
    
    subparsers = parser.add_subparsers(dest='command', help='Command to execute')
    
    # Train command
    train_parser = subparsers.add_parser('train', help='Train the model')
    train_parser.add_argument('--data', type=str, required=True, help='Training data JSON')
    train_parser.add_argument('--config', type=str, help='Configuration JSON file')
    train_parser.add_argument('--epochs', type=int, default=100, help='Number of epochs')
    train_parser.add_argument('--batch-size', type=int, default=32, help='Batch size')
    train_parser.add_argument('--learning-rate', type=float, default=1e-4, help='Learning rate')
    train_parser.add_argument('--device', type=str, default='cuda', help='Device')
    train_parser.add_argument('--output', type=str, default='./training_output', help='Output directory')
    train_parser.add_argument('--distributed', action='store_true', help='Use distributed training')
    train_parser.add_argument('--world-size', type=int, default=2, help='Number of processes for DDP')
    
    # Optimize command
    optimize_parser = subparsers.add_parser('optimize', help='Optimize hyperparameters')
    optimize_parser.add_argument('--data', type=str, required=True, help='Training data JSON')
    optimize_parser.add_argument('--trials', type=int, default=50, help='Number of optimization trials')
    optimize_parser.add_argument('--config', type=str, help='Base configuration JSON file')
    
    # Evaluate command
    eval_parser = subparsers.add_parser('evaluate', help='Evaluate trained model')
    eval_parser.add_argument('--model', type=str, required=True, help='Model checkpoint path')
    eval_parser.add_argument('--data', type=str, required=True, help='Evaluation data JSON')
    eval_parser.add_argument('--config', type=str, required=True, help='Configuration JSON file')
    eval_parser.add_argument('--device', type=str, default='cuda', help='Device')
    
    args = parser.parse_args()
    
    try:
        if args.command == 'train':
            # Load configuration
            if args.config:
                with open(args.config, 'r') as f:
                    config_dict = json.load(f)
            else:
                config_dict = {}
            
            # Override with command line arguments
            overrides = {
                'data_path': args.data,
                'num_epochs': args.epochs,
                'batch_size': args.batch_size,
                'learning_rate': args.learning_rate,
                'device': args.device,
                'output_dir': args.output,
                'distributed': args.distributed,
                'world_size': args.world_size
            }
            
            config_dict.update({k: v for k, v in overrides.items() if v is not None})
            
            # Create config
            config = TrainingConfig(**config_dict)
            
            # Run distributed training if specified
            if args.distributed and args.world_size > 1:
                logger.info(f"Starting distributed training with {args.world_size} processes")
                config_dict['world_size'] = args.world_size
                mp.spawn(
                    train_distributed,
                    args=(args.world_size, config_dict),
                    nprocs=args.world_size,
                    join=True
                )
            else:
                # Run standard training
                trainer = EducationalFrequencyTrainer(config)
                trainer.train()
        
        elif args.command == 'optimize':
            # Load base configuration
            if args.config:
                with open(args.config, 'r') as f:
                    config_dict = json.load(f)
            else:
                config_dict = {}
            
            config_dict['data_path'] = args.data
            config = TrainingConfig(**config_dict)
            
            # Run optimization
            optimizer = HyperparameterOptimizer(config, args.trials)
            optimizer.optimize()
            
            # Save best configuration
            best_config = optimizer.get_best_config()
            best_config_path = Path(args.output) / "best_config.json"
            with open(best_config_path, 'w') as f:
                json.dump(best_config.model_dump(), f, indent=2)
            
            logger.info(f"Best configuration saved to: {best_config_path}")
        
        elif args.command == 'evaluate':
            # Evaluate model
            model_path = Path(args.model)
            config_path = Path(args.config)
            device = torch.device(args.device if torch.cuda.is_available() else 'cpu')
            
            evaluator = ModelEvaluator(model_path, config_path, device)
            
            # Run evaluation
            eval_metrics = evaluator.evaluate_on_dataset(Path(args.data))
            band_analysis = evaluator.analyze_frequency_bands()
            
            # Generate and print report
            report = evaluator.generate_report(eval_metrics, band_analysis)
            print(report)
            
            # Save report
            report_path = Path(args.data).parent / "evaluation_report.txt"
            with open(report_path, 'w') as f:
                f.write(report)
            
            logger.info(f"Evaluation report saved to: {report_path}")
        
        else:
            parser.print_help()
    
    except ValidationError as e:
        logger.error(f"Configuration error: {e}")
        sys.exit(1)
    
    except Exception as e:
        logger.error(f"Error: {e}", exc_info=True)
        sys.exit(1)


# ============================================================================
# Quick Start Function
# ============================================================================

def quick_train(
    data_path: str,
    output_dir: str = "./quick_training",
    epochs: int = 50,
    batch_size: int = 32,
    learning_rate: float = 1e-4,
    use_cuda: bool = True
) -> EducationalFrequencyTrainer:
    """
    Quick start function for training.
    
    Args:
        data_path: Path to training data JSON
        output_dir: Output directory
        epochs: Number of training epochs
        batch_size: Batch size
        learning_rate: Learning rate
        use_cuda: Whether to use CUDA if available
        
    Returns:
        Trainer object
    """
    # Create simple configuration
    config = TrainingConfig(
        data_path=data_path,
        output_dir=output_dir,
        num_epochs=epochs,
        batch_size=batch_size,
        learning_rate=learning_rate,
        device='cuda' if use_cuda and torch.cuda.is_available() else 'cpu',
        use_tensorboard=True,
        use_wandb=False,
        use_mlflow=False
    )
    
    # Create and run trainer
    trainer = EducationalFrequencyTrainer(config)
    trainer.train()
    
    return trainer


# ============================================================================
# Main Entry Point
# ============================================================================

if __name__ == "__main__":
    print("\n" + "=" * 80)
    print("PROFESSIONAL EDUCATIONAL FREQUENCY ANALYZER TRAINING SYSTEM")
    print("Version 2.0 - Production-Ready Training Pipeline")
    print("=" * 80)
    print()
    
    main()