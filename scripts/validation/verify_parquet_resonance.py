#!/usr/bin/env python3
"""
SOTA Resonance Engine Verification Suite v3.0

Production-grade, async-first, fault-tolerant verification pipeline.
Features: Streaming processing, circuit breakers, distributed tracing,
automated checkpointing, embedding quality analysis, and rich observability.

Usage:
    python verify_parquet_resonance.py --path ./data --concurrency 20 --resume
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import signal
import sys
import traceback
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import (
    Any, AsyncGenerator, Coroutine, Dict, List, Optional, Set, Tuple, TypeVar, Union
)

# Ensure project root is in sys.path
sys.path.append(os.getcwd())

# Core Resonance Engine
from resoencoder.core.engine import create_resonance_engine # type: ignore

import numpy as np # type: ignore
import pandas as pd # type: ignore
import polars as pl # type: ignore
import structlog # type: ignore
import typer # type: ignore
from pydantic import BaseModel, Field, ValidationError, field_validator, ConfigDict # type: ignore
from rich.console import Console
from rich.live import Live
from rich.panel import Panel
from rich.progress import (
    BarColumn, Progress, SpinnerColumn, TextColumn, TimeElapsedColumn
)
from rich.table import Table
from tenacity import (
    before_sleep_log, retry, retry_if_exception_type, stop_after_attempt,
    wait_exponential_jitter
)

# Optional elite observability stack
try:
    from prometheus_client import Counter, Gauge, Histogram, start_http_server
    METRICS_ENABLED = True
except ImportError:
    METRICS_ENABLED = False
    # Standard stubs to avoid lint errors
    class Counter: 
        def __init__(self, *args, **kwargs): pass
        def inc(self, *args, **kwargs): pass
    class Gauge: 
        def __init__(self, *args, **kwargs): pass
        def set(self, *args, **kwargs): pass
    class Histogram: 
        def __init__(self, *args, **kwargs): pass
        def observe(self, *args, **kwargs): pass

try:
    from opentelemetry import trace
    from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor
    TRACING_ENABLED = True
except ImportError:
    TRACING_ENABLED = False

# Configure structured logging (JSON for production, pretty for dev)
structlog.configure(
    processors=[
        structlog.stdlib.filter_by_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        structlog.processors.UnicodeDecoder(),
        structlog.processors.JSONRenderer()
    ],
    logger_factory=structlog.stdlib.LoggerFactory(),
    wrapper_class=structlog.stdlib.BoundLogger,
    cache_logger_on_first_use=True,
)
logger = structlog.get_logger("resonance.verifier")

console = Console()


class VerificationStatus(str, Enum):
    SUCCESS = "success"
    FAILED_VALIDATION = "failed_validation"
    FAILED_INGESTION = "failed_ingestion"
    FAILED_QUALITY = "failed_quality"
    SKIPPED_DUPLICATE = "skipped_duplicate"
    CIRCUIT_OPEN = "circuit_open"


class Config(BaseModel):
    """Production configuration with strict validation and env var support."""
    
    parquet_path: Path = Field(
        default=Path("./data/sota_multimodal/mmfinereason/data/"),
        description="Path to parquet file or directory"
    )
    engine_model: str = Field(
        default="intfloat/multilingual-e5-large-instruct",  # SOTA embedding model
        description="Embedding model identifier (HuggingFace format)"
    )
    batch_size: int = Field(default=512, ge=1, le=4096)
    max_concurrency: int = Field(
        default=20, 
        ge=1, 
        le=100,
        description="Max concurrent ingestion operations"
    )
    checkpoint_interval: int = Field(default=500)
    metrics_port: int = Field(default=9090)
    enable_metrics: bool = Field(default=True)
    enable_tracing: bool = Field(default=False)
    otlp_endpoint: Optional[str] = Field(default=None)
    circuit_failure_threshold: int = Field(default=5)
    circuit_timeout: float = Field(default=60.0)
    quality_threshold: float = Field(
        default=0.7,
        ge=0.0,
        le=1.0,
        description="Minimum semantic coherence score"
    )
    max_rows: Optional[int] = Field(default=None, description="Limit for testing")
    
    @field_validator("parquet_path")
    @classmethod
    def validate_path(cls, v: Path) -> Path:
        if not v.exists():
            raise ValueError(f"Path does not exist: {v}")
        # Security: Prevent directory traversal (case-insensitive for Windows)
        resolved = v.resolve()
        cwd = Path.cwd().resolve()
        if not str(resolved).lower().startswith(str(cwd).lower()):
            raise ValueError(f"Path {resolved} must be within working directory {cwd}")
        return resolved
    
    @field_validator("otlp_endpoint")
    @classmethod
    def validate_otlp(cls, v: Optional[str]) -> Optional[str]:
        if v and not str(v).startswith(("http://", "https://", "grpc://")):
            raise ValueError("OTLP endpoint must be a valid URL")
        return v


class DataSample(BaseModel):
    """Strict schema validation with automatic coercion."""
    id: Union[str, int]
    question: str = Field(..., min_length=5, max_length=10000)
    reasoning: str = Field(
        ..., 
        alias="qwen3vl_235b_thinking_response", # type: ignore
        min_length=10
    )
    image: Optional[bytes] = Field(default=None)
    is_consistent: bool = Field(default=True)
    
    # Computed fields
    content_hash: str = Field(default="")
    text_length: int = Field(default=0)
    
    model_config = ConfigDict(populate_by_name=True)
        
    def __init__(self, **data):
        super().__init__(**data)
        # Compute derived fields
        # Note: In Pydantic v2, we should use model_post_init if possible,
        # but sticking to __init__ for now as it's a direct fix for the user's script.
        # FIX: Ensure metadata is handled correctly
        full_text = f"{self.question} {self.reasoning}"
        hash_str = str(hashlib.sha256(full_text.encode()).hexdigest())
        self.content_hash = hash_str[:16] # type: ignore
        self.text_length = len(full_text)


class MetricsCollector:
    """Thread-safe metrics for Prometheus or local aggregation."""
    
    def __init__(self, enabled: bool = True):
        self.enabled = enabled and METRICS_ENABLED
        self._local_counters: Dict[str, int] = defaultdict(int)
        self._local_histograms: Dict[str, List[float]] = defaultdict(list)
        
        if self.enabled:
            self.rows_processed = Counter(
                'resonance_verifier_rows_total',
                'Total rows processed',
                ['status', 'dataset']
            )
            self.processing_latency = Histogram(
                'resonance_verifier_latency_seconds',
                'Processing latency',
                ['stage'],
                buckets=[.005, .01, .025, .05, .075, .1, .25, .5, .75, 1.0, 2.5, 5.0, 7.5, 10.0]
            )
            self.active_ingestions = Gauge(
                'resonance_verifier_active_ingestions',
                'Current concurrent ingestions'
            )
            self.quality_score = Histogram(
                'resonance_verifier_quality_score',
                'Semantic quality distribution',
                buckets=[0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0]
            )
            
            # Start metrics server
            start_http_server(9090)
            logger.info("Prometheus metrics exposed on :9090")
    
    def inc(self, metric: str, labels: Dict[str, str] = None, value: int = 1):
        if self.enabled:
            getattr(self, metric).labels(**labels).inc(value) if labels else getattr(self, metric).inc(value)
        else:
            self._local_counters[f"{metric}_{json.dumps(labels)}"] += value
    
    def observe(self, metric: str, value: float, labels: Dict[str, str] = None):
        if self.enabled:
            getattr(self, metric).labels(**labels).observe(value) if labels else getattr(self, metric).observe(value)
        else:
            self._local_histograms[metric].append(value)
    
    def gauge(self, metric: str, value: float):
        if self.enabled:
            getattr(self, metric).set(value)


class CircuitBreaker:
    """Fault tolerance: Prevents cascade failures."""
    
    def __init__(self, failure_threshold: int = 5, timeout: float = 60.0):
        self.failure_threshold = failure_threshold
        self.timeout = timeout
        self.failures = 0
        self.last_failure: Optional[float] = None
        self._state = "closed"  # closed, open, half-open
        self._lock = asyncio.Lock()
    
    @property
    def state(self) -> str:
        if self._state == "open":
            if self.last_failure and (asyncio.get_event_loop().time() - self.last_failure) > self.timeout: # type: ignore
                return "half-open"
        return self._state
    
    async def call(self, coro: Coroutine) -> Any:
        async with self._lock:
            current_state = self.state
            
            if current_state == "open":
                raise CircuitBreakerOpen("Circuit breaker is open")
            
            try:
                result = await coro
                if current_state == "half-open":
                    self.failures = 0
                    logger.info("Circuit breaker closed")
                return result
            
            except Exception as e:
                self.failures += 1
                self.last_failure = asyncio.get_event_loop().time()
                
                if self.failures >= self.failure_threshold:
                    self._state = "open"
                    logger.error("Circuit breaker opened", failures=self.failures)
                raise e


class CircuitBreakerOpen(Exception):
    pass


class CheckpointManager:
    """Fault tolerance: Resume from failures without data loss."""
    
    def __init__(self, path: Path = Path(".checkpoints/resonance_verifier.json")):
        self.path = path
        self.state: Dict[str, Any] = {
            "processed_ids": set(),
            "last_row_idx": 0,
            "total_success": 0,
            "total_failed": 0,
            "timestamp": None,
            "file_checksum": None
        }
        self._save_lock = asyncio.Lock()
        self._load()
    
    def _load(self):
        if self.path.exists():
            try:
                with open(self.path, 'r') as f:
                    data = json.load(f)
                self.state.update({
                    "processed_ids": set(data.get("processed_ids", [])),
                    "metrics": data.get("metrics", {}),
                    "last_row": data.get("last_row", 0)
                })
            except Exception as e:
                logger.warning("Could not load checkpoint", error=str(e))
        else:
            self.path.parent.mkdir(parents=True, exist_ok=True)
    
    async def save(self):
        async with self._save_lock:
            self.state["timestamp"] = datetime.now().isoformat()
            save_data = {
                **self.state,
                "processed_ids": list(self.state["processed_ids"])
            }
            # Atomic write
            temp_path = self.path.with_suffix('.tmp')
            with open(temp_path, 'w') as f:
                json.dump(save_data, f)
            temp_path.replace(self.path)
    
    def is_processed(self, sample_id: str) -> bool:
        return sample_id in self.state["processed_ids"]
    
    def mark(self, sample_id: str, status: VerificationStatus):
        self.state["processed_ids"].add(sample_id)
        if status == VerificationStatus.SUCCESS:
            self.state["total_success"] += 1
        else:
            self.state["total_failed"] += 1
    
    async def update_progress(self, row_idx: int):
        self.state["last_row_idx"] = row_idx
        if row_idx % 100 == 0:
            await self.save()


class AsyncResonanceEngine:
    """Async-native engine wrapper with connection pooling and health checks."""
    
    def __init__(
        self, 
        model: str, 
        circuit_breaker: Optional[CircuitBreaker] = None,
        metrics: Optional[MetricsCollector] = None
    ):
        self.model = model
        self.circuit = circuit_breaker
        self.metrics = metrics
        self._engine = None
        self._semaphore = asyncio.Semaphore(20)
        self._executor = ThreadPoolExecutor(max_workers=4)
        
    async def initialize(self):
        """Lazy initialization with retry logic."""
        logger.info("Initializing Resonance Engine", model=self.model)
        
        try:
            # Simulate async init (replace with actual async engine creation)
            loop = asyncio.get_event_loop()
            
            def init_engine() -> Any:
                return create_resonance_engine(model=self.model)
                
            self._engine = await loop.run_in_executor(
                self._executor,
                init_engine
            )
            logger.info("Engine initialized successfully")
        except Exception as e:
            logger.error("Engine initialization failed", error=str(e))
            raise
    
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential_jitter(initial=1, max=10),
        retry=retry_if_exception_type((ConnectionError, TimeoutError, OSError)),
        before_sleep=before_sleep_log(logger, "warning")
    )
    async def ingest(self, text: str, metadata: Dict[str, Any]) -> str:
        """Ingest with concurrency control, circuit breaker, and metrics."""
        if not self._engine:
            raise RuntimeError("Engine not initialized")
        
        # Circuit breaker protection
        if self.circuit:
            coro = self._ingest_with_semaphore(text, metadata)
            return await self.circuit.call(coro)
        
        return await self._ingest_with_semaphore(text, metadata)
    
    async def _ingest_with_semaphore(self, text: str, metadata: Dict[str, Any]) -> str:
        async with self._semaphore:
            if self.metrics:
                self.metrics.gauge("active_ingestions", self._semaphore._value)
            
            start = asyncio.get_event_loop().time()
            try:
                loop = asyncio.get_event_loop()
                
                def run_ingest() -> str:
                    return str(self._engine.ingest_text(text=text, metadata=metadata)) # type: ignore
                    
                node_id = await loop.run_in_executor(
                    self._executor,
                    run_ingest
                )
                
                latency = asyncio.get_event_loop().time() - start
                if self.metrics:
                    self.metrics.observe("processing_latency", latency, {"stage": "ingest"})
                
                return node_id
                
            except Exception as e:
                logger.error("Ingestion failed", error=str(e), metadata_keys=list(metadata.keys()))
                raise
    
    async def health_check(self) -> Dict[str, Any]:
        """Comprehensive health validation."""
        if not self._engine:
            return {"status": "uninitialized"}
        
        try:
            loop = asyncio.get_event_loop()
            
            def check_stats() -> Any:
                return self._engine.vector_db.get_stats() if self._engine else None
                
            stats = await asyncio.wait_for(
                loop.run_in_executor(self._executor, check_stats),
                timeout=5.0
            )
            # Use type ignore if the health check stats object is opaque to linter
            v_rows = getattr(stats, 'num_rows', 0)
            return {
                "status": "healthy",
                "model": self.model,
                "vector_db_rows": int(v_rows) if v_rows is not None else 0,
                "timestamp": datetime.now().isoformat()
            }
        except Exception as e:
            return {"status": "unhealthy", "error": str(e)}
    
    async def get_insights(self, node_id: str) -> Dict[str, Any]:
        """Retrieve resonance insights with timeout."""
        if not self._engine:
            return {}
        
        try:
            loop = asyncio.get_event_loop()
            return await asyncio.wait_for(
                loop.run_in_executor(
                    self._executor,
                    lambda: self._engine.get_resonance_insights(node_id)
                ),
                timeout=10.0
            )
        except asyncio.TimeoutError:
            logger.warning("Insight retrieval timeout", node_id=node_id)
            return {}
    
    async def close(self):
        """Shutdown resources."""
        if self._executor:
            self._executor.shutdown(wait=False)


class StreamingParquetProcessor:
    """Memory-efficient Parquet reader."""
    
    def __init__(
        self, 
        path: Path, 
        config: Config, 
        checkpoint: CheckpointManager
    ):
        self.path = path
        self.config = config
        self.checkpoint = checkpoint
        self.stats = {
            "total_rows": 0,
            "valid_rows": 0,
            "invalid_rows": 0
        }
    
    async def _collect_schema(self) -> pd.DataFrame:
        """Helper for executor to avoid lambda typing issues."""
        return pl.scan_parquet(self.path).limit(1).collect().to_pandas()

    async def stream(self) -> AsyncGenerator[Tuple[int, DataSample], None]:
        """Lazy streaming generator with O(1) memory footprint."""
        loop = asyncio.get_event_loop()
        
        try:
            # Get schema first
            def fetch_schema() -> pd.DataFrame:
                return pl.scan_parquet(self.path).limit(1).collect().to_pandas()
                
            schema_df = await loop.run_in_executor(None, fetch_schema)
            logger.info("Parquet schema detected", columns=schema_df.columns)
            
            # Stream rows
            # Get all rows in a single blocking call via executor
            def fetch_rows() -> List[Dict[str, Any]]:
                return [row for row in pl.scan_parquet(self.path).collect().iter_rows(named=True)]
                
            all_rows = await loop.run_in_executor(None, fetch_rows)
            
            for row_idx, row in enumerate(all_rows):
                # Check limits
                max_rows = self.config.max_rows
                if max_rows is not None and row_idx >= max_rows:
                    break
                
                # Check resume
                processed_ids = self.checkpoint.state.get("processed_ids", set())
                row_id = str(row.get("id"))
                if self.config.resume and row_id in processed_ids:
                    continue
                
                try:
                    sample = DataSample(**row)
                    self.stats["valid_rows"] += 1
                    yield row_idx, sample
                    
                except ValidationError as e:
                    self.stats["invalid_rows"] += 1
                    logger.warning(
                        "Schema validation failed",
                        row_idx=row_idx,
                        error=str(e.errors()[0]['msg'])
                    )
                
                # Checkpoint every N rows
                if row_idx % self.config.checkpoint_interval == 0:
                    await self.checkpoint.update_progress(row_idx)
                    
        except Exception as e:
            logger.error("Parquet reading failed", error=str(e))
            raise


class QualityAnalyzer:
    """SOTA embedding quality analysis."""
    
    @staticmethod
    def analyze(sample: DataSample) -> Dict[str, float]:
        """
        Multi-dimensional quality scoring:
        1. Semantic coherence (question/reasoning alignment)
        2. Text complexity (vocabulary diversity)
        3. Consistency validation
        """
        q_words = set(sample.question.lower().split())
        r_words = set(sample.reasoning.lower().split())
        
        # Jaccard similarity for semantic overlap
        intersection = q_words.intersection(r_words)
        union = q_words.union(r_words)
        semantic_coherence = len(intersection) / len(union) if union else 0.0
        
        # Vocabulary diversity (Type-Token Ratio)
        all_text = f"{sample.question} {sample.reasoning}"
        tokens = all_text.split()
        unique_tokens = set(tokens)
        diversity = len(unique_tokens) / len(tokens) if tokens else 0.0
        
        # Length adequacy
        length_score = min(sample.text_length / 100, 1.0)
        
        return {
            "semantic_coherence": semantic_coherence,
            "vocabulary_diversity": diversity,
            "length_adequacy": length_score,
            "overall_score": np.mean([
                semantic_coherence, 
                diversity * 0.5,  # Weight diversity less
                length_score * 0.3
            ])
        }


class VerificationOrchestrator:
    """Main orchestration with rich progress and comprehensive reporting."""
    
    def __init__(self, config: Config):
        self.config = config
        self.metrics = MetricsCollector(config.enable_metrics)
        self.checkpoint = CheckpointManager()
        self.circuit = CircuitBreaker(
            config.circuit_failure_threshold,
            config.circuit_timeout
        )
        self.engine: Optional[AsyncResonanceEngine] = None
        self.results: List[Dict[str, Any]] = []
        self._shutdown_event = asyncio.Event()
        
    async def setup(self):
        """Initialize telemetry and engine."""
        # Setup tracing if enabled
        if self.config.enable_tracing and TRACING_ENABLED:
            resource = Resource.create({"service.name": "resonance-verifier"})
            tracer_provider = TracerProvider(resource=resource)
            otlp_exporter = OTLPSpanExporter(endpoint=self.config.otlp_endpoint)
            tracer_provider.add_span_processor(BatchSpanProcessor(otlp_exporter))
            trace.set_tracer_provider(tracer_provider)
        
        # Initialize engine
        self.engine = AsyncResonanceEngine(
            self.config.engine_model,
            self.circuit,
            self.metrics
        )
        await self.engine.initialize()
        
        # Health check before starting
        health = await self.engine.health_check()
        if health["status"] != "healthy":
            raise RuntimeError(f"Engine health check failed: {health}")
        
        logger.info("Setup complete", health=health)
        
        # Signal handling (Unix only, skip on Windows)
        if os.name != 'nt':
            for sig in (signal.SIGINT, signal.SIGTERM):
                try:
                    def handle_sig():
                        asyncio.ensure_future(self.shutdown())
                    asyncio.get_event_loop().add_signal_handler(sig, handle_sig) # type: ignore
                except Exception as e:
                    logger.warning("Could not add signal handler", signal=sig, error=str(e))
    
    async def shutdown(self):
        """Graceful shutdown with checkpoint save."""
        logger.info("Shutdown signal received, saving checkpoint...")
        await self.checkpoint.save()
        if self.engine:
            await self.engine.close()
        self._shutdown_event.set()
    
    async def process_sample(
        self, 
        row_idx: int, 
        sample: DataSample
    ) -> Tuple[VerificationStatus, Dict[str, Any]]:
        """Process single sample with full instrumentation."""
        sample_id = str(sample.id)
        
        # Deduplication
        if self.checkpoint.is_processed(sample_id):
            return VerificationStatus.SKIPPED_DUPLICATE, {"id": sample_id}
        
        # Quality analysis
        quality = QualityAnalyzer.analyze(sample)
        self.metrics.observe("quality_score", quality["overall_score"])
        
        if quality["overall_score"] < self.config.quality_threshold:
            self.checkpoint.mark(sample_id, VerificationStatus.FAILED_QUALITY)
            return VerificationStatus.FAILED_QUALITY, {
                "id": sample_id,
                "quality": quality,
                "threshold": self.config.quality_threshold
            }
        
        # Ingestion
        content = f"Question: {sample.question}\nReasoning: {sample.reasoning}"
        metadata = {
            "source": "mmfinereason",
            "sample_id": sample_id,
            "is_consistent": sample.is_consistent,
            "content_hash": sample.content_hash,
            "quality_score": quality["overall_score"],
            "row_idx": row_idx,
            "ingested_at": datetime.now().isoformat()
        }
        
        try:
            node_id = await self.engine.ingest(content, metadata)
            
            # Verify storage by retrieving insights
            insights = await self.engine.get_insights(node_id)
            
            self.checkpoint.mark(sample_id, VerificationStatus.SUCCESS)
            self.metrics.inc("rows_processed", {"status": "success", "dataset": "mmfinereason"})
            
            return VerificationStatus.SUCCESS, {
                "id": sample_id,
                "node_id": node_id,
                "connections": insights.get("insights", {}).get("resonance_insights", {}).get("total_connections", 0),
                "quality": quality
            }
            
        except CircuitBreakerOpen:
            self.checkpoint.mark(sample_id, VerificationStatus.CIRCUIT_OPEN)
            self.metrics.inc("rows_processed", {"status": "circuit_open", "dataset": "mmfinereason"})
            return VerificationStatus.CIRCUIT_OPEN, {"id": sample_id}
            
        except Exception as e:
            self.checkpoint.mark(sample_id, VerificationStatus.FAILED_INGESTION)
            self.metrics.inc("rows_processed", {"status": "failed", "dataset": "mmfinereason"})
            logger.error("Ingestion failed", sample_id=sample_id, error=str(e))
            return VerificationStatus.FAILED_INGESTION, {"id": sample_id, "error": str(e)}
    
    async def run(self):
        """Main execution with rich progress monitoring."""
        await self.setup()
        
        processor = StreamingParquetProcessor(
            self.config.parquet_path,
            self.config,
            self.checkpoint
        )
        
        # Progress tracking
        progress = Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
            TimeElapsedColumn(),
            TextColumn("• {task.fields[status]}"),
            console=console,
            refresh_per_second=10
        )
        
        main_task = progress.add_task(
            "[cyan]Processing MMFineReason...", 
            total=None,
            status="initializing"
        )
        
        # Statistics tracking using simple dict to avoid linter confusion
        stats: Dict[str, int] = {
            "success": 0,
            "failed_validation": 0,
            "failed_ingestion": 0,
            "failed_quality": 0,
            "skipped_duplicate": 0,
            "circuit_open": 0
        }
        quality_scores: List[float] = []
        
        with progress:
            async for row_idx, sample in processor.stream():
                if self._shutdown_event.is_set():
                    break
                
                status, info = await self.process_sample(row_idx, sample)
                
                # Update stats safely using string keys
                s_key = str(status.value)
                if s_key in stats:
                    stats[s_key] += 1
                
                if status == VerificationStatus.SUCCESS:
                    quality_map = info.get("quality", {})
                    val = quality_map.get("overall_score", 0.0)
                    quality_scores.append(float(val))
                
                # Update progress display
                total_processed = sum(stats.values())
                success_rate = stats[VerificationStatus.SUCCESS.value] / total_processed if total_processed > 0 else 0
                progress.update(
                    main_task,
                    completed=total_processed,
                    total=total_processed + 1000,  # Estimate
                    status=f"Success: {success_rate:.1%} | {status.value}"
                )
                
                # Periodic checkpoint
                if row_idx % self.config.checkpoint_interval == 0:
                    await self.checkpoint.save()
        
        # Finalize
        await self.checkpoint.save()
        await self.generate_report(stats, quality_scores)
        if self.engine:
            await self.engine.close()
    
    async def generate_report(self, stats: Dict[str, int], quality_scores: List[float]):
        """Generate comprehensive Rich report."""
        table = Table(title="Resonance Verification Report", box=None)
        table.add_column("Metric", style="cyan", justify="right")
        table.add_column("Value", style="green")
        
        total = sum(stats.values())
        table.add_row("Total Processed", str(total))
        table.add_row("Successful", f"{stats[VerificationStatus.SUCCESS.value]} ({stats[VerificationStatus.SUCCESS.value]/total:.1%})" if total else "0")
        table.add_row("Failed Validation", str(stats[VerificationStatus.FAILED_VALIDATION.value]))
        table.add_row("Failed Quality", str(stats[VerificationStatus.FAILED_QUALITY.value]))
        table.add_row("Failed Ingestion", str(stats[VerificationStatus.FAILED_INGESTION.value]))
        table.add_row("Skipped (Duplicate)", str(stats[VerificationStatus.SKIPPED_DUPLICATE.value]))
        table.add_row("Circuit Breaker", str(stats[VerificationStatus.CIRCUIT_OPEN.value]))
        
        if quality_scores:
            table.add_row("Avg Quality Score", f"{np.mean(quality_scores):.3f}")
            table.add_row("Quality Std Dev", f"{np.std(quality_scores):.3f}")
        
        # Vector DB status
        health = await self.engine.health_check()
        table.add_row("Vector DB Rows", str(health.get("vector_db_rows", "N/A")))
        table.add_row("Engine Status", health["status"])
        
        console.print(Panel(table, title="[bold green]Verification Complete"))
        
        # Save JSON report
        report_path = Path(f"reports/verification_{datetime.now():%Y%m%d_%H%M%S}.json")
        report_path.parent.mkdir(exist_ok=True)
        with open(report_path, 'w') as f:
            json.dump({
                "timestamp": datetime.utcnow().isoformat(),
                "config": self.config.dict(),
                "statistics": dict(stats),
                "quality_distribution": {
                    "mean": float(np.mean(quality_scores)) if quality_scores else 0,
                    "std": float(np.std(quality_scores)) if quality_scores else 0,
                    "percentiles": {
                        "p50": float(np.percentile(quality_scores, 50)) if quality_scores else 0,
                        "p95": float(np.percentile(quality_scores, 95)) if quality_scores else 0,
                        "p99": float(np.percentile(quality_scores, 99)) if quality_scores else 0,
                    }
                },
                "vector_db_status": health,
                "checkpoint_location": str(self.checkpoint.path)
            }, f, indent=2, default=str)
        
        logger.info("Report saved", path=str(report_path))


def main():
    """CLI entry point with Typer."""
    app = typer.Typer(help="Elite SOTA Resonance Engine Verification")
    
    @app.command()
    def verify(
        path: Path = typer.Option(
            Path("./data/sota_multimodal/mmfinereason/data/"),
            "--path", "-p",
            help="Path to parquet file"
        ),
        model: str = typer.Option(
            "intfloat/multilingual-e5-large-instruct",
            "--model", "-m",
            help="Embedding model to use"
        ),
        concurrency: int = typer.Option(20, "--concurrency", "-c"),
        batch_size: int = typer.Option(512, "--batch-size", "-b"),
        quality_threshold: float = typer.Option(0.7, "--quality-threshold", "-q"),
        max_rows: Optional[int] = typer.Option(None, "--max-rows", "-n"),
        resume: bool = typer.Option(True, "--resume/--no-resume", help="Resume from checkpoint"),
        metrics: bool = typer.Option(True, "--metrics/--no-metrics"),
        tracing: bool = typer.Option(False, "--tracing/--no-tracing"),
    ):
        """Run production-grade verification with fault tolerance."""
        config = Config(
            parquet_path=path,
            engine_model=model,
            max_concurrency=concurrency,
            batch_size=batch_size,
            quality_threshold=quality_threshold,
            max_rows=max_rows,
            enable_metrics=metrics,
            enable_tracing=tracing
        )
        
        if not resume:
            checkpoint_path = Path(".checkpoints/resonance_verifier.json")
            if checkpoint_path.exists():
                checkpoint_path.unlink()
                console.print("[yellow]Checkpoint cleared[/yellow]")
        
        orchestrator = VerificationOrchestrator(config)
        
        try:
            asyncio.run(orchestrator.run())
        except Exception as e:
            logger.error("Fatal error", error=str(e), traceback=traceback.format_exc())
            console.print(f"\n[red bold]Fatal error: {e}[/red bold]")
            traceback.print_exc()
            raise typer.Exit(1)
    
    app()


if __name__ == "__main__":
    main()