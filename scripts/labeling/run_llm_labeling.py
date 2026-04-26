"""
Resonance LLM-RAG Dataset Factory Orchestrator - Production Edition
==================================================================

Enterprise-grade content generation system with:
- Secure secrets management and credential rotation
- Async concurrent execution with adaptive rate limiting
- Circuit breaker pattern for resilient API communication
- Atomic checkpointing with crash recovery
- Comprehensive observability and cost monitoring
- Adaptive quality gates with human-in-loop escalation
- Data lineage tracking for full reproducibility
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import sys
import hashlib
import tempfile
from pathlib import Path
from typing import Dict, List, Optional, Any, Protocol, runtime_checkable
from dataclasses import dataclass, field
from enum import Enum
from contextlib import asynccontextmanager
import time
from datetime import datetime, timezone
import uuid

# import responsiveness as resp  # Unused and missing dependency
import polars as pl
from pydantic import BaseModel, Field, SecretStr, field_validator
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

# Configure structured JSON logging
logging.basicConfig(
    format='{"timestamp":"%(asctime)s","level":"%(levelname)s","logger":"%(name)s","message":"%(message)s"}',
    level=logging.INFO,
    force=True
)
logger = logging.getLogger("orchestrator")

# Fix import paths
sys.path.append(str(Path(__file__).parent.parent))

# Import production-grade components
try:
    from resoencoder.etl.llm_labeler import LLMLabeler, LabelerConfig, RAGRetriever, ProviderConfig
    from resoencoder.etl.quality_gates import AdaptiveQualityGateValidator
    from resoencoder.core.encoder import ResonanceEncoder
except ImportError as e:
    logger.error(f"Failed to import required modules: {e}")
    raise

# ------------------------------------------------------------------
# Configuration Management
# ------------------------------------------------------------------

@dataclass
class OrchestratorConfig:
    """Production-grade configuration with security and operational controls."""
    
    # Secrets management (loaded from environment/vault)
    api_keys: Dict[str, SecretStr] = field(default_factory=dict)
    
    # Provider configuration
    primary_provider: str = field(default_factory=lambda: os.getenv("PRIMARY_PROVIDER", "gemini"))
    fallback_providers: List[str] = field(default_factory=lambda: ["groq", "openai"])
    model_name: str = "gemini-1.5-pro"
    
    # Rate limiting and reliability
    rate_limit_rpm: Dict[str, int] = field(default_factory=lambda: {"gemini": 15, "groq": 30})
    max_retries: int = 3
    timeout_seconds: float = 60.0
    circuit_breaker_threshold: int = 5  # Failures before opening circuit
    
    # Generation parameters
    elite_courses: List[Dict[str, Any]] = field(default_factory=list)
    content_types: List[str] = field(default_factory=lambda: ["lecture_notes"])
    target_count_per_course: int = 1
    max_text_length: int = 4000
    
    # Quality controls
    min_confidence_threshold: float = 0.7
    enable_human_review: bool = True
    review_threshold: float = 0.85  # Below this, send to human review
    
    # Persistence and checkpointing
    checkpoint_dir: Path = Path("checkpoints")
    output_path: Path = Path("data/educational_dataset_elite.parquet")
    checkpoint_interval: int = 1  # Save after each successful generation
    atomic_writes: bool = True
    
    # Observability
    enable_cost_tracking: bool = True
    enable_quality_metrics: bool = True
    metrics_export_interval: int = 10
    
    # Security
    enable_prompt_validation: bool = True
    enable_pii_detection: bool = True
    
    @classmethod
    def from_environment(cls) -> "OrchestratorConfig":
        """Load configuration from environment variables with validation."""
        # Load API keys from environment or secrets manager
        api_keys = {}
        for provider in ["gemini", "groq", "openai", "xai"]:
            key_var = f"{provider.upper()}_API_KEY"
            key_value = os.getenv(key_var)
            if key_value:
                api_keys[provider] = SecretStr(key_value)
            else:
                logger.warning(f"API key for {provider} not found in environment")
        
        # Load elite courses from config file or use defaults
        courses_path = os.getenv("ELITE_COURSES_PATH", "config/elite_courses.json")
        elite_courses = []
        if Path(courses_path).exists():
            with open(courses_path, "r") as f:
                elite_courses = json.load(f)
        else:
            # Fallback to hardcoded defaults (should be in config file in production)
            elite_courses = [
                {"subject": "Computer Science", "course": "CS281: Advanced Machine Learning", 
                 "level": "graduate", "difficulty_range": (8, 10)},
                {"subject": "Physics", "course": "Physics 253a: Quantum Field Theory", 
                 "level": "graduate", "difficulty_range": (9, 10)},
                # ... additional courses
            ]
        
        return cls(
            api_keys=api_keys,
            elite_courses=elite_courses,
            model_name=os.getenv("LLM_MODEL_NAME", "gemini-1.5-pro"),
            checkpoint_dir=Path(os.getenv("CHECKPOINT_DIR", "checkpoints")),
            output_path=Path(os.getenv("OUTPUT_PATH", "data/educational_dataset_elite.parquet"))
        )

# ------------------------------------------------------------------
# Circuit Breaker Pattern
# ------------------------------------------------------------------

class CircuitState(Enum):
    CLOSED = "closed"      # Normal operation
    OPEN = "open"          # Failing, reject requests
    HALF_OPEN = "half_open" # Testing recovery

class CircuitBreaker:
    """Implements circuit breaker pattern for resilient API communication."""
    
    def __init__(self, failure_threshold: int = 5, recovery_timeout: float = 60.0):
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.state = CircuitState.CLOSED
        self.failure_count = 0
        self.last_failure_time: Optional[float] = None
        self.logger = logging.getLogger("circuit_breaker")
        
    def record_success(self):
        """Record successful API call."""
        if self.state == CircuitState.HALF_OPEN:
            self.state = CircuitState.CLOSED
            self.failure_count = 0
            self.logger.info("Circuit breaker closed - service recovered")
            
    def record_failure(self):
        """Record failed API call."""
        self.failure_count += 1
        self.last_failure_time = time.time()
        
        if self.failure_count >= self.failure_threshold:
            self.state = CircuitState.OPEN
            self.logger.warning(f"Circuit breaker opened after {self.failure_count} failures")
            
    def allow_request(self) -> bool:
        """Check if request should be allowed."""
        if self.state == CircuitState.CLOSED:
            return True
            
        if self.state == CircuitState.OPEN:
            # Check if recovery timeout has passed
            if self.last_failure_time and time.time() - self.last_failure_time > self.recovery_timeout:
                self.state = CircuitState.HALF_OPEN
                self.logger.info("Circuit breaker half-open - testing recovery")
                return True
            return False
            
        # HALF_OPEN state - allow one test request
        return True

# ------------------------------------------------------------------
# Atomic Checkpointing
# ------------------------------------------------------------------

class AtomicCheckpointManager:
    """Manages crash-resistant checkpointing with atomic writes."""
    
    def __init__(self, checkpoint_path: Path, atomic: bool = True):
        self.checkpoint_path = checkpoint_path
        self.atomic = atomic
        self.logger = logging.getLogger("checkpoint_manager")
        checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
        
    def save(self, data: Dict[str, Any]) -> bool:
        """Save checkpoint atomically to prevent corruption."""
        try:
            if self.atomic:
                # Write to temp file first, then atomic rename
                with tempfile.NamedTemporaryFile(
                    mode='w', 
                    dir=self.checkpoint_path.parent,
                    delete=False,
                    suffix='.tmp'
                ) as tmp:
                    json.dump(data, tmp, indent=2)
                    tmp_path = Path(tmp.name)
                
                # Atomic rename
                tmp_path.rename(self.checkpoint_path)
            else:
                # Simple write (less safe)
                with open(self.checkpoint_path, 'w') as f:
                    json.dump(data, f, indent=2)
                    
            self.logger.info(f"Checkpoint saved: {self.checkpoint_path}")
            return True
            
        except Exception as e:
            self.logger.error(f"Failed to save checkpoint: {e}")
            return False
            
    def load(self) -> Optional[Dict[str, Any]]:
        """Load checkpoint with error handling."""
        if not self.checkpoint_path.exists():
            return None
            
        try:
            with open(self.checkpoint_path, 'r') as f:
                return json.load(f)
        except Exception as e:
            self.logger.warning(f"Failed to load checkpoint: {e}")
            return None

# ------------------------------------------------------------------
# Metrics Collection
# ------------------------------------------------------------------

class MetricsCollector:
    """Collects and exports operational metrics for observability."""
    
    def __init__(self, export_interval: int = 10):
        self.metrics: Dict[str, Any] = {
            "generation_started": datetime.now(timezone.utc).isoformat(),
            "courses_processed": 0,
            "successful_generations": 0,
            "failed_generations": 0,
            "rejected_by_quality_gate": 0,
            "sent_to_human_review": 0,
            "total_tokens_used": 0,
            "estimated_cost_usd": 0.0,
            "avg_generation_latency_ms": 0.0,
            "quality_gate_pass_rate": 0.0
        }
        self.export_interval = export_interval
        self._latency_samples: List[float] = []
        self.logger = logging.getLogger("metrics")
        
    def record_generation(self, success: bool, latency_ms: float, 
                         tokens_used: int, cost_usd: float,
                         quality_passed: bool, human_review: bool):
        """Record metrics for a single generation attempt."""
        self.metrics["courses_processed"] += 1
        
        if success:
            self.metrics["successful_generations"] += 1
        else:
            self.metrics["failed_generations"] += 1
            
        if not quality_passed:
            self.metrics["rejected_by_quality_gate"] += 1
        if human_review:
            self.metrics["sent_to_human_review"] += 1
            
        self.metrics["total_tokens_used"] += tokens_used
        self.metrics["estimated_cost_usd"] += cost_usd
        
        self._latency_samples.append(latency_ms)
        if len(self._latency_samples) > 100:
            self._latency_samples.pop(0)
        self.metrics["avg_generation_latency_ms"] = sum(self._latency_samples) / len(self._latency_samples)
        
        # Update pass rate
        total = self.metrics["successful_generations"] + self.metrics["rejected_by_quality_gate"]
        if total > 0:
            self.metrics["quality_gate_pass_rate"] = (
                self.metrics["successful_generations"] / total
            )
            
    def export(self) -> Dict[str, Any]:
        """Export current metrics for monitoring systems."""
        return {
            **self.metrics,
            "exported_at": datetime.now(timezone.utc).isoformat(),
            "version": "1.0"
        }

# ------------------------------------------------------------------
# Production Orchestrator
# ------------------------------------------------------------------

class EliteContentOrchestrator:
    """Production-grade orchestrator for PhD-level content generation."""
    
    def __init__(self, config: OrchestratorConfig):
        self.config = config
        self.logger = logging.getLogger("elite_orchestrator")
        
        # Initialize components
        self.circuit_breaker = CircuitBreaker(
            failure_threshold=config.circuit_breaker_threshold
        )
        self.checkpoint_manager = AtomicCheckpointManager(
            config.checkpoint_dir / "elite_checkpoint.json",
            atomic=config.atomic_writes
        )
        self.metrics = MetricsCollector(
            export_interval=config.metrics_export_interval
        )
        
        # Initialize quality validator
        self.validator = AdaptiveQualityGateValidator()
        
        # Initialize RAG retriever
        self.retriever = RAGRetriever(
            db_path=os.getenv("RAG_DB_PATH", "data/lancedb_resonance")
        )
        
        self.logger.info("Elite Content Orchestrator initialized")
        
    async def generate_elite_content(self, course: Dict[str, Any], content_type: str) -> Optional[Dict[str, Any]]:
        """Generate content for a single course with resilience and quality controls."""
        start_time = time.time()
        tokens_used = 0
        cost_usd = 0.0
        
        try:
            # Check circuit breaker
            if not self.circuit_breaker.allow_request():
                self.logger.warning(f"Circuit breaker open - skipping {course['course']}")
                return None
                
            # Initialize labeler with current provider
            labeler_config = LabelerConfig(
                primary_provider=self.config.primary_provider,
                api_key=self.config.api_keys[self.config.primary_provider].get_secret_value(),
                model_name=self.config.model_name,
                rate_limit_rpm={self.config.primary_provider: self.config.rate_limit_rpm.get(self.config.primary_provider, 15)},
                max_text_length=self.config.max_text_length,
                provider_configs={
                    "gemini": ProviderConfig(api_key=self.config.api_keys.get("gemini", SecretStr("")), model_name="gemini-1.5-pro"),
                    "groq": ProviderConfig(api_key=self.config.api_keys.get("groq", SecretStr("")), model_name="llama-3.1-70b-versatile"),
                    "xai": ProviderConfig(api_key=self.config.api_keys.get("xai", SecretStr("")), model_name="grok-beta")
                }
            )
            
            labeler = LLMLabeler(labeler_config, self.retriever)
            
            # Generate content with retry logic
            @retry(
                stop=stop_after_attempt(self.config.max_retries),
                wait=wait_exponential(multiplier=1, min=2, max=30),
                retry=retry_if_exception_type((ConnectionError, TimeoutError))
            )
            async def generate_with_retry():
                return await asyncio.wait_for(
                    labeler.generate_content(course, content_type),
                    timeout=self.config.timeout_seconds
                )
                
            result = await generate_with_retry()
            
            if not result:
                raise ValueError("Generation returned None")
                
            # Extract usage metrics if available
            if "usage" in result:
                tokens_used = result["usage"].get("total_tokens", 0)
                # Estimate cost (simplified - use actual pricing in production)
                cost_usd = tokens_used * 0.000025  # Example: $0.025 per 1K tokens
                
            # Quality validation
            validation_result = self.validator.validate(
                result, 
                rag_neighbors=None  # Could pass RAG context here
            )
            
            quality_passed = validation_result.decision.value == "accept"
            human_review = (
                validation_result.decision.value == "review" and 
                self.config.enable_human_review
            )
            
            if not quality_passed and not human_review:
                self.logger.warning(
                    f"Content rejected by quality gate: {course['course']} - "
                    f"{validation_result.rejection_reason}"
                )
                return None
                
            # Add metadata for lineage tracking
            result["metadata"] = {
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "model": self.config.model_name,
                "provider": self.config.primary_provider,
                "course": course,
                "content_type": content_type,
                "validation_result": validation_result.model_dump(),
                "generation_id": str(uuid.uuid4())
            }
            
            # Record success
            self.circuit_breaker.record_success()
            latency_ms = (time.time() - start_time) * 1000
            
            self.metrics.record_generation(
                success=True,
                latency_ms=latency_ms,
                tokens_used=tokens_used,
                cost_usd=cost_usd,
                quality_passed=quality_passed,
                human_review=human_review
            )
            
            self.logger.info(
                f"✓ Generated: {course['course']} | "
                f"Latency: {latency_ms:.0f}ms | "
                f"Quality: {'PASS' if quality_passed else 'REVIEW'}"
            )
            
            return result
            
        except asyncio.TimeoutError:
            self.logger.error(f"Timeout generating {course['course']}")
            self.circuit_breaker.record_failure()
            return None
            
        except Exception as e:
            self.logger.error(f"Failed to generate {course['course']}: {e}")
            self.circuit_breaker.record_failure()
            return None
            
        finally:
            # Export metrics periodically
            if self.metrics.metrics["courses_processed"] % self.config.metrics_export_interval == 0:
                self.logger.info(f"Metrics snapshot: {json.dumps(self.metrics.export())}")
    
    async def run(self) -> bool:
        """Execute the elite content generation pipeline."""
        self.logger.info(f"Starting elite generation: {len(self.config.elite_courses)} courses")
        
        # Load checkpoint if exists
        checkpoint = self.checkpoint_manager.load()
        completed_courses = set()
        results = []
        
        if checkpoint:
            results = checkpoint.get("results", [])
            completed_courses = {r["metadata"]["course"]["course"] for r in results if "metadata" in r}
            self.logger.info(f"Resuming from checkpoint: {len(results)} completed")
            
        # Process courses with concurrency control
        semaphore = asyncio.Semaphore(3)  # Limit concurrent API calls
        
        async def process_with_semaphore(course: Dict[str, Any]):
            async with semaphore:
                if course["course"] in completed_courses:
                    self.logger.info(f"Skipping already completed: {course['course']}")
                    return None
                    
                result = await self.generate_elite_content(course, self.config.content_types[0])
                
                if result:
                    results.append(result)
                    
                    # Checkpoint after each success
                    if len(results) % self.config.checkpoint_interval == 0:
                        self.checkpoint_manager.save({
                            "results": results,
                            "completed_at": datetime.now(timezone.utc).isoformat(),
                            "config_hash": hashlib.sha256(
                                json.dumps(self.config.__dict__, default=str).encode()
                            ).hexdigest()
                        })
                        
                return result
                
        # Execute concurrently
        tasks = [process_with_semaphore(course) for course in self.config.elite_courses]
        await asyncio.gather(*tasks, return_exceptions=True)
        
        # Final save
        if results:
            # Convert to Polars DataFrame with proper schema
            df = pl.from_dicts(results)
            
            # Add schema metadata for downstream compatibility
            df = df.with_columns([
                pl.lit(datetime.now(timezone.utc).isoformat()).alias("dataset_version"),
                pl.lit("elite_harvard").alias("source_tier")
            ])
            
            # Atomic write to Parquet
            output_path = self.config.output_path
            output_path.parent.mkdir(parents=True, exist_ok=True)
            
            with tempfile.NamedTemporaryFile(delete=False, suffix='.parquet') as tmp:
                tmp_path = Path(tmp.name)
                df.write_parquet(tmp_path)
                tmp_path.rename(output_path)
                
            self.logger.info(f"✓ Elite dataset saved: {output_path} ({len(results)} records)")
            
        # Final metrics export
        final_metrics = self.metrics.export()
        metrics_path = self.config.checkpoint_dir / "final_metrics.json"
        with open(metrics_path, 'w') as f:
            json.dump(final_metrics, f, indent=2)
            
        self.logger.info(f"✓ Generation complete: {final_metrics['successful_generations']}/{final_metrics['courses_processed']} successful")
        
        return True

# ------------------------------------------------------------------
# Entry Point
# ------------------------------------------------------------------

async def main():
    """Production entry point with error handling and graceful shutdown."""
    try:
        # Load configuration from environment
        config = OrchestratorConfig.from_environment()
        
        # Validate required configuration
        if not config.api_keys.get(config.primary_provider):
            logger.error(f"API key for {config.primary_provider} not configured")
            sys.exit(1)
            
        # Initialize and run orchestrator
        orchestrator = EliteContentOrchestrator(config)
        success = await orchestrator.run()
        
        sys.exit(0 if success else 1)
        
    except KeyboardInterrupt:
        logger.info("Received interrupt - shutting down gracefully")
        sys.exit(130)
    except Exception as e:
        logger.error(f"Unhandled exception: {e}", exc_info=True)
        sys.exit(1)

if __name__ == "__main__":
    asyncio.run(main())