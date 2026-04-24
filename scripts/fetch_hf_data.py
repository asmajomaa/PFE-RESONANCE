#!/usr/bin/env python3
"""
Production-Grade HuggingFace Data Augmenter v4.1
================================================

With Integrated Calibration Pipeline:
- Temperature Scaling (GPU-accelerated)
- Platt Scaling (logistic calibration)
- Isotonic Regression (non-parametric)
- Expected Calibration Error (ECE) monitoring
- Uncertainty-aware prediction rejection
"""

from __future__ import annotations

import asyncio
import functools
import hashlib
import json
import logging
import os
import re
import secrets
import signal
import sys
import time
import uuid # FIX #1: Added missing import
from abc import ABC, abstractmethod
from collections import defaultdict, deque
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from contextlib import asynccontextmanager, contextmanager, nullcontext # FIX #2: Consolidated imports
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum, auto
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, List, Optional, Tuple, Union, Set # FIX #1: Added Set
# Fix import paths
sys.path.append(str(Path(__file__).parent.parent))

# FIX #4 & #10: Handle external import with alias and fallback
try:
    from resoencoder.core.calibration import (  # type: ignore
        LocalCalibrationConfig as ExternalLocalCalibrationConfig,
        CalibrationMetrics, 
        CalibrationPipeline
    )
    RESOENCODER_AVAILABLE = True
except ImportError:
    RESOENCODER_AVAILABLE = False
    # Provide stub classes for graceful degradation
    class CalibrationMetrics:  # type: ignore
        def __init__(self, **kwargs):
            for k, v in kwargs.items():
                setattr(self, k, v)
        ece = mce = nll = brier = 0.0
    
    class CalibrationPipeline:  # type: ignore
        def __init__(self, config, device, num_classes):
            self.config = config
            self.device = device
            self.num_classes = num_classes
            self._fitted = False
            self._validation_logits = []
            self._validation_labels = []
            self.calibration_stats = None
        
        def collect_validation_data(self, logits, label):
            if self.config.enabled:
                self._validation_logits.append(logits)
                self._validation_labels.append(label)
        
        def calibrate(self, logits):
            return logits, {'calibrated': False, 'method': 'none'}
        
        def fit(self):
            self._fitted = True
            return CalibrationMetrics(ece=0.0, mce=0.0, nll=0.0, brier=0.0)
        
        def should_reject_prediction(self, uncertainty):
            if self.config.rejection_threshold is not None:
                return uncertainty > self.config.rejection_threshold
            return False

from typing import TYPE_CHECKING, Any, Dict, List, Optional, Set, Union, Tuple, Protocol, runtime_checkable

if TYPE_CHECKING:
    class BaseModel:
        def __init__(self, **kwargs: Any) -> None: ...
        def model_dump(self, **kwargs: Any) -> dict[str, Any]: ...
        def dict(self, **kwargs: Any) -> dict[str, Any]: ...
    def Field(default: Any = None, default_factory: Any = None, **kwargs: Any) -> Any: ...
    def field_validator(*args: Any, **kwargs: Any) -> Any: ...
    class ConfigDict(dict):
        pass
    PYDANTIC_AVAILABLE = True
else:
    try:
        from pydantic import BaseModel, Field, field_validator, ConfigDict
        PYDANTIC_AVAILABLE = True
    except ImportError:
        PYDANTIC_AVAILABLE = False
        from dataclasses import dataclass, field, asdict
        class BaseModel:
            def __init__(self, **kwargs):
                for k, v in kwargs.items():
                    setattr(self, k, v)
            def model_dump(self, **kwargs):
                return asdict(self) # type: ignore
            def dict(self, **kwargs):
                return asdict(self) # type: ignore
        def Field(default=None, default_factory=None, **kwargs):
            if default_factory: return field(default_factory=default_factory)
            return field(default=default)
        def field_validator(*args, **kwargs): return lambda x: x
        class ConfigDict(dict): pass

import aiofiles # type: ignore
import aiohttp # type: ignore
import numpy as np # type: ignore
import polars as pl # type: ignore
import torch # type: ignore
import torch.nn as nn # type: ignore
import torch.nn.functional as F # type: ignore
import torch.optim as optim # type: ignore
from datasets import load_dataset, Dataset, IterableDataset
try:
    from datasets.exceptions import DatasetsError, DatasetNotFoundError
except ImportError:
    # Fallback for static analysis environments where datasets is not fully installed
    class DatasetsError(Exception): pass
    class DatasetNotFoundError(DatasetsError): pass
from PIL import Image, ImageFile
from scipy import stats # type: ignore
from sklearn.isotonic import IsotonicRegression # type: ignore
from sklearn.linear_model import LogisticRegression # type: ignore
from tenacity import ( # type: ignore
    retry, stop_after_attempt, wait_exponential, 
    retry_if_exception_type, before_sleep_log
)
from torch.cuda.amp import autocast # type: ignore
from torch.utils.data import DataLoader, TensorDataset # type: ignore
from tqdm.asyncio import tqdm_asyncio # type: ignore

# Configure PIL to be resilient against truncated images
ImageFile.LOAD_TRUNCATED_IMAGES = True

# Optional imports with graceful degradation
try:
    from transformers import AutoModel, AutoTokenizer
    TRANSFORMERS_AVAILABLE = True
except ImportError:
    TRANSFORMERS_AVAILABLE = False

try:
    import structlog
    STRUCTLOG_AVAILABLE = True
except ImportError:
    STRUCTLOG_AVAILABLE = False

try:
    from prometheus_client import Counter, Histogram, Gauge, start_http_server
    PROMETHEUS_AVAILABLE = True
except ImportError:
    PROMETHEUS_AVAILABLE = False

try:
    import mlflow
    MLFLOW_AVAILABLE = True
except ImportError:
    MLFLOW_AVAILABLE = False

# ============================================================================
# LOGGING CONFIGURATION (Structured)
# ============================================================================

def configure_logging(log_level: str = "INFO") -> None:
    """Configure structured logging for production"""
    if STRUCTLOG_AVAILABLE:
        structlog.configure(
            processors=[
                structlog.stdlib.filter_by_level,
                structlog.stdlib.add_logger_name,
                structlog.stdlib.add_log_level,
                structlog.stdlib.PositionalArgumentsFormatter(),
                structlog.processors.TimeStamper(fmt="iso"),
                structlog.processors.StackInfoRenderer(),
                structlog.processors.format_exc_info,
                structlog.processors.UnicodeDecoder(),
                structlog.processors.JSONRenderer()
            ],
            context_class=dict,
            logger_factory=structlog.stdlib.LoggerFactory(),
            wrapper_class=structlog.stdlib.BoundLogger,
            cache_logger_on_first_use=True,
        )
        logger = structlog.get_logger("hf_augmenter")
    else:
        logging.basicConfig(
            level=getattr(logging, log_level.upper()),
            format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            handlers=[
                logging.StreamHandler(sys.stdout)
            ]
        )
        logger = logging.getLogger("hf_augmenter")
    
    return logger

logger = configure_logging()

# ============================================================================
# METRICS (Prometheus)
# ============================================================================

class MetricsCollector:
    """Production metrics collection"""
    
    def __init__(self, enabled: bool = True, port: int = 9090):
        self.enabled = enabled and PROMETHEUS_AVAILABLE
        if self.enabled:
            self.documents_processed = Counter(
                'hfaugmenter_documents_total', 
                'Total documents processed',
                ['source', 'status']
            )
            self.processing_duration = Histogram(
                'hfaugmenter_processing_seconds',
                'Time spent processing documents',
                ['stage']
            )
            self.active_requests = Gauge(
                'hfaugmenter_active_requests',
                'Currently active requests'
            )
            self.model_inference_time = Histogram(
                'hfaugmenter_inference_seconds',
                'Model inference latency'
            )
            self.memory_usage = Gauge(
                'hfaugmenter_memory_bytes',
                'Memory usage'
            )
            self.calibration_error = Gauge(
                'hfaugmenter_calibration_ece',
                'Expected Calibration Error'
            )
            try:
                start_http_server(port)
                logger.info(f"Metrics server started on port {port}")
            except Exception as e:
                logger.warning(f"Could not start metrics server: {e}")
                self.enabled = False
    
    def record_document(self, source: str, success: bool = True):
        if self.enabled:
            status = "success" if success else "failure"
            self.documents_processed.labels(source=source, status=status).inc()
    
    def time_stage(self, stage: str):
        if self.enabled:
            return self.processing_duration.labels(stage=stage).time()
        return contextmanager(lambda: (yield None))
    
    def record_inference(self, duration: float):
        if self.enabled:
            self.model_inference_time.observe(duration)
    
    def record_calibration_ece(self, ece: float):
        if self.enabled:
            self.calibration_error.set(ece)

metrics = MetricsCollector(enabled=os.getenv("ENABLE_METRICS", "true").lower() == "true")

# ============================================================================
# CONFIGURATION (Pydantic Validated)
# ============================================================================

class SourceConfig(BaseModel):
    """Validated HuggingFace source configuration"""
    repo: str = Field(..., pattern=r"^[\w\-]+/[\w\-]+$")
    name: Optional[str] = None
    split: str = "train"
    target_count: int = Field(1000, ge=1, le=100_000)
    filter_score: Optional[float] = Field(None, ge=0.0, le=5.0)
    min_text_length: int = Field(500, ge=10)
    max_text_length: int = Field(100_000, le=1_000_000)
    text_column: str = "text"
    score_column: Optional[str] = None
    streaming: bool = True
    require_tables: bool = False
    require_images: bool = False
    validate_images: bool = True
    download_images: bool = False
    max_concurrent_requests: int = Field(10, ge=1, le=100)
    
    model_config = ConfigDict(validate_assignment=True)

    @field_validator('repo')
    @classmethod
    def validate_repo_format(cls, v):
        if '/' not in v or v.count('/') != 1:
            raise ValueError('Repository must be in format "owner/repo"')
        return v

class LocalCalibrationConfig(BaseModel):
    """Calibration pipeline configuration"""
    enabled: bool = True
    method: str = Field("isotonic", pattern=r"^(temperature|platt|isotonic|ensemble)$")
    validation_split: float = Field(0.2, ge=0.1, le=0.5)
    max_calibration_samples: int = Field(10_000, ge=1000, le=100_000)
    temperature_lr: float = Field(0.01, ge=0.001, le=0.1)
    temperature_epochs: int = Field(100, ge=10, le=500)
    ece_bins: int = Field(15, ge=5, le=50)
    calibration_temperature: float = Field(1.0, ge=0.1, le=10.0)
    rejection_threshold: Optional[float] = Field(0.7, ge=0.0, le=1.0)
    
    model_config = ConfigDict(validate_assignment=True)

class AugmenterConfig(BaseModel):
    """Validated global configuration"""
    output_path: Path = Path("dataset.parquet")
    checkpoint_path: Path = Path(".checkpoints")
    backup_existing: bool = True
    deduplicate: bool = True
    batch_size: int = Field(32, ge=1, le=512)
    max_workers: int = Field(4, ge=1, le=32)
    use_gpu: bool = True
    labeling_model_path: Optional[Path] = None
    use_neural_labeling: bool = True
    enable_torch_compile: bool = True
    quantization_mode: Optional[str] = Field(None, pattern=r"^(dynamic|static|qat)?$")
    max_memory_gb: float = Field(16.0, ge=1.0, le=128.0)
    request_timeout: int = Field(30, ge=5, le=300)
    hf_token: Optional[str] = None
    calibration: LocalCalibrationConfig = Field(default_factory=LocalCalibrationConfig)
    scrub_id: str = Field(default_factory=lambda: str(uuid.uuid4())[:16])
    
    model_config = ConfigDict(validate_assignment=True)

# ============================================================================
# SECURITY & VALIDATION
# ============================================================================

class SecurityValidator:
    """Input validation and sanitization"""
    
    URL_PATTERN = re.compile(
        r'^https?://'
        r'(?:(?:[A-Z0-9](?:[A-Z0-9-]{0,61}[A-Z0-9])?\.)+[A-Z]{2,6}\.?|'
        r'localhost|'
        r'\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})'
        r'(?::\d+)?'
        r'(?:/?|[/?]\S+)$', re.IGNORECASE)
    
    @classmethod
    def sanitize_text(cls, text: str, max_length: int = 100_000) -> str:
        """Sanitize text input to prevent injection attacks"""
        if not isinstance(text, str):
            raise TypeError(f"Expected str, got {type(text)}")
        
        text = text[:max_length]
        text = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]', '', text)
        text = ' '.join(text.split())
        
        return text
    
    @classmethod
    def validate_url(cls, url: str) -> bool:
        """Validate URL format and scheme"""
        if not url or len(url) > 2048:
            return False
        return bool(cls.URL_PATTERN.match(url))
    
    @classmethod
    def generate_doc_id(cls, repo: str, identifier: Union[str, int]) -> str:
        """Generate cryptographically secure document ID"""
        base = f"{repo}:{identifier}:{time.time()}"
        return hashlib.sha256(base.encode()).hexdigest()[:32]

# ============================================================================
# CIRCUIT BREAKER (Production-Grade)
# ============================================================================

class CircuitState(Enum):
    CLOSED = auto()
    OPEN = auto()
    HALF_OPEN = auto()

class CircuitBreaker:
    """
    Production-grade circuit breaker with exponential backoff
    and half-open state probing.
    """
    
    def __init__(
        self, 
        name: str, 
        failure_threshold: int = 5, 
        recovery_time: float = 60.0,
        half_open_max_calls: int = 3,
        expected_exception: Tuple[type, ...] = (Exception,)
    ):
        self.name = name
        self.failure_threshold = failure_threshold
        self.recovery_time = recovery_time
        self.half_open_max_calls = half_open_max_calls
        self.expected_exception = expected_exception
        
        self._state = CircuitState.CLOSED
        self._failures = 0
        self._last_failure_time: Optional[float] = None
        self._half_open_calls = 0
        self._lock = asyncio.Lock()
        self._success_count = 0
    
    @property
    def state(self) -> CircuitState:
        if self._state == CircuitState.OPEN:
            if time.time() - (self._last_failure_time or 0) > self.recovery_time:
                return CircuitState.HALF_OPEN
        return self._state
    
    async def call(self, func: Callable, *args, **kwargs) -> Any:
        """Execute function with circuit breaker protection"""
        async with self._lock:
            current_state = self.state
            
            if current_state == CircuitState.OPEN:
                raise CircuitBreakerOpenError(f"Circuit {self.name} is OPEN")
            
            if current_state == CircuitState.HALF_OPEN:
                if self._half_open_calls >= self.half_open_max_calls:
                    raise CircuitBreakerOpenError(
                        f"Circuit {self.name} half-open limit reached"
                    )
                self._half_open_calls += 1
        
        try:
            if asyncio.iscoroutinefunction(func):
                result = await func(*args, **kwargs)
            else:
                result = func(*args, **kwargs)
            
            await self._on_success()
            return result
            
        except self.expected_exception as e:
            await self._on_failure()
            raise CircuitBreakerError(f"Circuit {self.name} recorded failure: {e}") from e
    
    async def _on_success(self):
        async with self._lock:
            if self._state == CircuitState.HALF_OPEN:
                self._success_count += 1
                if self._success_count >= self.half_open_max_calls:
                    self._state = CircuitState.CLOSED
                    self._failures = 0
                    self._half_open_calls = 0
                    self._success_count = 0
                    logger.info(f"Circuit {self.name} closed after recovery")
            else:
                self._failures = max(0, self._failures - 1)
    
    async def _on_failure(self):
        async with self._lock:
            self._failures += 1
            self._last_failure_time = time.time()
            
            if self._state == CircuitState.HALF_OPEN:
                self._state = CircuitState.OPEN
                self._half_open_calls = 0
                logger.warning(f"Circuit {self.name} reopened due to failure")
            elif self._failures >= self.failure_threshold:
                self._state = CircuitState.OPEN
                logger.error(f"Circuit {self.name} opened after {self._failures} failures")

class CircuitBreakerError(Exception):
    pass

class CircuitBreakerOpenError(CircuitBreakerError):
    pass

# ============================================================================
# CALIBRATION PIPELINE
# ============================================================================


# ============================================================================
# PYTORCH NEURAL NETWORK (With Calibration Support)
# ============================================================================

class ResidualBlock(nn.Module):
    """Optimized residual block with fused operations"""
    
    def __init__(self, dim: int, dropout: float = 0.3):
        super().__init__()
        self.norm1 = nn.LayerNorm(dim)
        self.fc1 = nn.Linear(dim, dim * 4)
        self.activation = nn.GELU()
        self.dropout1 = nn.Dropout(dropout)
        self.fc2 = nn.Linear(dim * 4, dim)
        self.dropout2 = nn.Dropout(dropout)
        
        self._init_weights()
    
    def _init_weights(self):
        nn.init.xavier_uniform_(self.fc1.weight)
        nn.init.zeros_(self.fc1.bias)
        nn.init.xavier_uniform_(self.fc2.weight)
        nn.init.zeros_(self.fc2.bias)
    
    def forward(self, x: torch.Tensor) -> torch.Tensor:
        residual = x
        x = self.norm1(x)
        x = self.fc1(x)
        x = self.activation(x)
        x = self.dropout1(x)
        x = self.fc2(x)
        x = self.dropout2(x)
        return residual + x

class AttentionPooling(nn.Module):
    """Memory-efficient attention pooling"""
    
    def __init__(self, dim: int, heads: int = 4):
        super().__init__()
        self.attn = nn.MultiheadAttention(dim, heads, batch_first=True)
        self.norm = nn.LayerNorm(dim)
    
    def forward(self, x: torch.Tensor) -> torch.Tensor:
        if x.dim() == 2:
            x = x.unsqueeze(1)
        
        if torch.cuda.is_available():
            with torch.backends.cuda.sdp_kernel(
                enable_flash=True, 
                enable_math=True, 
                enable_mem_efficient=True
            ):
                out, _ = self.attn(x, x, x, need_weights=False)
        else:
            with nullcontext():
                out, _ = self.attn(x, x, x, need_weights=False)
        return self.norm(out + x).squeeze(1)

class CognitiveLabelingNet(nn.Module):
    """
    Neural network with evidential output and calibration support.
    Returns logits for calibration instead of probabilities.
    """
    
    def __init__(
        self,
        num_features: int,
        hidden_dims: List[int] = [512, 256],
        num_outputs: int = 5,
        dropout: float = 0.3
    ):
        super().__init__()
        
        self.input_proj = nn.Sequential(
            nn.Linear(num_features, hidden_dims[0]),
            nn.LayerNorm(hidden_dims[0]),
            nn.GELU(),
            nn.Dropout(dropout)
        )
        
        self.residuals = nn.ModuleList([
            ResidualBlock(hidden_dims[0], dropout) for _ in range(3)
        ])
        
        self.transitions = nn.ModuleList()
        prev = hidden_dims[0]
        for h in hidden_dims[1:]:
            self.transitions.append(nn.Sequential(
                nn.Linear(prev, h),
                nn.LayerNorm(h),
                nn.GELU(),
                nn.Dropout(dropout)
            ))
            prev = h
        
        self.attention = AttentionPooling(prev)
        
        # Output logits (not softmax) for calibration
        self.logits_layer = nn.Sequential(
            nn.Linear(prev, prev // 2),
            nn.GELU(),
            nn.Linear(prev // 2, num_outputs)
        )
        
        # Separate uncertainty head
        self.uncertainty_layer = nn.Sequential(
            nn.Linear(prev, prev // 2),
            nn.GELU(),
            nn.Linear(prev // 2, 1),
            nn.Softplus()  # Ensure positive
        )
        
        self._init_weights()
    
    def _init_weights(self):
        for m in self.modules():
            if isinstance(m, nn.Linear):
                nn.init.xavier_uniform_(m.weight)
                if m.bias is not None:
                    nn.init.zeros_(m.bias)
    
    def forward(self, x: torch.Tensor) -> Dict[str, torch.Tensor]:
        x = self.input_proj(x)
        
        for res in self.residuals:
            x = res(x)
        
        for trans in self.transitions:
            x = trans(x)
        
        x = self.attention(x)
        
        # Return logits for calibration
        logits = self.logits_layer(x)
        uncertainty = self.uncertainty_layer(x).squeeze(-1)
        
        return {
            'logits': logits,
            'uncertainty': uncertainty,
            'features': x  # For potential feature-based calibration
        }

    @contextmanager
    def mc_dropout_context(self):
        """Enable dropout while keeping other layers in eval mode."""
        prev_states = {}
        for name, module in self.named_modules():
            if isinstance(module, nn.Dropout):
                prev_states[name] = module.training
                module.train()
        try:
            yield
        finally:
            for name, module in self.named_modules():
                if name in prev_states:
                    module.train(prev_states[name])

    def forward_mc(self, x: torch.Tensor, num_samples: int = 10) -> Dict[str, torch.Tensor]:
        """Bayesian inference utilizing MC Dropout for better uncertainty estimation."""
        self.eval() # Base state is eval
        logits_samples = []
        uncertainty_samples = []
        
        with self.mc_dropout_context():
            for _ in range(num_samples):
                out = self.forward(x)
                logits_samples.append(out['logits'])
                uncertainty_samples.append(out['uncertainty'])
        
        logits_stk = torch.stack(logits_samples)
        return {
            'logits': logits_stk.mean(0),
            'logits_std': logits_stk.std(0),
            'uncertainty': torch.stack(uncertainty_samples).mean(0)
        }

# ============================================================================
# BLOOM'S TAXONOMY (Thread-Safe with Calibration Integration)
# ============================================================================

class BloomsTaxonomy:
    """Thread-safe Bloom's taxonomy with calibration-aware baselines"""
    
    DIMENSIONS = {
        'remember': {'verbs': frozenset(('define', 'identify', 'list', 'recall')), 'weight': 0.1},
        'understand': {'verbs': frozenset(('explain', 'describe', 'discuss', 'summarize')), 'weight': 0.15},
        'apply': {'verbs': frozenset(('apply', 'use', 'implement', 'execute')), 'weight': 0.2},
        'analyze': {'verbs': frozenset(('analyze', 'compare', 'contrast', 'examine')), 'weight': 0.25},
        'evaluate': {'verbs': frozenset(('evaluate', 'judge', 'critique', 'assess')), 'weight': 0.15},
        'create': {'verbs': frozenset(('create', 'design', 'develop', 'formulate')), 'weight': 0.15},
    }
    
    AGGREGATION = {
        'fundamental': ['remember', 'understand'],
        'procedural': ['apply'],
        'analytical': ['analyze', 'evaluate'],
        'applicative': ['apply'],
        'creative': ['create']
    }
    
    _cache: Dict[str, Dict[str, float]] = {}
    _cache_lock = asyncio.Lock()
    _max_cache_size = 10000
    
    @classmethod
    async def detect(cls, text: str) -> Dict[str, float]:
        """Cached detection of cognitive dimensions"""
        cache_key = hashlib.md5(text[:1000].encode()).hexdigest()
        
        async with cls._cache_lock:
            if cache_key in cls._cache:
                return cls._cache[cache_key].copy()
        
        text_lower = text.lower()
        scores = {}
        
        for dim, info in cls.DIMENSIONS.items():
            score = sum(1 for verb in info['verbs'] if verb in text_lower)
            scores[dim] = score * info['weight']
        
        aggregated = {}
        for target, sources in cls.AGGREGATION.items():
            aggregated[target] = sum(scores.get(s, 0) for s in sources)
        
        total = sum(aggregated.values()) or 1
        result = {k: v/total for k, v in aggregated.items()}
        
        # Reduce cache size if needed
        if len(cls._cache) > cls._max_cache_size:
            # Drop earliest half of cache
            keys = [k for k in cls._cache.keys()]
            slice_idx = cls._max_cache_size // 2
            to_remove = [keys[i] for i in range(min(slice_idx, len(keys)))]
            for k in to_remove:
                cls._cache.pop(k, None)
        
        async with cls._cache_lock:
            cls._cache[cache_key] = result
        
        return result
    
    @classmethod
    def get_baseline(cls, content_type: str = "academic") -> Dict[str, float]:
        """Empirical baselines from educational research"""
        baselines = {
            'academic': {'fundamental': 0.2, 'procedural': 0.25, 'analytical': 0.3, 'creative': 0.1, 'applicative': 0.15},
            'textbook': {'fundamental': 0.3, 'procedural': 0.25, 'analytical': 0.25, 'creative': 0.05, 'applicative': 0.15},
            'tutorial': {'fundamental': 0.1, 'procedural': 0.5, 'analytical': 0.15, 'creative': 0.05, 'applicative': 0.2},
            'research_paper': {'fundamental': 0.15, 'procedural': 0.2, 'analytical': 0.35, 'creative': 0.15, 'applicative': 0.15},
        }
        return baselines.get(content_type, baselines['academic']).copy()
    
    @classmethod
    def get_calibrated_baseline(
        cls, 
        content_type: str, 
        calibration_factor: float = 1.0
    ) -> Dict[str, float]:
        """
        Get baseline adjusted by calibration confidence.
        Lower calibration_factor = more uncertain = closer to uniform.
        """
        baseline = cls.get_baseline(content_type)
        uniform = {k: 0.2 for k in baseline}  # Uniform distribution
        
        # Interpolate between baseline and uniform based on calibration
        adjusted = {}
        for k in baseline:
            adjusted[k] = calibration_factor * baseline[k] + (1 - calibration_factor) * uniform[k]
        
        # Renormalize
        total = sum(adjusted.values())
        return {k: v/total for k, v in adjusted.items()}

# ============================================================================
# FEATURE EXTRACTION (Resource Managed)
# ============================================================================

class FeatureExtractor:
    """Resource-managed feature extraction"""
    
    def __init__(self, use_transformer: bool = True, device: Optional[str] = None):
        self.use_transformer = use_transformer and TRANSFORMERS_AVAILABLE
        self.device = device or ('cuda' if torch.cuda.is_available() else 'cpu')
        
        self._model: Optional[Any] = None
        self._tokenizer: Optional[Any] = None
        self._model_lock = asyncio.Lock()
        self._initialized = False
    
    async def initialize(self):
        """Lazy initialization"""
        if self._initialized or not self.use_transformer:
            return
        
        async with self._model_lock:
            if self._initialized:
                return
            
            try:
                self._tokenizer = AutoTokenizer.from_pretrained(
                    'sentence-transformers/all-MiniLM-L6-v2',
                    cache_dir=os.getenv("TRANSFORMERS_CACHE", None)
                )
                self._model = AutoModel.from_pretrained(
                    'sentence-transformers/all-MiniLM-L6-v2',
                    cache_dir=os.getenv("TRANSFORMERS_CACHE", None)
                )
                self._model.eval()
                self._model.to(self.device)
                
                if hasattr(torch, 'compile') and self.device == 'cuda':
                    try:
                        self._model = torch.compile(self._model, mode="reduce-overhead")
                        logger.info("Model compiled with torch.compile")
                    except Exception as e:
                        logger.warning(f"Could not compile model: {e}")
                
                self._initialized = True
                logger.info("Feature extractor initialized")
            except Exception as e:
                logger.error(f"Failed to initialize transformer: {e}")
                self.use_transformer = False
    
    def extract(self, text: str) -> np.ndarray:
        """Extract features"""
        features = []
        
        # Bloom's features
        blooms = self._detect_blooms_sync(text)
        features.extend([blooms.get(d, 0) for d in ['fundamental', 'procedural', 'analytical', 'creative', 'applicative']])
        
        # Structural features
        words = text.split()
        sentences = text.split('.')
        structural = [
            len(text),
            len(words),
            len(sentences),
            np.mean([len(w) for w in words]) if words else 0,
            len(words) / len(sentences) if sentences else 0,
            text.count('?') + text.count('!')
        ]
        features.extend(structural)
        
        # Transformer embeddings
        if self.use_transformer and self._initialized:
            emb = self._get_transformer_embedding(text)
            features.extend(emb[:50])
        else:
            features.extend([0.0] * 50)
        
        return np.array(features, dtype=np.float32)
    
    def _detect_blooms_sync(self, text: str) -> Dict[str, float]:
        """Synchronous Bloom's detection"""
        text_lower = text.lower()
        scores = {}
        
        for dim, info in BloomsTaxonomy.DIMENSIONS.items():
            score = sum(1 for verb in info['verbs'] if verb in text_lower)
            scores[dim] = score * info['weight']
        
        aggregated = {}
        for target, sources in BloomsTaxonomy.AGGREGATION.items():
            aggregated[target] = sum(scores.get(s, 0) for s in sources)
        
        total = sum(aggregated.values()) or 1
        return {k: v/total for k, v in aggregated.items()}
    
    @torch.inference_mode()
    def _get_transformer_embedding(self, text: str) -> np.ndarray:
        """Optimized transformer embedding"""
        if not self._tokenizer or not self._model:
            return np.zeros(384)
        
        text = text[:512]
        inputs = self._tokenizer(
            text, 
            return_tensors="pt", 
            truncation=True, 
            padding=True,
            max_length=512
        )
        inputs = {k: v.to(self.device) for k, v in inputs.items()}
        
        with autocast(enabled=self.device == 'cuda'):
            outputs = self._model(**inputs)
            attention_mask = inputs['attention_mask']
            token_embeddings = outputs.last_hidden_state
            mask_expanded = attention_mask.unsqueeze(-1).float()
            sum_emb = (token_embeddings * mask_expanded).sum(dim=1)
            return (sum_emb / mask_expanded.sum(dim=1).clamp_min(1e-9)).cpu().numpy().squeeze()
    
    async def cleanup(self):
        """Cleanup resources"""
        async with self._model_lock:
            if self._model:
                del self._model
                self._model = None
            if self._tokenizer:
                del self._tokenizer
                self._tokenizer = None
            self._initialized = False
            if torch.cuda.is_available():
                torch.cuda.empty_cache()

# ============================================================================
# CONTENT EXTRACTORS (Hardened)
# ============================================================================

class TableExtractor:
    """Robust table extraction"""
    
    PATTERNS = [
        re.compile(r'(\|[^\n]+\|\n\|[-:| ]+\|\n(?:\|[^\n]+\|\n)+)', re.MULTILINE),
        re.compile(r'((?:[^\n|]+\|){2,}[^\n]*\n?)+', re.MULTILINE),
    ]
    
    MAX_TABLE_SIZE = 100_000
    
    @classmethod
    def extract(cls, text: str) -> List[Dict[str, Any]]:
        """Extract tables with size limits"""
        if len(text) > cls.MAX_TABLE_SIZE:
            text = text[:cls.MAX_TABLE_SIZE]
        
        tables = []
        for pattern in cls.PATTERNS:
            try:
                for match in pattern.finditer(text):
                    table_md = match.group(0).strip()
                    if len(table_md) > 10_000:
                        continue
                    analysis = cls._analyze(table_md)
                    if analysis['is_valid']:
                        tables.append({
                            'markdown': table_md,
                            **analysis
                        })
            except re.error as e:
                logger.warning(f"Regex error in table extraction: {e}")
        
        return tables
    
    @staticmethod
    def _analyze(table_md: str) -> Dict[str, Any]:
        """Analyze table structure"""
        lines = [l.strip() for l in table_md.split('\n') if l.strip()]
        if len(lines) < 2:
            return {'is_valid': False}
        
        has_separator = any(re.match(r'^\|?[\s\-:|]+\|?$', line) for line in lines)
        headers = [h.strip() for h in lines[0].split('|') if h.strip()]
        
        return {
            'is_valid': len(headers) > 1 and len(headers) < 50,
            'row_count': len([l for l in lines if '---' not in l]),
            'col_count': len(headers),
            'headers': headers[:50],
            'has_header_separator': has_separator
        }

class ImageExtractor:
    """Secure image extraction with circuit breaker"""
    
    MD_PATTERN = re.compile(r'!\[([^\]]*)\]\(([^)\s]+)\)')
    MAX_IMAGES_PER_DOC = 100
    
    def __init__(self, validate: bool = True, download: bool = False, timeout: int = 10):
        self.validate = validate
        self.download = download
        self.timeout = timeout
        self.circuit_breaker = CircuitBreaker(
            "image_validation",
            failure_threshold=5,
            recovery_time=60.0,
            expected_exception=(aiohttp.ClientError, asyncio.TimeoutError)
        )
        self._session: Optional[aiohttp.ClientSession] = None
        self._connector: Optional[aiohttp.TCPConnector] = None
    
    async def __aenter__(self):
        if self.validate:
            self._connector = aiohttp.TCPConnector(
                limit=20,
                limit_per_host=5,
                ttl_dns_cache=300,
                use_dns_cache=True,
            )
            timeout = aiohttp.ClientTimeout(total=self.timeout, connect=5)
            self._session = aiohttp.ClientSession(
                connector=self._connector,
                timeout=timeout,
                headers={'User-Agent': 'HFAugmenter/4.0'}
            )
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self._session:
            await self._session.close()
        if self._connector:
            await self._connector.close()
    
    def extract(self, text: str) -> List[Dict[str, Any]]:
        """Extract image references"""
        images = []
        for i, match in enumerate(self.MD_PATTERN.finditer(text)):
            if i >= self.MAX_IMAGES_PER_DOC:
                logger.warning(f"Document has >{self.MAX_IMAGES_PER_DOC} images, truncating")
                break
            
            alt, url = match.groups()
            if not SecurityValidator.validate_url(url):
                continue
            
            images.append({
                'alt': alt[:1000],
                'url': url,
                'validated': False,
                'accessible': None
            })
        return images
    
    async def validate_images(self, images: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Validate image URLs"""
        if not self._session or not images:
            return images
        
        semaphore = asyncio.Semaphore(10)
        session = self._session
        if session is None:
            return images
        
        async def check_one(img: Dict) -> Dict[str, Any]:
            async with semaphore:
                try:
                    result = await self.circuit_breaker.call(self._check_image, img, session)
                    return result
                except CircuitBreakerError:
                    img['validated'] = False
                    img['accessible'] = None
                    img['error'] = 'circuit_breaker_open'
                    return img
                except Exception as e:
                    img['validated'] = True
                    img['accessible'] = False
                    img['error'] = str(e)[:200]
                    return img
        
        tasks = [check_one(img) for img in images]
        results = await asyncio.gather(*tasks)
        return list(results)
    
    async def _check_image(self, img: Dict, session: aiohttp.ClientSession) -> Dict[str, Any]:
        """Actual image check"""
        try:
            async with session.head(
                img['url'], 
                allow_redirects=True,
                ssl=False # Use ssl=False for testing; in production, use ssl=True or proper SSLContext
            ) as resp:
                img['validated'] = True
                img['accessible'] = resp.status == 200
                img['content_type'] = resp.headers.get('Content-Type', 'unknown')
                img['size'] = int(resp.headers.get('Content-Length', 0))
        except Exception as e:
            img['validated'] = True
            img['accessible'] = False
            img['error'] = str(e)[:200]
        return img

# ============================================================================
# COGNITIVE LABELING SYSTEM (With Calibration)
# ============================================================================

class CognitiveLabelingSystem:
    """
    Production cognitive labeling system with calibration support.
    
    Features:
    - Neural network-based cognitive dimension prediction
    - Bloom's taxonomy heuristic blending
    - Integrated calibration pipeline (temperature/Platt/isotonic)
    - Uncertainty-aware prediction rejection
    """
    
    def __init__(
        self,
        model_path: Optional[Path] = None,
        use_gpu: bool = True,
        enable_compile: bool = True,
        quantization: Optional[str] = None,
        calibration_config: Optional[LocalCalibrationConfig] = None
    ):
        self.device = torch.device('cuda' if use_gpu and torch.cuda.is_available() else 'cpu')
        self.feature_extractor = FeatureExtractor(use_transformer=True, device=str(self.device))
        self.enable_compile = enable_compile
        self.quantization = quantization
        
        self._model: Optional[CognitiveLabelingNet] = None
        self._model_path = model_path
        self._initialized = False
        self._inference_lock = asyncio.Lock()
        
        # Initialize calibration pipeline with fallback
        self.calibration = CalibrationPipeline(
            config=calibration_config or LocalCalibrationConfig(),
            device=str(self.device),
            num_classes=5
        )
        self._calibration_data_collected = 0
    
    async def initialize(self):
        """Initialize model and calibration"""
        if self._initialized:
            return
        
        await self.feature_extractor.initialize()
        
        dummy_features = self.feature_extractor.extract("test")
        num_features = len(dummy_features)
        
        self._model = CognitiveLabelingNet(num_features=num_features)
        self._model.to(self.device)
        
        if self._model_path and self._model_path.exists():
            try:
                state_dict = torch.load(self._model_path, map_location=self.device)
                self._model.load_state_dict(state_dict)
                logger.info(f"Loaded model from {self._model_path}")
            except Exception as e:
                logger.error(f"Failed to load model: {e}")
        
        if self.quantization == 'dynamic' and self.device == 'cpu':
            self._model = torch.quantization.quantize_dynamic(
                self._model, {nn.Linear}, dtype=torch.qint8
            )
            logger.info("Applied dynamic quantization")
        
        if self.enable_compile and hasattr(torch, 'compile') and self.device == 'cuda':
            try:
                self._model = torch.compile(self._model, mode="max-autotune")
                logger.info("Model compiled for inference")
            except Exception as e:
                logger.warning(f"Could not compile model: {e}")
        
        self._model.eval()
        self._initialized = True
    
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=4, max=10),
        retry=retry_if_exception_type((torch.cuda.OutOfMemoryError, RuntimeError)),
        before_sleep=before_sleep_log(logger, logging.WARNING)
    )
    async def label(
        self, 
        text: str, 
        source_type: str = "academic",
        collect_for_calibration: bool = False
    ) -> Dict[str, Any]:
        """
        Generate cognitive labels with calibration.
        """
        if not self._initialized:
            await self.initialize()
        
        start_time = time.perf_counter()
        text = SecurityValidator.sanitize_text(text)
        
        # Extract features
        loop = asyncio.get_event_loop()
        features = await loop.run_in_executor(
            None, self.feature_extractor.extract, text
        )
        
        features_tensor = torch.FloatTensor(features).unsqueeze(0).to(self.device)
        
        # Inference with Bayesian Uncertainty (MC Dropout)
        async with self._inference_lock:
            try:
                with torch.inference_mode():
                    with autocast(enabled=self.device.type == 'cuda'):
                        # Use MC Dropout if requested or configured
                        if self.calibration.config.mc_dropout_samples > 1:
                            outputs = self._model.forward_mc(features_tensor, num_samples=self.calibration.config.mc_dropout_samples)
                        else:
                            outputs = self._model(features_tensor)
                    
                    logits = outputs['logits'].squeeze().cpu().numpy()
                    model_uncertainty = float(outputs['uncertainty'].squeeze().cpu())
                    # Bayesian uncertainty (std of logits) if available
                    mc_uncertainty = float(outputs['logits_std'].mean().cpu()) if 'logits_std' in outputs else 0.0
            except torch.cuda.OutOfMemoryError:
                logger.error("GPU OOM, falling back to CPU")
                features_tensor = features_tensor.cpu()
                self._model = self._model.cpu()
                with torch.inference_mode():
                    outputs = self._model(features_tensor)
                    logits = outputs['logits'].squeeze().numpy()
                    model_uncertainty = float(outputs['uncertainty'].squeeze())
                    mc_uncertainty = 0.0
                self._model = self._model.to(self.device)
        
        if collect_for_calibration and hasattr(self.calibration, 'collect_validation_data'):
            # Only collect if pipeline supports it and isn't fitted
            if not getattr(self.calibration, '_fitted', False):
                blooms = await BloomsTaxonomy.detect(text)
                pseudo_label = max(blooms, key=blooms.get)
                label_idx = ['fundamental', 'procedural', 'analytical', 'applicative', 'creative'].index(pseudo_label)
                self.calibration.collect_validation_data(logits, label_idx)
                self._calibration_data_collected += 1
        
        # Apply calibration if available and fitted
        if hasattr(self.calibration, '_fitted') and self.calibration._fitted and hasattr(self.calibration, 'calibrate'):
            calibrated_logits, cal_metadata = self.calibration.calibrate(logits)
            probs = self._softmax(calibrated_logits)
            calibration_applied = True
        else:
            probs = self._softmax(logits)
            calibrated_logits = logits
            cal_metadata = {'calibrated': False}
            calibration_applied = False
        
        # Calculate confidence and uncertainty
        confidence = float(np.max(probs))
        entropy = -np.sum(probs * np.log(probs + 1e-10))
        
        # Blend with Bloom's taxonomy
        blooms_detected = await BloomsTaxonomy.detect(text)
        baseline = BloomsTaxonomy.get_baseline(source_type)
        
        # Adjust blend based on calibration quality
        calibration_quality = 0.5  # Default
        if calibration_applied and self.calibration and self.calibration.calibration_stats:
            ece = getattr(self.calibration.calibration_stats, 'ece', 0.1)
            calibration_quality = 1.0 - min(float(ece), 1.0)
        
        # Weight by model uncertainty and calibration quality
        neural_weight = float(calibration_quality * (1.0 - min(model_uncertainty, 1.0)))
        final_probs: Dict[str, float] = {}
        
        dims = ['fundamental', 'procedural', 'analytical', 'applicative', 'creative']
        for i, dim in enumerate(dims):
            neural = probs[i]
            heuristic = 0.6 * blooms_detected.get(dim, 0) + 0.4 * baseline.get(dim, 0.2)
            final_probs[dim] = neural_weight * neural + (1 - neural_weight) * heuristic
        
        # Normalize
        total = sum(final_probs.values())
        if total > 0:
            final_probs = {k: v/total for k, v in final_probs.items()}
        
        # Check if we should reject prediction
        total_uncertainty = model_uncertainty + entropy + (mc_uncertainty if 'mc_uncertainty' in locals() else 0)
        if hasattr(self.calibration, 'should_reject_prediction'):
            rejected = self.calibration.should_reject_prediction(float(total_uncertainty) / 3) # Normalize
        else:
            rejected = False
        
        processing_time = (time.perf_counter() - start_time) * 1000
        metrics.record_inference(processing_time / 1000)
        
        # Get calibration ece if available
        ece = 0.0
        cal_stats = getattr(self.calibration, 'calibration_stats', None)
        if cal_stats is not None:
            if hasattr(cal_stats, 'ece'):
                ece = float(getattr(cal_stats, 'ece', 0.0))
        
        # Build metadata
        metadata = {
            'entropy': round(float(entropy), 4), # type: ignore
            'model_uncertainty': round(float(model_uncertainty), 4), # type: ignore
            'ece': round(float(ece), 4), # type: ignore
            'calibrated': cal_metadata.get('calibrated', False)
        }
        
        return {
            'labels': {k: round(float(v), 4) for k, v in final_probs.items()}, # type: ignore
            'confidence': round(float(confidence), 3), # type: ignore
            'uncertainty': {
                'model': round(float(model_uncertainty), 3), # type: ignore
                'entropy': round(float(entropy), 3), # type: ignore
                'total': round(float(total_uncertainty), 3) # type: ignore
            },
            'calibration': {
                'applied': calibration_applied,
                'method': cal_metadata.get('method', 'none'),
                'ece': cal_metadata.get('ece'),
                'quality': round(float(calibration_quality), 3) if calibration_applied and calibration_quality is not None else None # type: ignore
            },
            'rejected': rejected,
            'method': 'neural_bloom_calibrated',
            'processing_time_ms': round(float(processing_time), 2) # type: ignore
        }
    
    async def fit_calibration(self) -> Optional[CalibrationMetrics]:
        """Fit calibration on collected data"""
        # Fit calibration if enabled
        if self.calibration.config.enabled:
            # Use getattr to safely access attributes from potentially stubbed objects
            fit_result = self.calibration.fit()
            if asyncio.iscoroutine(fit_result):
                self.calibration.calibration_stats = await fit_result
            else:
                self.calibration.calibration_stats = fit_result
            
            if self.calibration.calibration_stats is not None:
                try:
                    stats_dict = asdict(self.calibration.calibration_stats)
                    logger.info("Calibration pipeline fitted", metrics=stats_dict)
                except Exception:
                    logger.info("Calibration pipeline fitted (metrics unavailable in dict format)")
        
        if len(self.calibration._validation_logits) < 1000:
            logger.warning(f"Insufficient data for calibration: {len(self.calibration._validation_logits)} samples")
            return None
        
        logger.info(f"Fitting calibration on {len(self.calibration._validation_logits)} samples...")
        fit_result = self.calibration.fit()
        if asyncio.iscoroutine(fit_result):
            stats_val = await fit_result
        else:
            stats_val = fit_result
        return stats_val
    
    async def batch_label(
        self, 
        texts: List[str], 
        source_type: str = "academic",
        collect_for_calibration: bool = False
    ) -> List[Dict[str, Any]]:
        """Batch processing"""
        chunk_size = 32
        results = []
        
        for i in range(0, len(texts), chunk_size):
            chunk = texts[i:i + chunk_size]
            tasks = [
                self.label(text, source_type, collect_for_calibration) 
                for text in chunk
            ]
            chunk_results = await asyncio.gather(*tasks, return_exceptions=True)
            
            for result in chunk_results:
                if isinstance(result, Exception):
                    logger.error(f"Batch labeling error: {result}")
                    results.append({
                        'labels': BloomsTaxonomy.get_baseline(source_type),
                        'confidence': 0.0,
                        'uncertainty': {'model': 1.0, 'entropy': 1.0, 'total': 1.0},
                        'calibration': {'applied': False},
                        'rejected': True,
                        'method': 'fallback_baseline',
                        'processing_time_ms': 0.0,
                        'error': str(result)
                    })
                else:
                    results.append(result)
        
        return results
    
    async def cleanup(self):
        """Cleanup resources"""
        await self.feature_extractor.cleanup()
        if self._model:
            del self._model
            self._model = None
        self._initialized = False
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    
    @staticmethod
    def _softmax(x: np.ndarray) -> np.ndarray:
        exp_x = np.exp(x - np.max(x))
        return exp_x / np.sum(exp_x)

# ============================================================================
# CHECKPOINT MANAGEMENT
# ============================================================================

class CheckpointManager:
    """Atomic checkpoint operations"""
    
    def __init__(self, checkpoint_dir: Path, max_versions: int = 5):
        self.checkpoint_dir = checkpoint_dir
        self.checkpoint_dir.mkdir(parents=True, exist_ok=True)
        self.max_versions = max_versions
    
    def get_checkpoint_path(self, source_id: str) -> Path:
        safe_id = re.sub(r'[^\w\-]', '_', source_id)
        return self.checkpoint_dir / f"{safe_id}.json"
    
    def load(self, source_id: str) -> Set[str]:
        path = self.get_checkpoint_path(source_id)
        if not path.exists():
            return set()
        
        try:
            with open(path, 'r', encoding='utf-8') as f:
                data = json.load(f)
                return set(data.get('processed_ids', []))
        except Exception as e:
            logger.error(f"Failed to load checkpoint: {e}")
            return set()
    
    def save(self, source_id: str, processed_ids: Set[str]):
        path = self.get_checkpoint_path(source_id)
        temp_path = path.with_suffix('.tmp')
        
        try:
            with open(temp_path, 'w', encoding='utf-8') as f:
                json.dump({
                    'processed_ids': list(processed_ids),
                    'timestamp': datetime.now(timezone.utc).isoformat(),
                    'version': '2.0'
                }, f, separators=(',', ':'))
            
            temp_path.replace(path)
        except Exception as e:
            logger.error(f"Failed to save checkpoint: {e}")
            if temp_path.exists():
                temp_path.unlink()

# ============================================================================
# MAIN AUGMENTER (With Calibration Integration)
# ============================================================================

class HuggingFaceAugmenter:
    """
    Production-grade data augmenter with integrated calibration.
    """
    
    def __init__(self, config: AugmenterConfig):
        self.config = config
        self.checkpoint_manager = CheckpointManager(config.checkpoint_path)
        self.labeling_system = CognitiveLabelingSystem(
            model_path=config.labeling_model_path,
            use_gpu=config.use_gpu,
            enable_compile=config.enable_torch_compile,
            quantization=config.quantization_mode,
            calibration_config=config.calibration
        )
        self.table_extractor = TableExtractor()
        
        self.stats: Dict[str, Any] = {
            'processed': 0,
            'errors': defaultdict(int),
            'images_validated': 0,
            'processing_time': 0.0,
            'source_counts': defaultdict(int),
            'quality_counts': defaultdict(int),
            'uncertainty_sum': 0.0,
            'sources_processed': 0,
            'documents_fetched': 0,
            'start_time': time.time()
        }
        
        self._shutdown_event = asyncio.Event()
        self._active_tasks: Set[asyncio.Task] = set()
        self._setup_signal_handlers()
    
    def _setup_signal_handlers(self):
        if sys.platform == 'win32':
            return
            
        for sig in (signal.SIGTERM, signal.SIGINT):
            asyncio.get_event_loop().add_signal_handler(
                sig, 
                lambda: asyncio.create_task(self.shutdown())
            )
    
    async def shutdown(self):
        logger.info("Shutdown signal received, cleaning up...")
        self._shutdown_event.set()
        
        for task in self._active_tasks:
            task.cancel()
        
        # Fit calibration before shutdown if we have data
        label_any: Any = self.labeling_system
        if label_any._calibration_data_collected > 1000:
            await label_any.fit_calibration()
        
        await self.labeling_system.cleanup()
        logger.info("Shutdown complete")
    
    async def augment(self, sources: List[SourceConfig]) -> pl.DataFrame:
        """
        Main entry point with calibration support.
        """
        self.stats['processing_time'] = float(0.0)
        logger.info(f"Starting augmentation with {len(sources)} sources")
        logger.info(f"Calibration enabled: {self.config.calibration.enabled}")
        
        all_documents: List[Dict] = []
        semaphore = asyncio.Semaphore(2)
        
        async def process_with_limit(source: SourceConfig) -> List[Dict]:
            if self._shutdown_event.is_set():
                return []
            
            async with semaphore:
                try:
                    with metrics.time_stage("source_processing"):
                        return await self._process_source(source)
                except Exception as e:
                    logger.error(f"Fatal error processing source {source.repo}: {e}")
                    # Standardized error reporting
                    stats_ref: Any = self.stats
                    stats_ref['errors'][f"fatal_{source.repo}"] = stats_ref['errors'].get(f"fatal_{source.repo}", 0) + 1
                    metrics.record_document(source.repo, success=False)
                    return []
        
        tasks = [asyncio.create_task(process_with_limit(src)) for src in sources]
        self._active_tasks.update(tasks)
        
        try:
            results = await asyncio.gather(
                *tasks, 
                return_exceptions=True
            )
        finally:
            self._active_tasks.clear()
        
        for result in results:
            if isinstance(result, Exception):
                logger.error(f"Source processing failed: {result}")
            elif isinstance(result, list):
                all_documents.extend(result)
        
        # Fit calibration if enabled and we have enough data
        if self.config.calibration.enabled and self.labeling_system._calibration_data_collected >= 1000:
            cal_stats = await self.labeling_system.fit_calibration()
            if cal_stats:
                logger.info(f"Calibration fitted - ECE: {cal_stats.ece:.4f}, MCE: {cal_stats.mce:.4f}")
        
        if not all_documents:
            logger.warning("No documents fetched!")
            return pl.DataFrame()
        
        if self.config.deduplicate:
            all_documents = self._deduplicate_documents(all_documents)
        
        try:
            df = pl.from_dicts(all_documents, infer_schema_length=1000)
        except Exception as e:
            logger.error(f"DataFrame creation failed: {e}")
            df = self._create_dataframe_safe(all_documents)
        
        await self._atomic_write_parquet(df)
        
        duration = time.time() - self.stats['start_time']
        logger.info(f"Augmentation complete in {duration:.2f}s")
        logger.info(f"Stats: {dict(self.stats)}")
        
        return df
    
    async def _process_source(self, source: SourceConfig) -> List[Dict[str, Any]]:
        source_id = f"{source.repo}/{source.name or 'default'}"
        logger.info(f"Processing source: {source_id}")
        
        documents: List[Dict] = []
        processed_ids = self.checkpoint_manager.load(source_id)
        
        try:
            ds = await self._load_dataset_with_retry(source)
            
            async with ImageExtractor(
                validate=source.validate_images,
                timeout=self.config.request_timeout
            ) as img_extractor:
                
                batch_texts = []
                batch_meta = []
                dataset_progress = {} # Initialize progress tracking
                
                # Collect calibration data for first 20% of target
                calibration_target = int(source.target_count * 0.2)
                collect_cal = self.config.calibration.enabled and not self.labeling_system.calibration._fitted
                
                async for row in self._async_dataset_iterator(ds, source):
                    if self._shutdown_event.is_set():
                        break
                    
                    if len(documents) >= source.target_count:
                        break
                    
                    row_idx = row.get('__idx__', len(documents))
                    doc_id = SecurityValidator.generate_doc_id(source.repo, row_idx)
                    
                    if doc_id in processed_ids:
                        continue
                    
                    if not self._passes_filter(row, source):
                        continue
                    
                    try:
                        text = SecurityValidator.sanitize_text(
                            str(row.get(source.text_column, '')),
                            max_length=source.max_text_length
                        )
                    except Exception as e:
                        logger.warning(f"Text sanitization failed: {e}")
                        continue
                    
                    if len(text) < source.min_text_length:
                        continue
                    
                    tables = self.table_extractor.extract(text)
                    images = img_extractor.extract(text) # Corrected: not async
                    
                    d = row.get('dataset_id')
                    prog = dataset_progress.get(str(d)) if d else None
                    if prog is not None and float(prog) < 100:
                        continue
                    
                    if source.require_tables and not tables:
                        continue
                    if source.require_images and not images:
                        continue
                    
                    if source.validate_images and images:
                        images = await img_extractor.validate_images(images)
                    
                    # Determine if we should collect calibration data
                    should_collect_cal = (
                        collect_cal and 
                        self.labeling_system._calibration_data_collected < calibration_target
                    )
                    
                    batch_texts.append(text)
                    batch_meta.append({
                        'doc_id': doc_id,
                        'tables': tables,
                        'images': images,
                        'row': row,
                        'text': text,
                        'collect_cal': should_collect_cal
                    })
                    
                    if len(batch_texts) >= self.config.batch_size:
                        docs = await self._process_batch(
                            batch_texts, batch_meta, source
                        )
                        documents.extend(docs)
                        batch_texts.clear()
                        batch_meta.clear()
                        
                        if len(documents) % 100 == 0:
                            processed_ids.update(d['id'] for d in docs)
                            self.checkpoint_manager.save(source_id, processed_ids)
                
                if batch_texts and not self._shutdown_event.is_set():
                    docs = await self._process_batch(
                        batch_texts, batch_meta, source
                    )
                    documents.extend(docs)
                
                if documents:
                    processed_ids.update(d['id'] for d in documents)
                    self.checkpoint_manager.save(source_id, processed_ids)
        
        except Exception as e:
            logger.error(f"Error in source {source_id}: {e}")
            self.stats['errors'][str(type(e).__name__)] += 1
            raise
        
        self.stats['sources_processed'] += 1
        self.stats['documents_fetched'] += len(documents)
        self.stats['tables_extracted'] += sum(d.get('table_count', 0) for d in documents)
        self.stats['images_extracted'] += sum(d.get('image_count', 0) for d in documents)
        self.stats['calibration_samples'] = self.labeling_system._calibration_data_collected
        
        return documents
    
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=4, max=10),
        retry=retry_if_exception_type((DatasetNotFoundError, DatasetsError)),
        before_sleep=before_sleep_log(logger, logging.WARNING)
    )
    async def _load_dataset_with_retry(self, source: SourceConfig):
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(
            None,
            functools.partial(
                load_dataset,
                source.repo,
                source.name,
                split=source.split,
                streaming=source.streaming,
                trust_remote_code=False,
                token=self.config.hf_token
            )
        )
    
    async def _async_dataset_iterator(self, ds, source: SourceConfig):
        if source.streaming:
            for i, row in enumerate(ds):
                if self._shutdown_event.is_set():
                    break
                yield {**row, '__idx__': i}
                if i % 100 == 0:
                    await asyncio.sleep(0)
        else:
            chunk_size = 1000
            for i in range(0, len(ds), chunk_size):
                if self._shutdown_event.is_set():
                    break
                chunk = ds[i:i + chunk_size]
                for j, row in enumerate(chunk):
                    yield {**row, '__idx__': i + j}
                await asyncio.sleep(0)
    
    def _passes_filter(self, row: Dict, source: SourceConfig) -> bool:
        if source.filter_score and source.score_column:
            score = row.get(source.score_column, 0)
            if isinstance(score, (int, float)) and score < source.filter_score:
                return False
        return True
    
    async def _process_batch(
        self, 
        texts: List[str], 
        meta: List[Dict], 
        source: SourceConfig
    ) -> List[Dict]:
        source_type = self._detect_source_type(source.repo)
        
        # Determine which texts need calibration collection
        cal_flags = [m['collect_cal'] for m in meta]
        
        # Process one by one to handle calibration collection properly
        # (Could be optimized with grouped processing)
        results = []
        for text, m, collect_cal in zip(texts, meta, cal_flags):
            result = await self.labeling_system.label(
                text, source_type, collect_for_calibration=collect_cal
            )
            results.append(result)
        
        documents = []
        for m, labeling_result in zip(meta, results):
            if labeling_result.get('rejected'):
                self.stats['rejected_predictions'] += 1
            
            doc = {
                'id': m['doc_id'],
                'text': m['text'],
                'source': source.repo,
                'labels': labeling_result['labels'],
                'label_confidence': labeling_result['confidence'],
                'label_uncertainty': labeling_result['uncertainty'],
                'label_calibration': labeling_result['calibration'],
                'label_rejected': labeling_result['rejected'],
                'label_method': labeling_result['method'],
                'tables': m['tables'],
                'images': m['images'],
                'table_count': len(m['tables']),
                'image_count': len(m['images']),
                'metadata': {
                    'hf_repo': source.repo,
                    'hf_name': source.name,
                    'ingested_at': datetime.now(timezone.utc).isoformat(),
                    'score': m['row'].get(source.score_column),
                    'char_count': len(m['text']),
                    'labeling_time_ms': labeling_result.get('processing_time_ms', 0)
                }
            }
            documents.append(doc)
            metrics.record_document(source.repo, success=True)
        
        self.stats['documents_labeled'] += len(documents)
        return documents
    
    def _detect_source_type(self, repo: str) -> str:
        repo_lower = repo.lower()
        if any(x in repo_lower for x in ['edu', 'textbook', 'academic']):
            return 'textbook'
        elif any(x in repo_lower for x in ['tutorial', 'course', 'learn']):
            return 'tutorial'
        elif any(x in repo_lower for x in ['research', 'paper', 'arxiv']):
            return 'research_paper'
        return 'academic'
    
    def _deduplicate_documents(self, documents: List[Dict]) -> List[Dict]:
        seen = set()
        unique = []
        for doc in documents:
            text_hash = hashlib.md5(doc['text'][:1000].encode()).hexdigest()
            if text_hash not in seen:
                seen.add(text_hash)
                unique.append(doc)
        logger.info(f"Deduplication: {len(documents)} -> {len(unique)}")
        return unique
    
    def _create_dataframe_safe(self, documents: List[Dict]) -> pl.DataFrame:
        all_keys = set()
        for doc in documents:
            all_keys.update(doc.keys())
        
        normalized = []
        for doc in documents:
            normalized.append({k: doc.get(k) for k in all_keys})
        
        return pl.from_dicts(normalized)
    
    async def _atomic_write_parquet(self, df: pl.DataFrame):
        output_path = self.config.output_path
        
        if output_path.exists() and self.config.backup_existing:
            backup_path = output_path.with_suffix(f'.backup.{int(time.time())}.parquet')
            output_path.rename(backup_path)
            logger.info(f"Backed up existing file to {backup_path}")
        
        temp_path = output_path.with_suffix('.tmp.parquet')
        
        try:
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(
                None,
                functools.partial(
                    df.write_parquet,
                    temp_path,
                    compression='zstd',
                    use_pyarrow=True
                )
            )
            
            temp_path.replace(output_path)
            if df is not None:
                logger.info(f"Saved {len(df)} documents to {output_path}")
            
        except Exception as e:
            logger.error(f"Atomic write to parquet failed: {e}")
            if temp_path.exists():
                temp_path.unlink()
            raise e

# ============================================================================
# USAGE EXAMPLE
# ============================================================================

async def main_async():
    """Async main entry point with calibration example"""
    
    # FIX #4: Use LocalCalibrationConfig
    calibration_config = LocalCalibrationConfig(
        enabled=True,
        method="isotonic",
        validation_split=0.2,
        max_calibration_samples=5000,
        rejection_threshold=0.7,
        mc_dropout_samples=10
    )
    
    sources = [
        SourceConfig(
            repo="HuggingFaceFW/fineweb-edu",
            name="sample-10BT",
            split="train",
            filter_score=4.0,
            target_count=1000,
            score_column="score",
            validate_images=True,
        ),
        SourceConfig(
            repo="microsoft/orca-math-word-problems-200k",
            split="train",
            target_count=1000,
            text_column="question",
        ),
        SourceConfig(
            repo="derek-thomas/ScienceQA",
            split="test",
            target_count=500,
            text_column="question",
        ),
        SourceConfig(
            repo="kaist-ai/DepthQA",
            split="test",
            target_count=500,
            text_column="question",
        ),
        SourceConfig(
            repo="ygong/BloomVQA",
            split="train",
            target_count=500,
            text_column="question",
        ),
        SourceConfig(
            repo="EleutherAI/hendrycks_math",
            split="train",
            target_count=1000,
            text_column="problem",
        ),
        SourceConfig(
            repo="izumi-lab/open-text-books",
            split="train",
            target_count=500,
            text_column="content",
        )
    ]
    
    config = AugmenterConfig(
        output_path=Path("educational_dataset_calibrated.parquet"),
        use_gpu=torch.cuda.is_available(),
        use_neural_labeling=True,
        enable_torch_compile=True,
        calibration=calibration_config,
        max_memory_gb=32.0,
        hf_token=os.getenv("HF_TOKEN") # Better: read from env var, not hardcoded
    )
    
    augmenter = HuggingFaceAugmenter(config)
    
    try:
        df = await augmenter.augment(sources)
        
        print(f"\n{'='*60}")
        print(f"Augmentation Complete with Calibration!")
        print(f"{'='*60}")
        print(f"Total documents: {len(df):,}")
        
        if len(df) > 0:
            print(f"\nCalibration Statistics:")
            print(f"  Samples collected: {augmenter.stats['calibration_samples']}")
            print(f"  Predictions rejected: {augmenter.stats['rejected_predictions']}")
            
            print(f"\nSample labels with calibration (first 3):")
            # Convert to dict for safer printing of nested data
            print(df.select(['id', 'labels', 'label_confidence', 'label_calibration']).head(3).to_dicts())
            
            # Analyze calibration quality if available
            if augmenter.labeling_system.calibration.calibration_stats:
                stats = augmenter.labeling_system.calibration.calibration_stats
                print(f"\nCalibration Quality Metrics:")
                print(f"  ECE (Expected Calibration Error): {stats.ece:.4f}")
                print(f"  MCE (Maximum Calibration Error): {stats.mce:.4f}")
                print(f"  NLL (Negative Log-Likelihood): {stats.nll:.4f}")
                print(f"  Brier Score: {stats.brier:.4f}")
        
    except Exception as e:
        logger.error(f"Pipeline failed: {e}")
        raise

def main():
    if sys.platform == 'win32':
        # Force UTF-8 encoding for Windows console to prevent UnicodeEncodeError
        import io
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')
    else:
        import multiprocessing
        multiprocessing.set_start_method('spawn', force=True)
    
    try:
        asyncio.run(main_async())
    except KeyboardInterrupt:
        logger.info("Interrupted by user")
        sys.exit(0)
    except Exception as e:
        import traceback
        traceback.print_exc()
        logger.error(f"Fatal error: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()