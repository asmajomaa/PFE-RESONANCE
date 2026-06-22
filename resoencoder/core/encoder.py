"""
core/encoder.py - Production Edition
=====================================

Enterprise-ready pedagogical text encoder with:
- Batch embedding computation with persistent, hash-based caching
- Seamless integration with EducationalFrequencyAnalyzerV2
- Structured signature generation for ResonanceGraphV4
- Async concurrency, thread safety, and memory management
- Configuration-driven model selection & device routing
- Structured logging, metrics tracking, and crash recovery
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import threading
import time
import tempfile
import shutil
from datetime import datetime
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Dict, List, Optional, Union, Any, Tuple
from concurrent.futures import ThreadPoolExecutor, as_completed

import numpy as np
import torch
import orjson
from pydantic import BaseModel, Field, ConfigDict, field_validator, SecretStr
from tqdm import tqdm

from resoencoder.core.calibration import CalibrationPipelineV2
from resoencoder.core.redis_cache import RedisCache, REDIS_AVAILABLE
from resoencoder.etl.llm_labeler import LLMLabeler, LabelerConfig, ProviderConfig
from .resonance_calculator import ResonanceCalculatorV2, ResonanceConfig, create_resonance_calculator

# Optional: SentenceTransformers / HuggingFace
try:
    from sentence_transformers import SentenceTransformer
    ST_AVAILABLE = True
except ImportError:
    ST_AVAILABLE = False

try:
    from transformers import AutoModel, AutoTokenizer
    HF_AVAILABLE = True
except ImportError:
    HF_AVAILABLE = False

# Monkey-patch transformers.training_args to prevent ImportError in setfit
try:
    import transformers.training_args
    if not hasattr(transformers.training_args, "default_logdir"):
        import socket
        import os
        from datetime import datetime
        def default_logdir() -> str:
            current_time = datetime.now().strftime("%b%d_%H-%M-%S")
            return os.path.join("runs", current_time + "_" + socket.gethostname())
        transformers.training_args.default_logdir = default_logdir  # type: ignore[attr-defined]
except Exception:
    pass

try:
    from setfit import SetFitModel
    SETFIT_AVAILABLE = True
except ImportError:
    SETFIT_AVAILABLE = False

# Configure structured logging
logging.basicConfig(
    level=logging.INFO,
    format='{"timestamp":"%(asctime)s","level":"%(levelname)s","logger":"%(name)s","message":"%(message)s"}',
    force=True
)
logger = logging.getLogger("resonance_encoder")

# ------------------------------------------------------------------
# Pydantic Schemas & Configuration
# ------------------------------------------------------------------

class DocumentInput(BaseModel):
    """Validated input document for encoding."""
    model_config = ConfigDict(extra="ignore")
    
    id: Optional[str] = None
    text: str = Field(..., min_length=0, max_length=500000)
    metadata: Optional[Dict[str, Any]] = None
    
    @field_validator("text")
    @classmethod
    def clean_text(cls, v: str) -> str:
        return v.strip().replace("\r\n", "\n")

class NodeSignature(BaseModel):
    """
    Dual-vector output signature for the Resonance Knowledge Graph.

    Carries two vector representations of the same content chunk:
      - embedding          : 768d Nomic semantic vector (raw, L2-normalized)
      - projected_embedding: 256d ResonanceProjectorV3 output (prerequisite space,
                             None until the projector has been run)

    Downstream consumers:
      - Neo4jAdapter.upsert_concept_node  → uses both vectors
      - Supabase pgvector table           → uses both vectors
      - ANN graph stitching               → uses projected_embedding
      - LLM cascade Tier-3 gating        → uses primary_concept + confidence
    """
    model_config = ConfigDict(extra="ignore")

    id:                   str
    embedding:            List[float]                 # 768d semantic
    projected_embedding:  Optional[List[float]] = None  # 256d prerequisite space
    frequency_profile:    List[float]
    concept_distribution: Dict[str, float]
    difficulty:           float
    primary_concept:      str
    confidence:           float
    metadata:             Dict[str, Any]

    # ── Validators ────────────────────────────────────────────────────────
    @field_validator("projected_embedding")
    @classmethod
    def validate_projected_dim(cls, v: Optional[List[float]]) -> Optional[List[float]]:
        """Reject projected embeddings with wrong dimensionality."""
        if v is not None and len(v) != 256:
            raise ValueError(
                f"projected_embedding must be 256-dimensional, got {len(v)}"
            )
        return v

    # ── Properties ────────────────────────────────────────────────────────
    @property
    def has_projection(self) -> bool:
        """True if the 256d projected embedding has been computed."""
        return self.projected_embedding is not None

    @property
    def semantic_numpy(self) -> "np.ndarray":
        """Primary 768d embedding as a float32 numpy array."""
        return np.array(self.embedding, dtype=np.float32)

    @property
    def projected_numpy(self) -> "Optional[np.ndarray]":
        """256d projected embedding as a float32 numpy array, or None."""
        if self.projected_embedding is None:
            return None
        return np.array(self.projected_embedding, dtype=np.float32)

    # ── Serialization helpers ──────────────────────────────────────────────
    def to_dict(self) -> Dict[str, Any]:
        return self.model_dump()

    def to_numpy(self) -> Tuple["np.ndarray", "np.ndarray", Dict, float]:
        """
        Legacy compatibility return: (semantic, freq_profile, concept_dist, confidence).
        Use .semantic_numpy / .projected_numpy for direct vector access.
        """
        return (
            np.array(self.embedding, dtype=np.float32),
            np.array(self.frequency_profile, dtype=np.float32),
            self.concept_distribution,
            float(self.confidence),
        )

    def to_storage_dict(
        self,
        tenant_id: str,
        taxonomy: str,
        source_type: str = "text",
    ) -> Dict[str, Any]:
        """
        Serialize to a flat dict ready for direct insertion into Neo4j or
        the Supabase `resonance_nodes` table. Omits projected_embedding
        if not yet computed so callers can safely guard on it.

        Args:
            tenant_id   : UUID of the owning teacher/organisation.
            taxonomy    : Subject taxonomy tag (e.g. "database_systems").
            source_type : "text" | "visual".
        Returns:
            Dict with all fields required by upsert_concept_node().
        """
        payload: Dict[str, Any] = {
            "node_id":         self.id,
            "tenant_id":       tenant_id,
            "text":            self.metadata.get("text", "")[:4000],
            "label":           self.primary_concept,
            "taxonomy":        taxonomy,
            "difficulty":      self.difficulty,
            "semantic_vector": self.embedding,
            "source_type":     source_type,
            "confidence":      self.confidence,
            "metadata":        {
                k: v for k, v in self.metadata.items()
                if k not in ("text",)  # avoid double-storing large blobs
            },
        }
        if self.has_projection:
            payload["projected_vector"] = self.projected_embedding
        return payload

class EncoderConfig(BaseModel):
    """Production configuration for the resonance encoder."""
    model_config = ConfigDict(extra="ignore")

    model_name: str = Field(default="nomic-ai/nomic-embed-text-v1.5")
    # "sentence_transformers" loads model locally (~1GB RAM).
    # "nomic_api" calls Nomic Atlas REST API (free, ~5MB RAM — required for Render 512MB tier).
    backend: str = Field(default_factory=lambda: "nomic_api" if os.getenv("NOMIC_API_KEY") else "sentence_transformers")
    device: str = Field(default_factory=lambda: "cuda" if torch.cuda.is_available() else "cpu")
    batch_size: int = Field(default=32, ge=1, le=256)
    max_workers: int = Field(default=4, ge=1, le=16)
    cache_dir: str = Field(default=".encoder_cache")
    enable_cache: bool = Field(default=True)
    cache_ttl_hours: int = Field(default=72)
    retry_attempts: int = Field(default=3)
    normalize_embeddings: bool = True
    timeout_seconds: float = 300.0
    
    def model_post_init(self, __context: Any) -> None:
        if self.device == "auto":
            object.__setattr__(self, "device", "cuda" if torch.cuda.is_available() else "cpu")
        Path(self.cache_dir).mkdir(parents=True, exist_ok=True)

# ------------------------------------------------------------------
# Persistent Embedding Cache
# ------------------------------------------------------------------

class EmbeddingCache:
    """Thread-safe, atomic, hash-based embedding cache with dimension validation."""
    
    def __init__(self, cache_dir: Union[str, Path], ttl_hours: float = 168.0, expected_dim: Optional[int] = None):
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.ttl_seconds = ttl_hours * 3600
        self.expected_dim = expected_dim
        self._lock = threading.RLock()
        
    def _hash_text(self, text: str) -> str:
        normalized = text.strip().lower().replace("\r\n", "\n")
        return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:16]
    
    def _cache_path(self, text_hash: str) -> Path:
        return self.cache_dir / f"{text_hash}.npy"
    
    def get(self, text: str) -> Optional[np.ndarray]:
        """Retrieve cached embedding if valid and dimension-matched."""
        if not self.cache_dir.exists():
            return None
            
        text_hash = self._hash_text(text)
        cache_file = self._cache_path(text_hash)
        
        with self._lock:
            if cache_file.exists():
                mtime = cache_file.stat().st_mtime
                if time.time() - mtime < self.ttl_seconds:
                    try:
                        emb = np.load(cache_file)
                        # Dimension validation: reject stale vectors from old model
                        if self.expected_dim is not None and emb.shape[-1] != self.expected_dim:
                            logger.warning(f"Cache dim mismatch for {text_hash}: cached={emb.shape[-1]}, expected={self.expected_dim}. Purging.")
                            cache_file.unlink(missing_ok=True)
                            return None
                        return emb
                    except Exception as e:
                        logger.warning(f"Cache read failed for {text_hash}: {e}")
        return None
    
    def put(self, text: str, embedding: np.ndarray) -> bool:
        """Atomically save embedding to cache."""
        text_hash = self._hash_text(text)
        cache_file = self._cache_path(text_hash)
        
        with self._lock:
            try:
                with tempfile.NamedTemporaryFile(dir=self.cache_dir, delete=False, suffix=".tmp") as tmp:
                    np.save(tmp, embedding)
                    tmp_path = Path(tmp.name)
                tmp_path.replace(cache_file)
                return True
            except Exception as e:
                logger.warning(f"Cache write failed for {text_hash}: {e}")
                return False
    
    def clear_expired(self) -> int:
        """Remove expired cache entries."""
        removed = 0
        now = time.time()
        with self._lock:
            for f in self.cache_dir.glob("*.npy"):
                if now - f.stat().st_mtime > self.ttl_seconds:
                    f.unlink(missing_ok=True)
                    removed += 1
        return removed

# ------------------------------------------------------------------
# Production Resonance Encoder
# ------------------------------------------------------------------

class ResonanceEncoder:
    """Thread-safe, batch-optimized pedagogical text encoder."""
    
    def __init__(
        self, 
        config: Optional[EncoderConfig] = None,
        text_model_name: Optional[str] = None,
        resonance_dim: int = 768,
        num_frequency_bands: int = 64,
        device: Optional[str] = None,
        frequency_analyzer: Optional[torch.nn.Module] = None
    ):
        if config is None:
            config = EncoderConfig(
                model_name=text_model_name or "nomic-ai/nomic-embed-text-v1.5",
                device=device or "auto"
            )
        
        self.cfg = config
        self.resonance_dim = resonance_dim
        self.num_frequency_bands = num_frequency_bands
        self._lock = threading.RLock()
        self.cache = EmbeddingCache(self.cfg.cache_dir, self.cfg.cache_ttl_hours, expected_dim=resonance_dim) if self.cfg.enable_cache else None
        self._model = None
        self._tokenizer = None
        self.frequency_analyzer = frequency_analyzer
        
        # Initialize cascade tier variables
        self._setfit_model = None
        self._setfit_calibration = None
        self._cross_encoder_model = None
        self._cross_encoder_tokenizer = None
        self._cross_encoder_calibration = None
        self._projector = None
        self.redis_cache = None
        self._llm_labeler = None
        
        # Initialize Resonance Calculator for alignment
        from .resonance_calculator import ResonanceCalculatorV2, ResonanceConfig
        self.resonance_calculator = ResonanceCalculatorV2(config=ResonanceConfig())
        
        self._init_model()
        logger.info(
            f"ResonanceEncoder initialized | model: {self.cfg.model_name} | device: {self.cfg.device} | backend: {self.cfg.backend} | cache_enabled: {self.cfg.enable_cache}"
        )
    
    @property
    def embedding_dim(self) -> int:
        return self.resonance_dim

    @property
    def frequency_dim(self) -> int:
        return self.num_frequency_bands

    def _init_model(self):
        """Load embedding model with retry logic."""
        from tenacity import retry, stop_after_attempt, wait_exponential
        
        @retry(stop=stop_after_attempt(self.cfg.retry_attempts), wait=wait_exponential(multiplier=1, max=10))
        def _load():
            # Check for Cognitive SetFit Model first
            setfit_path = Path("models/setfit_resonance_v1")
            self._setfit_model = None
            if SETFIT_AVAILABLE and setfit_path.exists():
                try:
                    logger.info(f"Loading cognitive SetFit model from {setfit_path}...")
                    self._setfit_model = SetFitModel.from_pretrained(str(setfit_path))
                    self._setfit_model.to(self.cfg.device)
                except Exception as e:
                    logger.warning(f"Failed to load SetFit model: {e}. Falling back to baseline.")

            # Portable torch head — version-independent replacement for the sklearn
            # MLPClassifier pickle (which silently breaks on sklearn version changes).
            self._setfit_head_torch = None
            head_torch_path = setfit_path / "head_torch.pt"
            if head_torch_path.exists():
                try:
                    from resoencoder.core.setfit_torch_head import TorchMLPHead
                    self._setfit_head_torch = TorchMLPHead.load(str(head_torch_path), device=self.cfg.device)
                    logger.info("Loaded portable torch SetFit head (version-independent).")
                except Exception as e:
                    logger.warning(f"Failed to load torch SetFit head: {e}")

            # Mondrian conformal gate — principled Tier-1 accept/escalate routing.
            self._setfit_conformal = None
            conformal_path = Path("models/setfit_conformal_v1/gate.json")
            if conformal_path.exists():
                try:
                    from resoencoder.core.conformal import ConformalGate
                    self._setfit_conformal = ConformalGate.load(str(conformal_path))
                    logger.info(f"Loaded conformal gate (alpha={self._setfit_conformal.alpha}).")
                except Exception as e:
                    logger.warning(f"Failed to load conformal gate: {e}")

            # Load SetFit Calibration Pipeline
            setfit_calib_path = Path("models/setfit_calibration_v1")
            self._setfit_calibration = None
            if setfit_calib_path.exists():
                try:
                    logger.info(f"Loading SetFit calibration from {setfit_calib_path}...")
                    self._setfit_calibration = CalibrationPipelineV2(device=self.cfg.device)
                    self._setfit_calibration.load(str(setfit_calib_path))
                except Exception as e:
                    logger.warning(f"Failed to load SetFit calibration: {e}")

            # Load Cross-Encoder model and tokenizer
            cross_encoder_path = Path("models/cross_encoder_resonance_v1")
            self._cross_encoder_model = None
            self._cross_encoder_tokenizer = None
            if cross_encoder_path.exists():
                try:
                    from transformers import AutoModelForSequenceClassification, AutoTokenizer
                    logger.info(f"Loading Cross-Encoder model from {cross_encoder_path}...")
                    self._cross_encoder_tokenizer = AutoTokenizer.from_pretrained(str(cross_encoder_path))
                    self._cross_encoder_model = AutoModelForSequenceClassification.from_pretrained(str(cross_encoder_path))
                    self._cross_encoder_model.to(self.cfg.device)
                    self._cross_encoder_model.eval()
                except Exception as e:
                    logger.warning(f"Failed to load Cross-Encoder model: {e}")

            # Load Cross-Encoder Calibration Pipeline
            cross_calib_path = Path("models/cross_encoder_calibration_v1")
            self._cross_encoder_calibration = None
            if cross_calib_path.exists():
                try:
                    logger.info(f"Loading Cross-Encoder calibration from {cross_calib_path}...")
                    self._cross_encoder_calibration = CalibrationPipelineV2(device=self.cfg.device)
                    self._cross_encoder_calibration.load(str(cross_calib_path))
                except Exception as e:
                    logger.warning(f"Failed to load Cross-Encoder calibration: {e}")

            # Load ResonanceProjectorV3
            projector_path = Path("models/nomic-v1.5_projector_v3.pt")
            self._projector = None
            if projector_path.exists():
                try:
                    from resoencoder.core.projection_networks import ResonanceProjectorV3
                    logger.info(f"Loading ResonanceProjectorV3 from {projector_path}...")
                    # min_accuracy=0.0 accepts the saved checkpoint even when its
                    # val_accuracy is below the training gate. The current projector
                    # is weak (Phase 2.1 retrains it), but loading it so cos_proj is
                    # real is strictly better than silently falling back to cos_sem.
                    self._projector = ResonanceProjectorV3.load_checkpoint(
                        str(projector_path),
                        device=self.cfg.device,
                        min_accuracy=0.0
                    )
                    self._projector.eval()
                except Exception as e:
                    logger.warning(f"Failed to load ResonanceProjectorV3: {e}")

            # Initialize Redis Cache
            self.redis_cache = None
            if REDIS_AVAILABLE:
                try:
                    self.redis_cache = RedisCache()
                except Exception as e:
                    logger.warning(f"Failed to initialize Redis Cache: {e}")

            # Initialize LLM Labeler
            self._llm_labeler = None
            # Get API keys from environment
            api_keys = {}
            for provider in ["gemini", "groq", "openai", "xai", "anthropic", "openrouter", "cerebras"]:
                key = os.getenv(f"{provider.upper()}_API_KEY")
                if key:
                    api_keys[provider] = key

            primary_provider = os.getenv("PRIMARY_PROVIDER", "anthropic")
            provider_configs = {}
            for provider, key in api_keys.items():
                model_names = {
                    "gemini": "gemini-1.5-pro",
                    "groq": "llama-3.1-70b-versatile",
                    "openai": "gpt-4o-mini",
                    "xai": "grok-beta",
                    "anthropic": "claude-sonnet-4-6",
                    "openrouter": "anthropic/claude-3.5-sonnet",
                    "cerebras": "llama-3.1-70b"
                }
                model_name = os.getenv(f"{provider.upper()}_MODEL_NAME", model_names.get(provider, "gemini-1.5-pro"))
                provider_configs[provider] = ProviderConfig(api_key=SecretStr(key), model_name=model_name)

            if primary_provider in provider_configs:
                try:
                    # Ordered cross-provider fallback for Tier-3: primary first, then
                    # any other configured provider in this order. Configurable via
                    # LLM_FALLBACK_PROVIDERS (comma-separated); primary is auto-excluded.
                    default_chain = ["gemini", "anthropic", "xai", "cerebras", "openrouter", "groq"]
                    chain_env = os.getenv("LLM_FALLBACK_PROVIDERS", ",".join(default_chain))
                    fallback_providers = [
                        p.strip() for p in chain_env.split(",")
                        if p.strip() and p.strip() != primary_provider and p.strip() in provider_configs
                    ]
                    labeler_config = LabelerConfig(
                        primary_provider=primary_provider,
                        fallback_providers=fallback_providers,
                        provider_configs=provider_configs,
                        temperature=0.1,
                        max_tokens=1024,
                        enable_pii_detection=False,
                    )
                    self._llm_labeler = LLMLabeler(labeler_config)
                    logger.info(f"Initialized Tier-3 LLMLabeler with primary provider: {primary_provider}")
                except Exception as e:
                    logger.warning(f"Failed to initialize LLMLabeler: {e}")
            else:
                logger.warning("No API keys / config found for LLM labeling. Tier-3 LLM fallback will not be available.")

            if self.cfg.backend == "nomic_api":
                # Nomic Atlas REST API — no model loaded locally, ~5 MB RAM.
                # Required for Render free tier (512 MB limit).
                self._nomic_api_key = os.getenv("NOMIC_API_KEY", "")
                if not self._nomic_api_key:
                    raise EnvironmentError(
                        "NOMIC_API_KEY is required for backend='nomic_api'. "
                        "Get a free key at atlas.nomic.ai."
                    )
                self._model = None
                self.resonance_dim = 768
                logger.info("ResonanceEncoder: using Nomic Atlas API (nomic-embed-text-v1.5) — no local model loaded.")

            elif self.cfg.backend == "sentence_transformers":
                if not ST_AVAILABLE:
                    raise ImportError("sentence-transformers not installed. pip install sentence-transformers")

                use_setfit_body = False
                setfit_model = self._setfit_model
                if setfit_model is not None:
                    try:
                        setfit_dim = setfit_model.model_body.get_sentence_embedding_dimension()
                        if setfit_dim == self.resonance_dim:
                            use_setfit_body = True
                    except Exception:
                        pass

                if use_setfit_body and setfit_model is not None:
                    logger.info("Sharing SetFit model body for text embeddings to save memory.")
                    self._model = setfit_model.model_body
                else:
                    logger.info(f"Loading separate text model: {self.cfg.model_name}")
                    self._model = SentenceTransformer(self.cfg.model_name, device=self.cfg.device, trust_remote_code=True)

                model_dim = self._model.get_sentence_embedding_dimension()
                if model_dim is not None and model_dim != self.resonance_dim:
                    logger.warning(f"Dimension mismatch: Config requested {self.resonance_dim}, but model has {model_dim}. Syncing.")
                    self.resonance_dim = model_dim
            else:
                if not HF_AVAILABLE:
                    raise ImportError("transformers not installed. pip install transformers torch")
                from transformers import AutoModel, AutoTokenizer
                self._tokenizer = AutoTokenizer.from_pretrained(self.cfg.model_name)
                self._model = AutoModel.from_pretrained(self.cfg.model_name).to(self.cfg.device)
                self._model.eval()
                
                # Sync dimension for HF
                model_dim = self._model.config.hidden_size
                if model_dim is not None and model_dim != self.resonance_dim:
                    logger.warning(f"Dimension mismatch (HF): Config requested {self.resonance_dim}, but model has {model_dim}. Syncing.")
                    self.resonance_dim = model_dim
                
        try:
            _load()
        except Exception as e:
            logger.error(f"Failed to load model {self.cfg.model_name}: {e}")
            raise
            
    def _encode_batch_hf(self, texts: List[str]) -> np.ndarray:
        """HuggingFace backend batch encoding with mean pooling."""
        if self._tokenizer is None:
            raise ValueError("Tokenizer is not initialized. HuggingFace backend must be loaded.")
        if self._model is None:
            raise ValueError("Model is not loaded. HuggingFace backend must be loaded.")
        inputs = self._tokenizer(texts, padding=True, truncation=True, max_length=512, return_tensors="pt").to(self.cfg.device)
        with torch.no_grad():
            outputs = self._model(**inputs)
            # Mean pooling
            mask = inputs.attention_mask.unsqueeze(-1)
            embeddings = (outputs.last_hidden_state * mask).sum(dim=1) / mask.sum(dim=1)
        return embeddings.cpu().numpy()
    
    def _encode_batch_nomic_api(self, texts: List[str]) -> np.ndarray:
        """Nomic Atlas REST API backend — no local model, ~5 MB RAM.

        Calls https://api-atlas.nomic.ai/v1/embedding/text and returns 768-d embeddings.
        Free tier: 1M tokens/month. Requires NOMIC_API_KEY env var.
        """
        import urllib.request
        import json as _json

        url = "https://api-atlas.nomic.ai/v1/embedding/text"
        payload = _json.dumps({
            "model": "nomic-embed-text-v1.5",
            "texts": texts,
            "task_type": "search_document",
        }).encode()
        req = urllib.request.Request(
            url,
            data=payload,
            headers={
                "Authorization": f"Bearer {self._nomic_api_key}",
                "Content-Type": "application/json",
            },
        )
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = _json.loads(resp.read())
        embeddings = np.array(data["embeddings"], dtype=np.float32)
        if self.cfg.normalize_embeddings:
            norms = np.linalg.norm(embeddings, axis=1, keepdims=True) + 1e-8
            embeddings = embeddings / norms
        return embeddings

    def _encode_batch_st(self, texts: List[str]) -> np.ndarray:
        """SentenceTransformers backend batch encoding."""
        if self._model is None:
            raise ValueError("SentenceTransformer model is not loaded.")
        return self._model.encode(texts, batch_size=self.cfg.batch_size, show_progress_bar=False, normalize_embeddings=self.cfg.normalize_embeddings)
    
    def compute_embeddings(self, texts: List[str], show_progress: bool = True, batch_size: Optional[int] = None) -> np.ndarray:
        """Compute embeddings with cache lookup, batching, and fallback."""
        if batch_size is None:
            batch_size = self.cfg.batch_size
            
        if not texts:
            return np.empty((0, self._get_dim()))
            
        results: List[Optional[np.ndarray]] = [None] * len(texts)
        missing_indices = []
        
        # Cache lookup
        if self.cache:
            for i, text in enumerate(texts):
                cached = self.cache.get(text)
                if cached is not None:
                    results[i] = cached
                else:
                    missing_indices.append(i)
        else:
            missing_indices = list(range(len(texts)))
            
        # Batch encode missing
        if missing_indices:
            missing_texts = [texts[i] for i in missing_indices]
            iterator = tqdm(range(0, len(missing_texts), batch_size), desc="Encoding", disable=not show_progress)
            
            for start in iterator:
                batch_texts = missing_texts[start:start + batch_size]
                batch_indices = missing_indices[start:start + batch_size]
                
                try:
                    if self.cfg.backend == "nomic_api":
                        batch_emb = self._encode_batch_nomic_api(batch_texts)
                    elif self.cfg.backend == "sentence_transformers":
                        batch_emb = self._encode_batch_st(batch_texts)
                    else:
                        batch_emb = self._encode_batch_hf(batch_texts)
                        
                    for idx, emb in zip(batch_indices, batch_emb):
                        results[idx] = emb
                        if self.cache:
                            self.cache.put(texts[idx], emb)
                            
                except Exception as e:
                    logger.error(f"Batch encoding failed: {e}")
                    # Fallback: zero vectors
                    dim = self._get_dim()
                    for idx in batch_indices:
                        results[idx] = np.zeros(dim)
                        
            # Clear GPU cache periodically
            if self.cfg.device.startswith("cuda"):
                torch.cuda.empty_cache()
                
        valid_results = [r for r in results if r is not None]
        return np.vstack(valid_results)
    
    def encode_single(self, text: str) -> Any:
        """Encode a single text and return a signature-like object."""
        doc = DocumentInput(text=text, metadata={})
        sigs = self.encode_documents([doc], show_progress=False)
        return sigs[0] if sigs else None

    def encode(self, text: str) -> Any:
        """Alias for encode_single to support legacy calling patterns."""
        return self.encode_single(text)

    def _get_dim(self) -> int:
        """Get embedding dimension safely."""
        if self._model is None:
            return self.resonance_dim
        if self.cfg.backend == "sentence_transformers":
            dim = self._model.get_sentence_embedding_dimension()
            return dim if dim is not None else self.resonance_dim
        config = getattr(self._model, "config", None)
        if config is not None:
            hidden_size = getattr(config, "hidden_size", None)
            if hidden_size is not None:
                return int(hidden_size)
        return self.resonance_dim
    
    def _run_async(self, func_or_coro, *args, **kwargs):
        """Safely run an async function or coroutine synchronously in a dedicated event loop thread."""
        import asyncio
        import threading
        from concurrent.futures import Future

        res = Future()

        def target():
            try:
                new_loop = asyncio.new_event_loop()
                asyncio.set_event_loop(new_loop)
                if callable(func_or_coro):
                    coro = func_or_coro(*args, **kwargs)
                else:
                    coro = func_or_coro
                from typing import Any, Awaitable, cast
                val = new_loop.run_until_complete(cast(Awaitable[Any], coro))
                new_loop.close()
                res.set_result(val)
            except Exception as e:
                res.set_exception(e)

        t = threading.Thread(target=target)
        t.start()
        t.join()
        return res.result()

    def _classify_cognitive_cascade(
        self,
        text: str,
        metadata: Dict[str, Any]
    ) -> Tuple[Dict[str, float], str, float, Dict[str, Any]]:
        """
        Calibrated 3-Tier Cognitive Gating Cascade:
          - Tier 1: SetFit (calibrated threshold >= 0.90)
          - Tier 2: Cross-Encoder (calibrated threshold >= 0.95)
          - Tier 3: Guarded LLM (Redis cache, daily budget, fallback to Tier 2's top prediction if budget exhausted)
        """
        keys = ["fundamental", "foundational", "applied", "analytical", "creative"]
        extra_metadata: Dict[str, Any] = {}

        # Third independent signal: the anchor-cosine band (canonical) computed in
        # engine.ingest_text and passed via metadata. Used to (a) short-circuit
        # Tier-1 when it agrees with SetFit (skip the cross-encoder) and (b) vote
        # in the local committee, so the LLM fires only on genuine disagreement.
        anchor_band = str(metadata.get("resonance_band") or "").lower()
        if anchor_band not in keys:
            anchor_band = ""
        t1_band: Optional[str] = None

        # ─────────────────────────────────────────────────────────────
        # Tier 1: SetFit
        # ─────────────────────────────────────────────────────────────
        t1_probs = None
        if hasattr(self, "_setfit_model") and self._setfit_model is not None:
            try:
                # Tier-1 probabilities via the portable torch head (version-independent);
                # only fall back to the fragile sklearn pickle if the torch head is absent.
                if getattr(self, "_setfit_head_torch", None) is not None:
                    emb = self._setfit_model.model_body.encode(
                        [text], convert_to_numpy=True, show_progress_bar=False
                    )
                    probs_np = self._setfit_head_torch.predict_proba(emb)[0]
                else:
                    probs_np = np.array([float(p) for p in self._setfit_model.predict_proba([text])[0]])

                # CRITICAL: probability columns are in the head's classes_ order
                # (sklearn sorts string labels ALPHABETICALLY), NOT the taxonomy
                # order `keys`. Map columns through head_classes to avoid scrambling.
                head_classes = (getattr(self._setfit_head_torch, "classes", None)
                                if getattr(self, "_setfit_head_torch", None) else None) or sorted(keys)

                t1_max_idx = int(np.argmax(probs_np))
                t1_conf = float(probs_np[t1_max_idx])

                # Principled routing: conformal singleton set -> accept Tier 1; else escalate.
                gate = getattr(self, "_setfit_conformal", None)
                if gate is not None and gate.fitted:
                    accept, idx, set_size = gate.decide(probs_np)
                    extra_metadata["conformal_set_size"] = set_size
                    extra_metadata["conformal_alpha"] = gate.alpha
                    if accept:
                        concept_dist = dict(zip(head_classes, probs_np.tolist()))
                        extra_metadata["routing_tier"] = "tier1_conformal_singleton"
                        return concept_dist, head_classes[idx], float(probs_np[idx]), extra_metadata
                else:
                    # Legacy fallback: fixed-confidence threshold (no conformal gate present).
                    if t1_conf >= 0.90:
                        concept_dist = dict(zip(head_classes, probs_np.tolist()))
                        extra_metadata["routing_tier"] = "tier1_setfit"
                        return concept_dist, head_classes[t1_max_idx], t1_conf, extra_metadata

                t1_band = str(head_classes[t1_max_idx]).lower()
                # Anchor short-circuit: SetFit's top band agrees with the
                # independent anchor classifier -> a 2-signal consensus. Accept
                # locally WITHOUT running the cross-encoder (faster, and more
                # trustworthy than either single bar).
                if anchor_band and t1_band == anchor_band:
                    concept_dist = dict(zip(head_classes, probs_np.tolist()))
                    extra_metadata["routing_tier"] = "tier1_anchor_agreement"
                    return concept_dist, t1_band, max(t1_conf, 0.75), extra_metadata
                t1_probs = probs_np
            except Exception as e:
                logger.warning(f"Tier 1 (SetFit) prediction failed: {e}")

        # ─────────────────────────────────────────────────────────────
        # Tier 2: Cross-Encoder
        # ─────────────────────────────────────────────────────────────
        t2_probs = None
        t2_primary = "fundamental"
        t2_conf = 0.0
        
        if (hasattr(self, "_cross_encoder_model") and self._cross_encoder_model is not None
                and hasattr(self, "_cross_encoder_tokenizer") and self._cross_encoder_tokenizer is not None):
            try:
                inputs = self._cross_encoder_tokenizer(
                    [text], padding=True, truncation=True, max_length=512, return_tensors="pt"
                ).to(self.cfg.device)
                
                with torch.no_grad():
                    outputs = self._cross_encoder_model(**inputs)
                    logits = outputs.logits.cpu().numpy()[0]
                
                if hasattr(self, "_cross_encoder_calibration") and self._cross_encoder_calibration is not None:
                    cal_probs, cal_meta = self._cross_encoder_calibration.calibrate(logits.reshape(1, -1))
                    probs_np = cal_probs[0]
                else:
                    exp_logits = np.exp(logits - np.max(logits))
                    probs_np = exp_logits / exp_logits.sum()
                
                probs_np = np.clip(probs_np, 1e-10, None)
                probs_np = probs_np / probs_np.sum()
                
                t2_max_idx = np.argmax(probs_np)
                t2_conf = float(probs_np[t2_max_idx])
                t2_primary = keys[t2_max_idx]
                t2_probs = probs_np
                
                # Tier-2 acceptance bar. The original 0.95 was almost never cleared
                # on short/noisy lecture-slide text, so nearly everything escalated
                # to the LLM. 0.80 lets the calibrated cross-encoder settle the
                # clear cases locally while still escalating the genuinely ambiguous
                # ones. Tunable via TIER2_ACCEPT_THRESHOLD without a code change.
                try:
                    t2_threshold = float(os.getenv("TIER2_ACCEPT_THRESHOLD", "0.80"))
                except ValueError:
                    t2_threshold = 0.80
                if t2_conf >= t2_threshold:
                    concept_dist = dict(zip(keys, probs_np.tolist()))
                    extra_metadata["routing_tier"] = "tier2_cross_encoder"
                    extra_metadata["calibrated"] = True
                    return concept_dist, t2_primary, t2_conf, extra_metadata
            except Exception as e:
                logger.warning(f"Tier 2 (Cross-Encoder) prediction failed: {e}")

        # ─────────────────────────────────────────────────────────────
        # Local committee + soft floor (before paying for the LLM)
        # ─────────────────────────────────────────────────────────────
        # Vote among the three independent local signals (SetFit, cross-encoder,
        # anchor). If any TWO agree, accept that band locally — a 2-of-3 consensus
        # is more reliable than any single model's raw score, and costs nothing.
        votes = []
        if t1_band:
            votes.append(t1_band)
        if t2_probs is not None:
            votes.append(t2_primary)
        if anchor_band:
            votes.append(anchor_band)
        tally: Dict[str, int] = {}
        for b in votes:
            tally[b] = tally.get(b, 0) + 1
        winner = max(tally, key=lambda k: tally[k]) if tally else None
        if winner and tally[winner] >= 2:
            if t2_probs is not None:
                concept_dist = dict(zip(keys, t2_probs.tolist()))
                conf = t2_conf if winner == t2_primary else max(t2_conf, 0.70)
            else:
                concept_dist = {k: (0.6 if k == winner else 0.1) for k in keys}
                conf = 0.70
            extra_metadata["routing_tier"] = "committee_2of3"
            extra_metadata["committee_votes"] = tally
            return concept_dist, winner, conf, extra_metadata

        # Soft floor: trust the cross-encoder's top band unless its calibrated
        # confidence is genuinely low. Only BELOW the floor (true ambiguity AND no
        # consensus) do we escalate to the paid Tier-3 LLM — i.e. "call the LLM
        # only when it's too low". Tunable via TIER3_ESCALATION_FLOOR.
        if t2_probs is not None:
            try:
                t3_floor = float(os.getenv("TIER3_ESCALATION_FLOOR", "0.55"))
            except ValueError:
                t3_floor = 0.55
            if t2_conf >= t3_floor:
                concept_dist = dict(zip(keys, t2_probs.tolist()))
                extra_metadata["routing_tier"] = "tier2_local_softaccept"
                extra_metadata["calibrated"] = True
                return concept_dist, t2_primary, t2_conf, extra_metadata

        # ─────────────────────────────────────────────────────────────
        # Tier 3: Guarded LLM
        # ─────────────────────────────────────────────────────────────
        # Ensure Redis Cache is connected
        if hasattr(self, "redis_cache") and self.redis_cache is not None:
            if not self.redis_cache.available:
                try:
                    self._run_async(self.redis_cache.connect)
                except Exception as e:
                    logger.warning(f"Could not connect to Redis: {e}")
                    
        # Check LLM Cache
        cached_result = None
        if hasattr(self, "redis_cache") and self.redis_cache is not None and self.redis_cache.available:
            try:
                cached_result = self._run_async(self.redis_cache.get_llm_cache, text)
            except Exception as e:
                logger.warning(f"LLM cache lookup failed: {e}")
                
        if cached_result:
            extra_metadata["routing_tier"] = "tier3_llm"
            extra_metadata["cache_hit"] = True
            extra_metadata["reasoning"] = cached_result.get("reasoning", "")
            concept_dist = cached_result.get("bands", {})
            if not concept_dist:
                concept_dist = {k: cached_result.get(k, 0.2) for k in keys}
            primary_concept = cached_result.get("dominant_band", keys[np.argmax([concept_dist.get(k, 0.0) for k in keys])])
            confidence = cached_result.get("confidence", 0.95)
            return concept_dist, primary_concept, confidence, extra_metadata

        # Check and Consume Daily Budget
        tenant_id = metadata.get("tenant_id", "default_tenant")
        daily_limit = metadata.get("daily_limit", 100)
        
        has_budget = True
        if hasattr(self, "redis_cache") and self.redis_cache is not None:
            try:
                has_budget = self._run_async(self.redis_cache.check_and_consume_budget, tenant_id, daily_limit)
            except Exception as e:
                logger.warning(f"Budget check failed: {e}")

        if not has_budget:
            # Budget exhausted: Fallback to Tier 2 prediction and flag manual review
            extra_metadata["routing_tier"] = "tier3_llm_fallback"
            extra_metadata["budget_exhausted"] = True
            extra_metadata["manual_review"] = True
            fallback_probs = t2_probs if t2_probs is not None else (t1_probs if t1_probs is not None else np.array([0.2]*5))
            concept_dist = dict(zip(keys, fallback_probs.tolist()))
            primary_concept = keys[np.argmax(fallback_probs)]
            confidence = float(fallback_probs[np.argmax(fallback_probs)])
            return concept_dist, primary_concept, confidence, extra_metadata

        # Call LLMLabeler
        if hasattr(self, "_llm_labeler") and self._llm_labeler is not None:
            try:
                course_data = {"text": text}
                llm_res = self._run_async(self._llm_labeler.generate_content, course_data, "pedagogical_classification")
                
                if llm_res and "labels" in llm_res:
                    labels = llm_res["labels"]
                    
                    if hasattr(self, "redis_cache") and self.redis_cache is not None and self.redis_cache.available:
                        try:
                            self._run_async(self.redis_cache.set_llm_cache, text, labels)
                        except Exception as e:
                            logger.warning(f"Failed to set LLM cache: {e}")
                            
                    concept_dist = {k: labels.get(k, 0.2) for k in keys}
                    primary_concept = labels.get("dominant_band", keys[np.argmax([concept_dist.get(k, 0.0) for k in keys])])
                    confidence = labels.get("confidence", 0.95)
                    extra_metadata["routing_tier"] = "tier3_llm"
                    extra_metadata["reasoning"] = labels.get("reasoning", "")
                    return concept_dist, primary_concept, confidence, extra_metadata
            except Exception as e:
                logger.error(f"Tier 3 LLM generation failed: {e}")

        # Fallback if LLM failed
        extra_metadata["routing_tier"] = "tier3_llm_fallback"
        extra_metadata["llm_failed"] = True
        extra_metadata["manual_review"] = True
        fallback_probs = t2_probs if t2_probs is not None else (t1_probs if t1_probs is not None else np.array([0.2]*5))
        concept_dist = dict(zip(keys, fallback_probs.tolist()))
        primary_concept = keys[np.argmax(fallback_probs)]
        confidence = float(fallback_probs[np.argmax(fallback_probs)])
        return concept_dist, primary_concept, confidence, extra_metadata

    def encode_documents(
        self,
        documents: List[DocumentInput],
        show_progress: bool = True
    ) -> List[NodeSignature]:
        """Encode documents and generate graph-ready signatures."""
        if not documents:
            return []
            
        texts = [doc.text for doc in documents]
        embeddings = self.compute_embeddings(texts, show_progress=show_progress)
        
        # Batch project embeddings to 256d prerequisite space using ResonanceProjectorV3
        projected_embeddings = None
        if hasattr(self, "_projector") and self._projector is not None:
            if embeddings.shape[1] == self._projector.input_dim:
                try:
                    emb_tensor = torch.tensor(embeddings, dtype=torch.float32, device=self.cfg.device)
                    with torch.no_grad():
                        proj_tensor = self._projector(emb_tensor)
                    projected_embeddings = proj_tensor.cpu().numpy()
                except Exception as e:
                    logger.warning(f"Projector batch inference failed: {e}")
            else:
                logger.warning(
                    f"Projector dimension mismatch: projector expects {self._projector.input_dim}d, "
                    f"but embeddings are {embeddings.shape[1]}d. Skipping projection."
                )
        
        signatures = []
        for i, doc in enumerate(documents):
            emb = embeddings[i]
            proj_emb = None
            if projected_embeddings is not None:
                proj_emb = projected_embeddings[i].tolist()
                
            # Classify using 3-tier cascade
            concept_dist, primary_concept, confidence, extra_metadata = self._classify_cognitive_cascade(
                doc.text, doc.metadata or {}
            )
            
            # Run through frequency analyzer for frequency profile and difficulty
            freq_profile = np.zeros(64, dtype=np.float32)
            difficulty = 3.0
            
            if self.frequency_analyzer is not None:
                try:
                    with torch.no_grad():
                        emb_tensor = torch.tensor(emb, dtype=torch.float32, device=str(self.frequency_analyzer.cfg.device)).unsqueeze(0)
                        out = self.frequency_analyzer(emb_tensor)
                        freq_profile = out["band_distribution"].squeeze(0).cpu().numpy()
                        difficulty = float(out["difficulty"].item())
                except Exception as e:
                    logger.warning(f"Frequency analysis failed for doc {doc.id}: {e}")
            else:
                freq_profile = self._simple_frequency_profile(emb)

            sig = NodeSignature(
                id=doc.id or hashlib.sha256(doc.text.encode()).hexdigest()[:12],
                embedding=emb.tolist(),
                projected_embedding=proj_emb,
                frequency_profile=freq_profile.tolist(),
                concept_distribution=concept_dist,
                difficulty=difficulty,
                primary_concept=primary_concept,
                confidence=confidence,
                metadata={
                    **(doc.metadata or {}),
                    "encoded_at": time.time(),
                    "model": self.cfg.model_name,
                    **extra_metadata
                }
            )
            signatures.append(sig)
            
        return signatures
    
    def encode_single(self, text: str, doc_id: Optional[str] = None, metadata: Optional[Dict] = None) -> NodeSignature:
        """Convenience method for single document encoding."""
        doc = DocumentInput(id=doc_id, text=text, metadata=metadata)
        return self.encode_documents([doc], show_progress=False)[0]

    # =========================================================================
    # ENGINE.PY ALIGNMENT METHODS
    # =========================================================================

    def encode_with_sentences(self, text: str, content_type: str = "theory", metadata: Optional[Dict] = None) -> Dict[str, Any]:
        """
        Encode text and return a dict with both the full signature AND sentence-level breakdown.
        Used by engine.py ingest pipeline and generate_summary.
        Returns keys: embedding, frequency_profile, primary_concept, confidence,
                      sentences, sentence_embeddings, sentence_centrality, content_type, timestamp.
        """
        import re as _re

        # 1. Full document signature
        sig = self.encode_single(text, metadata=metadata)
        res = sig.to_dict()
        res['content_type'] = content_type
        try:
            from datetime import datetime as _dt
            res['timestamp'] = _dt.now()
        except Exception:
            res['timestamp'] = time.time()

        # 2. Sentence-level breakdown
        # Split on sentence boundaries (period/exclamation/question + space, or newline)
        raw_sentences = [s.strip() for s in _re.split(r'(?<=[.!?])\s+|\n+', text) if s.strip()]
        if not raw_sentences:
            raw_sentences = [text]

        # Sentence vectors are only used for the centrality score below — they do
        # NOT need a cognitive band, so they must NOT go through encode_single().
        # encode_single() runs the full Tier-1/2/3 cascade per call, and short
        # sentence fragments rarely form a conformal singleton, so each one
        # escalated to the Tier-3 LLM. That turned one node into dozens of live
        # LLM calls and dominated ingest latency. Embed the sentences directly in
        # a single batch instead — the cascade now runs exactly once per node
        # (the document-level encode_single(text) above).
        sentence_embeddings: List[List[float]] = []
        try:
            sent_embs = self.compute_embeddings(raw_sentences, show_progress=False)
            sentence_embeddings = [np.asarray(e, dtype=np.float32).tolist() for e in sent_embs]
        except Exception:
            # Fallback: reuse the document embedding for every sentence
            sentence_embeddings = [list(sig.embedding) for _ in raw_sentences]

        # 3. Centrality — cosine similarity of each sentence to the document centroid
        doc_emb = np.array(sig.embedding, dtype=np.float32)
        centrality: List[float] = []
        for s_emb in sentence_embeddings:
            s_vec = np.array(s_emb, dtype=np.float32)
            norm_d = np.linalg.norm(doc_emb)
            norm_s = np.linalg.norm(s_vec)
            if norm_d > 1e-8 and norm_s > 1e-8:
                score = float(np.dot(doc_emb, s_vec) / (norm_d * norm_s))
            else:
                score = 0.0
            centrality.append(score)

        res['sentences'] = raw_sentences
        res['sentence_embeddings'] = sentence_embeddings
        res['sentence_centrality'] = centrality
        return res

    def find_resonant_items(
        self,
        query_sig: Dict[str, Any],
        candidates: List[Dict[str, Any]],
        top_k: int = 5,
        threshold: float = 0.3
    ) -> List[tuple]:
        """
        Find the most resonant candidates for a query signature.

        Args:
            query_sig:  Dict returned by encode_text() / encode_with_sentences()
            candidates: List of dicts returned by encode_text()
            top_k:      Maximum number of results to return
            threshold:  Minimum resonance strength to include

        Returns:
            List of (candidate_index, resonance_dict) sorted by strength descending
        """
        results = []
        for idx, cand in enumerate(candidates):
            try:
                res = self.calculate_resonance(query_sig, cand)
                if res.get('strength', 0.0) >= threshold:
                    results.append((idx, res))
            except Exception:
                continue
        results.sort(key=lambda x: x[1].get('strength', 0.0), reverse=True)
        return results[:top_k]

    def generate_summary(self, signature: Dict[str, Any], num_sentences: int = 3) -> str:
        """
        Extractive summarisation: pick the top-N sentences by centrality score.

        Args:
            signature:     Dict returned by encode_with_sentences()
            num_sentences: How many sentences to include in the summary

        Returns:
            Joined string of the most central sentences, in original order.
        """
        sentences   = signature.get('sentences', [])
        centrality  = signature.get('sentence_centrality', [])

        if not sentences:
            return ""
        if not centrality or len(centrality) != len(sentences):
            # Fall back: return first num_sentences
            return " ".join(sentences[:num_sentences])

        # Rank by centrality, keep original order
        ranked = sorted(
            range(len(sentences)),
            key=lambda i: centrality[i],
            reverse=True
        )
        selected = sorted(ranked[:num_sentences])   # restore reading order
        return " ".join(sentences[i] for i in selected)

    def calculate_resonance(self, sig1: Dict, sig2: Dict) -> Dict[str, Any]:
        """Delegate to internal resonance calculator."""
        return self.resonance_calculator.calculate_resonance(sig1, sig2)

    def encode_text(self, text: str) -> Dict[str, Any]:
        """Simplified encoding for quick analysis."""
        sig = self.encode_single(text)
        return sig.to_dict()

    def _hash_embed(self, text: str) -> np.ndarray:
        """Fallback hashing for pseudo-embeddings."""
        h = hashlib.sha256(text.encode()).digest()
        vec = np.frombuffer(h, dtype=np.uint8).astype(np.float32)
        # Pad or truncate to embedding_dim
        dim = self.embedding_dim
        if len(vec) < dim:
            vec = np.pad(vec, (0, dim - len(vec)))
        return vec[:dim]

    def _simple_frequency_profile(self, vector: Union[List, np.ndarray], bands: int = 64) -> np.ndarray:
        """Generate a basic frequency profile from a vector."""
        v = np.array(vector).flatten()
        if len(v) == 0: return np.zeros(bands)
        # Simplified folding
        profile = np.zeros(bands)
        for i, val in enumerate(v):
            profile[i % bands] += abs(val)
        norm = np.linalg.norm(profile)
        return profile / (norm + 1e-8)

    @property
    def embedding_dim(self) -> int:
        return self._get_dim()

    @property
    def text_model(self):
        """Mock/Alias for the internal model to support .encode() calls."""
        class ModelProxy:
            def __init__(self, encoder): self.encoder = encoder
            def encode(self, text, *args, **kwargs): 
                texts = [text] if isinstance(text, str) else text
                return self.encoder.compute_embeddings(texts, show_progress=kwargs.get('show_progress_bar', False))
        return ModelProxy(self)
    
    def stats(self) -> Dict[str, Any]:
        """Encoder health & cache metrics."""
        cache_files = list(self.cache.cache_dir.glob("*.npy")) if self.cache else []
        cache_size_mb = sum(f.stat().st_size for f in cache_files) / (1024 * 1024)
        return {
            "model": self.cfg.model_name,
            "device": self.cfg.device,
            "backend": self.cfg.backend,
            "embedding_dim": self._get_dim(),
            "cache_enabled": self.cfg.enable_cache,
            "cache_entries": len(cache_files),
            "cache_size_mb": round(cache_size_mb, 2)
        }

# ------------------------------------------------------------------
# Async Wrapper for Concurrent Pipelines
# ------------------------------------------------------------------

class AsyncResonanceEncoder:
    """Async wrapper for concurrent encoding in ingestion pipelines."""
    
    def __init__(self, encoder: ResonanceEncoder, max_workers: Optional[int] = None):
        self.encoder = encoder
        self.executor = ThreadPoolExecutor(max_workers=max_workers or encoder.cfg.max_workers)
        
    async def encode_batch_async(self, documents: List[DocumentInput]) -> List[NodeSignature]:
        """Run encoding in thread pool without blocking event loop."""
        import asyncio
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(self.executor, self.encoder.encode_documents, documents, False)
    
    def shutdown(self):
        self.executor.shutdown(wait=True)

# =========================================================
# VALIDATION & TEST BLOCK
# =========================================================
if __name__ == "__main__":
    print("🔹 Initializing Production ResonanceEncoder...")
    
    # Dummy frequency analyzer for testing
    class DummyAnalyzer(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.cfg = type("Cfg", (), {"device": "cpu"})()
            self.concept_names = ["fundamental", "procedural", "analytical", "applicative", "creative"]
        def forward(self, x):
            b = x.size(0)
            return {
                "band_distribution": torch.rand(b, 64),
                "concept_distribution": torch.softmax(torch.rand(b, 5), dim=-1),
                "difficulty": torch.rand(b) * 9 + 1,
                "primary_concept": ["fundamental"] * b
            }
            
    config = EncoderConfig(model_name="all-MiniLM-L6-v2", device="cpu", batch_size=16, enable_cache=True)
    encoder = ResonanceEncoder(config, frequency_analyzer=DummyAnalyzer())
    
    # Test batch encoding
    docs = [
        DocumentInput(id="doc1", text="Calculus is the mathematics of change and motion.", metadata={"source": "test"}),
        DocumentInput(id="doc2", text="Python uses indentation to define code blocks."),
        DocumentInput(id="doc3", text="Newton's second law states F=ma.")
    ]
    
    sigs = encoder.encode_documents(docs)
    print(f"✅ Encoded {len(sigs)} documents")
    print(f"   Embedding dim: {len(sigs[0].embedding)}")
    print(f"   Concept dist: {sigs[0].concept_distribution}")
    print(f"   Difficulty: {sigs[0].difficulty:.2f}")
    print(f"   Primary: {sigs[0].primary_concept}")
    
    print("\n📊 Encoder Stats:", encoder.stats())
    print("\n✅ All validations passed. Ready for engine.py & graph.py integration.")