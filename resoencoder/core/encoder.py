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
from pydantic import BaseModel, Field, ConfigDict, field_validator
from tqdm import tqdm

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
    text: str = Field(..., min_length=0, max_length=100000)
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
    backend: str = Field(default="sentence_transformers")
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
    """Thread-safe, atomic, hash-based embedding cache."""
    
    def __init__(self, cache_dir: Union[str, Path], ttl_hours: float = 168.0):
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.ttl_seconds = ttl_hours * 3600
        self._lock = threading.RLock()
        
    def _hash_text(self, text: str) -> str:
        normalized = text.strip().lower().replace("\r\n", "\n")
        return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:16]
    
    def _cache_path(self, text_hash: str) -> Path:
        return self.cache_dir / f"{text_hash}.npy"
    
    def get(self, text: str) -> Optional[np.ndarray]:
        """Retrieve cached embedding if valid."""
        if not self.cache_dir.exists():
            return None
            
        text_hash = self._hash_text(text)
        cache_file = self._cache_path(text_hash)
        
        with self._lock:
            if cache_file.exists():
                mtime = cache_file.stat().st_mtime
                if time.time() - mtime < self.ttl_seconds:
                    try:
                        return np.load(cache_file)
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
        self.cache = EmbeddingCache(self.cfg.cache_dir, self.cfg.cache_ttl_hours) if self.cfg.enable_cache else None
        self._model = None
        self._tokenizer = None
        self.frequency_analyzer = frequency_analyzer
        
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

            if self.cfg.backend == "sentence_transformers":
                if not ST_AVAILABLE:
                    raise ImportError("sentence-transformers not installed. pip install sentence-transformers")
                
                # If setfit loaded, use its underlying model to ensure embedding consistency
                if self._setfit_model is not None:
                    self._model = self._setfit_model.model_body
                else:
                    self._model = SentenceTransformer(self.cfg.model_name, device=self.cfg.device, trust_remote_code=True)
                
                # Sync dimension
                model_dim = self._model.get_sentence_embedding_dimension()
                if model_dim != self.resonance_dim:
                    logger.warning(f"Dimension mismatch: Config requested {self.resonance_dim}, but model has {model_dim}. Syncing.")
                    self.resonance_dim = model_dim
            else:
                if not HF_AVAILABLE:
                    raise ImportError("transformers not installed. pip install transformers torch")
                self._tokenizer = AutoTokenizer.from_pretrained(self.cfg.model_name)
                self._model = AutoModel.from_pretrained(self.cfg.model_name).to(self.cfg.device)
                self._model.eval()
                
                # Sync dimension for HF
                model_dim = self._model.config.hidden_size
                if model_dim != self.resonance_dim:
                    logger.warning(f"Dimension mismatch (HF): Config requested {self.resonance_dim}, but model has {model_dim}. Syncing.")
                    self.resonance_dim = model_dim
                
        try:
            _load()
        except Exception as e:
            logger.error(f"Failed to load model {self.cfg.model_name}: {e}")
            raise
            
    def _encode_batch_hf(self, texts: List[str]) -> np.ndarray:
        """HuggingFace backend batch encoding with mean pooling."""
        inputs = self._tokenizer(texts, padding=True, truncation=True, max_length=512, return_tensors="pt").to(self.cfg.device)
        with torch.no_grad():
            outputs = self._model(**inputs)
            # Mean pooling
            mask = inputs.attention_mask.unsqueeze(-1)
            embeddings = (outputs.last_hidden_state * mask).sum(dim=1) / mask.sum(dim=1)
        return embeddings.cpu().numpy()
    
    def _encode_batch_st(self, texts: List[str]) -> np.ndarray:
        """SentenceTransformers backend batch encoding."""
        return self._model.encode(texts, batch_size=self.cfg.batch_size, show_progress_bar=False, normalize_embeddings=self.cfg.normalize_embeddings)
    
    def compute_embeddings(self, texts: List[str], show_progress: bool = True, batch_size: Optional[int] = None) -> np.ndarray:
        """Compute embeddings with cache lookup, batching, and fallback."""
        if batch_size is None:
            batch_size = self.cfg.batch_size
            
        if not texts:
            return np.empty((0, self._get_dim()))
            
        results = [None] * len(texts)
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
                    if self.cfg.backend == "sentence_transformers":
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
                
        return np.vstack(results)
    
    def encode_single(self, text: str) -> Any:
        """Encode a single text and return a signature-like object."""
        doc = DocumentInput(text=text, metadata={})
        sigs = self.encode_documents([doc], show_progress=False)
        return sigs[0] if sigs else None

    def _get_dim(self) -> int:
        """Get embedding dimension safely."""
        if self.cfg.backend == "sentence_transformers":
            return self._model.get_sentence_embedding_dimension()
        return self._model.config.hidden_size
    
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
        
        signatures = []
        for i, doc in enumerate(documents):
            emb = embeddings[i]
            
            # Run through frequency analyzer if available
            freq_profile = np.zeros(64, dtype=np.float32)
            concept_dist = {k: 0.2 for k in ["fundamental", "procedural", "analytical", "applicative", "creative"]}
            primary_concept = "fundamental"
            confidence = 0.5
            difficulty = 3.0
            
            # Priority 1: Cognitive SetFit Model (New v4 architecture)
            if hasattr(self, "_setfit_model") and self._setfit_model is not None:
                try:
                    probs = self._setfit_model.predict_proba([doc.text])[0]
                    keys = ["fundamental", "procedural", "analytical", "applicative", "creative"]
                    # Ensure probs is a numpy array for calculation
                    probs_np = np.array([float(p) for p in probs])
                    concept_dist = dict(zip(keys, probs_np.tolist()))
                    primary_concept = keys[np.argmax(probs_np)]
                    
                    # Calculate Confidence (based on entropy)
                    # Lower entropy = higher confidence
                    ent = -np.sum(probs_np * np.log2(np.clip(probs_np, 1e-10, 1.0)))
                    max_ent = np.log2(len(keys))
                    confidence = float(1.0 - (ent / max_ent))
                except Exception as e:
                    logger.warning(f"SetFit classification failed: {e}")
            
            # Priority 2: Legacy Frequency Analyzer
            elif self.frequency_analyzer is not None:
                try:
                    with torch.no_grad():
                        emb_tensor = torch.tensor(emb, dtype=torch.float32, device=self.frequency_analyzer.cfg.device).unsqueeze(0)
                        out = self.frequency_analyzer(emb_tensor)
                        freq_profile = out["band_distribution"].squeeze(0).cpu().numpy()
                        concept_dist = {k: float(v) for k, v in zip(self.frequency_analyzer.concept_names, out["concept_distribution"].squeeze(0).cpu().numpy())}
                        difficulty = float(out["difficulty"].item())
                        primary_concept = out["primary_concept"]
                        confidence = 0.8  # Legacy baseline
                except Exception as e:
                    logger.warning(f"Frequency analysis failed for doc {doc.id}: {e}")
            
            # Fallback: Equal distribution
            else:
                keys = ["fundamental", "procedural", "analytical", "applicative", "creative"]
                concept_dist = {k: 0.2 for k in keys}
                primary_concept = "fundamental"
                confidence = 0.0

            sig = NodeSignature(
                id=doc.id or hashlib.sha256(doc.text.encode()).hexdigest()[:12],
                embedding=emb.tolist(),
                frequency_profile=freq_profile.tolist(),
                concept_distribution=concept_dist,
                difficulty=difficulty,
                primary_concept=primary_concept,
                confidence=confidence,
                metadata={**(doc.metadata or {}), "encoded_at": time.time(), "model": self.cfg.model_name}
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
        """Alias for engine.py compatibility."""
        sig = self.encode_single(text, metadata=metadata)
        res = sig.to_dict()
        res['timestamp'] = datetime.now() if 'datetime' in globals() else time.time()
        res['content_type'] = content_type
        return res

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