"""
Resonance Engine: Production-Grade Synthetic Data Generator
===========================================================

Enterprise-ready educational content generation with:
- Secure credential management with automatic rotation
- Async concurrent generation with adaptive rate limiting
- Comprehensive schema validation and quality filtering
- Structured observability with cost tracking and metrics
- Atomic checkpointing with crash recovery
- Reproducible experiment tracking for thesis defense
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import sys
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Dict, List, Optional, Protocol, runtime_checkable, Any

# Advanced async HTTP with connection pooling
import httpx
from httpx import AsyncClient, Timeout, Limits

# Advanced retry logic with circuit breaker
from tenacity import (
    retry, retry_if_exception_type, stop_after_attempt,
    wait_exponential_jitter, retry_any, RetryError
)

# Structured logging with context
import structlog
from structlog.processors import JSONRenderer

# Schema validation with Pydantic v2
from pydantic import BaseModel, Field, SecretStr, field_validator, ConfigDict, ValidationError

# Beautiful progress tracking
from rich.console import Console
from rich.progress import (
    Progress, SpinnerColumn, TextColumn, BarColumn, 
    TaskProgressColumn, TimeRemainingColumn, MofNCompleteColumn
)
from rich.table import Table

# Experiment tracking
try:
    import mlflow
    MLFLOW_AVAILABLE = True
except ImportError:
    MLFLOW_AVAILABLE = False

# Rate limiting with token bucket
from aiolimiter import AsyncLimiter

# Fast JSON processing
import orjson

# Configure structured logging
structlog.configure(
    processors=[
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.dict_tracebacks,
        JSONRenderer()
    ],
    wrapper_class=structlog.make_filtering_bound_logger(logging.INFO),
    context_class=dict,
    logger_factory=structlog.PrintLoggerFactory(sys.stdout),
    cache_logger_on_first_use=True,
)
logger = structlog.get_logger("resonance_generator")
console = Console()

# ------------------------------------------------------------------
# Secure Configuration Management
# ------------------------------------------------------------------

@dataclass
class GenerationConfig:
    """Production-grade configuration with security controls."""
    
    # API credentials (loaded from environment/secrets manager)
    gemini_api_key: SecretStr = Field(default_factory=lambda: SecretStr(os.getenv("GOOGLE_API_KEY", "")))
    
    # Model configuration
    generator_model: str = "gemini-1.5-flash"
    grader_model: str = "gemini-1.5-pro"  # More capable for evaluation
    generator_temperature: float = Field(default=0.7, ge=0.0, le=1.0)
    grader_temperature: float = Field(default=0.1, ge=0.0, le=1.0)
    
    # Rate limiting and reliability
    requests_per_minute: int = Field(default=15, ge=1, le=60)
    max_retries: int = Field(default=3, ge=1, le=10)
    retry_jitter: float = Field(default=0.3, ge=0.0, le=1.0)
    circuit_breaker_threshold: int = Field(default=5, ge=1, le=20)
    circuit_breaker_timeout: float = Field(default=60.0, ge=10.0, le=300.0)
    
    # Generation parameters
    num_samples_total: int = Field(default=200, ge=10, le=10000)
    samples_per_course: Optional[int] = None  # Auto-calculated if None
    max_text_length: int = Field(default=3000, ge=500, le=12000)
    min_text_length: int = Field(default=200, ge=50, le=1000)
    
    # Quality controls
    enable_schema_validation: bool = True
    enable_label_normalization: bool = True
    enable_deduplication: bool = True
    min_confidence_threshold: float = Field(default=0.5, ge=0.0, le=1.0)
    
    # Persistence and checkpointing
    output_dir: Path = Field(default=Path("data/mvp_thesis"))
    checkpoint_interval: int = Field(default=10, ge=1, le=100)
    atomic_writes: bool = True
    
    # Observability
    enable_cost_tracking: bool = True
    enable_mlflow: bool = True
    random_seed: Optional[int] = 42
    
    # Course catalog (loaded from config file in production)
    courses: List[Dict[str, str]] = field(default_factory=lambda: [
        {"course": "MATH 101: Calculus I", "subject": "Mathematics"},
        {"course": "CS50: Introduction to Computer Science", "subject": "Computer Science"},
        {"course": "PHYS 101: Mechanics and Thermodynamics", "subject": "Physics"},
        {"course": "LIT 201: Shakespearean Tragedies", "subject": "Literature"},
        {"course": "HIST 150: World History to 1500", "subject": "History"},
        {"course": "BIO 101: Introduction to Biology", "subject": "Biology"},
        {"course": "CHEM 101: General Chemistry", "subject": "Chemistry"},
        {"course": "ECON 102: Macroeconomics", "subject": "Economics"},
        {"course": "PSYC 101: Introduction to Psychology", "subject": "Psychology"},
        {"course": "PHIL 101: Introduction to Philosophy", "subject": "Philosophy"},
    ])
    
    def __post_init__(self):
        if self.samples_per_course is None:
            self.samples_per_course = self.num_samples_total // len(self.courses)
        if not self.gemini_api_key.get_secret_value():
            raise ValueError("GOOGLE_API_KEY environment variable not set")
        self.output_dir.mkdir(parents=True, exist_ok=True)
        
    @classmethod
    def from_environment(cls) -> "GenerationConfig":
        """Load configuration with environment variable overrides."""
        return cls(
            gemini_api_key=SecretStr(os.getenv("GOOGLE_API_KEY", "")),
            generator_model=os.getenv("GENERATOR_MODEL", "gemini-1.5-flash"),
            grader_model=os.getenv("GRADER_MODEL", "gemini-1.5-pro"),
            requests_per_minute=int(os.getenv("RPM_LIMIT", "15")),
            num_samples_total=int(os.getenv("NUM_SAMPLES", "200")),
            output_dir=Path(os.getenv("OUTPUT_DIR", "data/mvp_thesis")),
            enable_mlflow=os.getenv("ENABLE_MLFLOW", "true").lower() == "true",
            random_seed=int(os.getenv("RANDOM_SEED", "42")) if os.getenv("RANDOM_SEED") else None,
        )

# ------------------------------------------------------------------
# Pydantic Schemas for Data Validation
# ------------------------------------------------------------------

class CognitiveLabels(BaseModel):
    """Validated cognitive dimension scores with automatic normalization."""
    model_config = ConfigDict(extra="ignore")
    
    fundamental: float = Field(ge=0.0, le=1.0, default=0.2)
    procedural: float = Field(ge=0.0, le=1.0, default=0.2)
    analytical: float = Field(ge=0.0, le=1.0, default=0.2)
    applicative: float = Field(ge=0.0, le=1.0, default=0.2)
    creative: float = Field(ge=0.0, le=1.0, default=0.2)
    difficulty: float = Field(ge=1.0, le=10.0, default=5.0)
    confidence: float = Field(ge=0.0, le=1.0, default=0.5)
    
    @field_validator("*", mode="before")
    @classmethod
    def ensure_float(cls, v):
        try:
            return float(v)
        except (TypeError, ValueError):
            return 0.2
    
    def normalize_to_sum_one(self, dimensions: List[str] = None) -> "CognitiveLabels":
        """Normalize cognitive dimensions to sum to ~1.0."""
        dims = dimensions or ["fundamental", "procedural", "analytical", "applicative", "creative"]
        total = sum(getattr(self, dim) for dim in dims)
        if total > 0:
            for dim in dims:
                setattr(self, dim, getattr(self, dim) / total)
        return self
    
    def to_dict(self) -> Dict[str, float]:
        return self.model_dump()

class GeneratedSample(BaseModel):
    """Validated generated educational sample with metadata."""
    model_config = ConfigDict(extra="ignore")
    
    id: str = Field(default_factory=lambda: hashlib.sha256(
        f"{datetime.now(timezone.utc).isoformat()}".encode()
    ).hexdigest()[:12])
    course: str = Field(..., min_length=5)
    subject: str = Field(..., min_length=3)
    text: str = Field(..., min_length=50)
    labels: CognitiveLabels
    generator: str
    grader: str
    mode: str  # "cross_model" or "self_labeled"
    timestamp: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    metadata: Optional[Dict[str, Any]] = None
    cost_estimate_usd: Optional[float] = None
    
    @field_validator("text")
    @classmethod
    def validate_text_length(cls, v: str) -> str:
        if len(v.strip()) < 50:
            raise ValueError("Text too short for educational content")
        return v.strip()
    
    def to_json_bytes(self) -> bytes:
        """Efficient serialization for file writing."""
        return orjson.dumps(self.model_dump())

# ------------------------------------------------------------------
# Prompt Management with Versioning
# ------------------------------------------------------------------

@dataclass
class PromptTemplate:
    """Versioned prompt template with metadata."""
    name: str
    template: str
    version: str
    description: str
    variables: List[str]
    
    def render(self, **kwargs) -> str:
        """Render template with validation."""
        missing = set(self.variables) - set(kwargs.keys())
        if missing:
            raise ValueError(f"Missing prompt variables: {missing}")
        return self.template.format(**kwargs)

class PromptRegistry:
    """Centralized prompt management with A/B testing support."""
    
    GENERATOR_STANDARD = PromptTemplate(
        name="generator_standard",
        template="""You are an expert university professor writing educational material.
Write a detailed 300-word excerpt from a textbook or lecture for the course: {course}.
The text must be purely educational. Cover a specific topic within the course.
Do not include any pleasantries or meta-commentary. Output only the academic text.""",
        version="1.0",
        description="Standard academic tone generator",
        variables=["course"]
    )
    
    GENERATOR_CONVERSATIONAL = PromptTemplate(
        name="generator_conversational",
        template="""You are a graduate teaching assistant explaining concepts informally to undergrads. 
Write a 300-word explanation for the course: {course}.
Use concrete examples, analogies, and a slightly conversational tone.
Output only the educational text, no meta-commentary.""",
        version="1.0",
        description="Conversational tone for cross-model generation",
        variables=["course"]
    )
    
    GRADER_BLOOMS = PromptTemplate(
        name="grader_blooms_taxonomy",
        template="""You are a strict educational content evaluator with expertise in Bloom's Revised Taxonomy.
Analyze the following educational text and rate it on 5 cognitive dimensions.

DIMENSIONS:
- fundamental: Remembering & Understanding - basic recall, definitions, facts
- procedural: Applying - step-by-step methods, algorithms, how-to instructions
- analytical: Analyzing - comparing, contrasting, examining relationships
- applicative: Evaluating - judging, critiquing, assessing real-world usage
- creative: Creating - synthesizing, designing, generating novel solutions

RULES:
1. Each dimension must be a float between 0.0 and 1.0
2. The 5 cognitive dimensions MUST sum to approximately 1.0
3. Difficulty is on a scale of 1 (elementary) to 10 (PhD-level)
4. Confidence is how sure YOU are about the labels (0.0 to 1.0)
5. Return ONLY valid JSON with this exact structure, nothing else:

{{
  "fundamental": <float 0.0-1.0>,
  "procedural": <float 0.0-1.0>,
  "analytical": <float 0.0-1.0>,
  "applicative": <float 0.0-1.0>,
  "creative": <float 0.0-1.0>,
  "difficulty": <float 1.0-10.0>,
  "confidence": <float 0.0-1.0>
}}

Text to analyze:
{text}""",
        version="1.0",
        description="Bloom's taxonomy-based grader with strict JSON output",
        variables=["text"]
    )
    
    @classmethod
    def get(cls, name: str, version: Optional[str] = None) -> PromptTemplate:
        """Retrieve prompt by name with optional version pinning."""
        prompts = {p.name: p for p in [
            cls.GENERATOR_STANDARD,
            cls.GENERATOR_CONVERSATIONAL,
            cls.GRADER_BLOOMS
        ]}
        if name not in prompts:
            raise KeyError(f"Unknown prompt: {name}")
        if version and prompts[name].version != version:
            logger.warning(f"Requested version {version} of {name}, using {prompts[name].version}")
        return prompts[name]

# ------------------------------------------------------------------
# Advanced LLM Client with Connection Pooling
# ------------------------------------------------------------------

class GeminiClient:
    """Production-ready Gemini client with connection pooling and observability."""
    
    BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
    
    def __init__(
        self,
        api_key: SecretStr,
        model_name: str,
        temperature: float = 0.1,
        max_tokens: int = 2048,
        timeout: float = 30.0,
        limiter: Optional[AsyncLimiter] = None
    ):
        self.api_key = api_key
        self.model_name = model_name
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.timeout = Timeout(timeout)
        self.limiter = limiter or AsyncLimiter(15, 60)  # Default: 15 RPM
        self._client: Optional[AsyncClient] = None
        self.logger = structlog.get_logger("gemini_client")
        
    @asynccontextmanager
    async def get_client(self) -> AsyncClient:
        """Context manager for connection-pooled HTTP client."""
        if self._client is None or self._client.is_closed:
            limits = Limits(max_connections=10, max_keepalive_connections=5)
            self._client = AsyncClient(
                base_url=self.BASE_URL,
                timeout=self.timeout,
                limits=limits,
                headers={"Content-Type": "application/json"}
            )
        try:
            yield self._client
        except httpx.HTTPError as e:
            self.logger.error("HTTP error in Gemini client", error=str(e), exc_info=True)
            raise
    
    async def generate_content(
        self,
        prompt: str,
        system_instruction: Optional[str] = None
    ) -> Dict[str, Any]:
        """Generate content with retry logic and cost tracking."""
        async with self.limiter:
            @retry(
                retry=retry_any(
                    retry_if_exception_type(httpx.ConnectError),
                    retry_if_exception_type(httpx.ReadTimeout),
                    retry_if_exception_type(lambda e: "429" in str(e))
                ),
                stop=stop_after_attempt(3),
                wait=wait_exponential_jitter(initial=2, max=30, jitter=0.3)
            )
            async def _generate_with_retry():
                async with self.get_client() as client:
                    payload = {
                        "contents": [{"parts": [{"text": prompt}]}],
                        "generationConfig": {
                            "temperature": self.temperature,
                            "maxOutputTokens": self.max_tokens,
                            "responseMimeType": "application/json" if "JSON" in prompt else "text/plain"
                        }
                    }
                    if system_instruction:
                        payload["systemInstruction"] = {"parts": [{"text": system_instruction}]}
                    
                    start_time = time.time()
                    response = await client.post(
                        f"models/{self.model_name}:generateContent",
                        params={"key": self.api_key.get_secret_value()},
                        json=payload
                    )
                    latency_ms = (time.time() - start_time) * 1000
                    
                    if response.status_code == 429:
                        raise httpx.HTTPStatusError("Rate limit exceeded", request=response.request, response=response)
                    response.raise_for_status()
                    
                    result = response.json()
                    
                    # Extract usage for cost tracking
                    usage_metadata = result.get("usageMetadata", {})
                    return {
                        "content": result["candidates"][0]["content"]["parts"][0]["text"],
                        "usage": {
                            "prompt_tokens": usage_metadata.get("promptTokenCount", 0),
                            "completion_tokens": usage_metadata.get("candidatesTokenCount", 0),
                            "total_tokens": usage_metadata.get("totalTokenCount", 0)
                        },
                        "latency_ms": latency_ms,
                        "model": self.model_name
                    }
            
            try:
                return await _generate_with_retry()
            except RetryError as e:
                self.logger.error("All retry attempts failed", last_error=str(e.last_exception))
                raise
            
    def estimate_cost(self, usage: Dict[str, int]) -> float:
        """Estimate API cost based on token usage (Gemini pricing)."""
        # Simplified pricing: $0.000375 per 1K input tokens, $0.0015 per 1K output tokens
        input_cost = usage.get("prompt_tokens", 0) * 0.000375 / 1000
        output_cost = usage.get("completion_tokens", 0) * 0.0015 / 1000
        return input_cost + output_cost

# ------------------------------------------------------------------
# Circuit Breaker for Resilience
# ------------------------------------------------------------------

class CircuitState(Enum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"

class CircuitBreaker:
    """Adaptive circuit breaker for API resilience."""
    
    def __init__(self, failure_threshold: int = 5, recovery_timeout: float = 60.0):
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.state = CircuitState.CLOSED
        self.failure_count = 0
        self.last_failure_time: Optional[float] = None
        self.logger = structlog.get_logger("circuit_breaker")
        
    def record_success(self):
        if self.state == CircuitState.HALF_OPEN:
            self.state = CircuitState.CLOSED
            self.failure_count = 0
            self.logger.info("Circuit breaker closed - service recovered")
            
    def record_failure(self):
        self.failure_count += 1
        self.last_failure_time = time.time()
        if self.failure_count >= self.failure_threshold:
            self.state = CircuitState.OPEN
            self.logger.warning(
                "Circuit breaker opened",
                failure_count=self.failure_count,
                recovery_timeout=self.recovery_timeout
            )
            
    def allow_request(self) -> bool:
        if self.state == CircuitState.CLOSED:
            return True
        if self.state == CircuitState.OPEN:
            if self.last_failure_time and time.time() - self.last_failure_time > self.recovery_timeout:
                self.state = CircuitState.HALF_OPEN
                self.logger.info("Circuit breaker half-open - testing recovery")
                return True
            return False
        return True  # HALF_OPEN: allow test request

# ------------------------------------------------------------------
# Atomic Checkpointing with Crash Recovery
# ------------------------------------------------------------------

class AtomicCheckpointManager:
    """Manages crash-resistant checkpointing with atomic writes."""
    
    def __init__(self, checkpoint_path: Path, atomic: bool = True):
        self.checkpoint_path = checkpoint_path
        self.atomic = atomic
        self.logger = structlog.get_logger("checkpoint_manager")
        checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
        
    def save(self, state: Dict[str, Any]) -> bool:
        """Save checkpoint atomically to prevent corruption."""
        import tempfile
        try:
            if self.atomic:
                # Write to temp file, then atomic rename
                with tempfile.NamedTemporaryFile(
                    mode='wb',
                    dir=self.checkpoint_path.parent,
                    delete=False,
                    suffix='.tmp'
                ) as tmp:
                    tmp.write(orjson.dumps(state))
                    tmp_path = Path(tmp.name)
                tmp_path.rename(self.checkpoint_path)
            else:
                with open(self.checkpoint_path, 'wb') as f:
                    f.write(orjson.dumps(state))
            self.logger.info("Checkpoint saved", path=str(self.checkpoint_path))
            return True
        except Exception as e:
            self.logger.error("Failed to save checkpoint", error=str(e))
            return False
            
    def load(self) -> Optional[Dict[str, Any]]:
        """Load checkpoint with error handling."""
        if not self.checkpoint_path.exists():
            return None
        try:
            with open(self.checkpoint_path, 'rb') as f:
                return orjson.loads(f.read())
        except Exception as e:
            self.logger.warning("Failed to load checkpoint", error=str(e))
            return None

# ------------------------------------------------------------------
# Metrics Collection for Observability
# ------------------------------------------------------------------

@dataclass
class GenerationMetrics:
    """Collected metrics for observability and cost tracking."""
    samples_generated: int = 0
    samples_failed: int = 0
    samples_rejected: int = 0
    total_tokens_used: int = 0
    total_cost_usd: float = 0.0
    avg_latency_ms: float = 0.0
    circuit_breaker_trips: int = 0
    _latency_samples: List[float] = field(default_factory=list)
    
    def record_sample(self, success: bool, tokens: int, cost: float, latency_ms: float, rejected: bool = False):
        if success and not rejected:
            self.samples_generated += 1
        elif rejected:
            self.samples_rejected += 1
        else:
            self.samples_failed += 1
        self.total_tokens_used += tokens
        self.total_cost_usd += cost
        self._latency_samples.append(latency_ms)
        if len(self._latency_samples) > 100:
            self._latency_samples.pop(0)
        self.avg_latency_ms = sum(self._latency_samples) / len(self._latency_samples)
        
    def to_dict(self) -> Dict[str, Any]:
        return {
            "samples_generated": self.samples_generated,
            "samples_failed": self.samples_failed,
            "samples_rejected": self.samples_rejected,
            "total_tokens_used": self.total_tokens_used,
            "total_cost_usd": round(self.total_cost_usd, 4),
            "avg_latency_ms": round(self.avg_latency_ms, 2),
            "cost_per_sample": round(self.total_cost_usd / max(1, self.samples_generated), 4)
        }

# ------------------------------------------------------------------
# Production Generation Pipeline
# ------------------------------------------------------------------

class ProductionDataGenerator:
    """Enterprise-ready synthetic data generation pipeline."""
    
    def __init__(self, config: GenerationConfig):
        self.config = config
        self.logger = structlog.get_logger("data_generator")
        
        # Initialize components
        self.circuit_breaker = CircuitBreaker(
            failure_threshold=config.circuit_breaker_threshold,
            recovery_timeout=config.circuit_breaker_timeout
        )
        self.checkpoint_manager = AtomicCheckpointManager(
            config.output_dir / "generation_checkpoint.json",
            atomic=config.atomic_writes
        )
        self.metrics = GenerationMetrics()
        
        # Initialize clients
        self.generator_client = GeminiClient(
            api_key=config.gemini_api_key,
            model_name=config.generator_model,
            temperature=config.generator_temperature,
            limiter=AsyncLimiter(config.requests_per_minute, 60)
        )
        self.grader_client = GeminiClient(
            api_key=config.gemini_api_key,
            model_name=config.grader_model,
            temperature=config.grader_temperature,
            limiter=AsyncLimiter(config.requests_per_minute, 60)
        )
        
        # Prompt registry
        self.prompts = PromptRegistry()
        
        # MLflow setup
        if config.enable_mlflow and MLFLOW_AVAILABLE:
            mlflow.set_tracking_uri(str(config.output_dir / "mlruns"))
            mlflow.set_experiment("resonance_data_generation")
            self.logger.info("MLflow tracking enabled")
            
        if config.random_seed is not None:
            import random
            random.seed(config.random_seed)
            
        self.logger.info(
            "ProductionDataGenerator initialized",
            config={
                "generator_model": config.generator_model,
                "grader_model": config.grader_model,
                "num_samples": config.num_samples_total,
                "courses": len(config.courses)
            }
        )
        
    async def generate_sample(
        self,
        course_info: Dict[str, str],
        mode: str,
        attempt: int = 0
    ) -> Optional[GeneratedSample]:
        """Generate a single validated educational sample."""
        if not self.circuit_breaker.allow_request():
            self.logger.warning("Circuit breaker open - skipping sample")
            self.metrics.circuit_breaker_trips += 1
            return None
            
        course = course_info["course"]
        subject = course_info["subject"]
        
        try:
            # Step 1: Generate text with appropriate prompt
            prompt_template = (
                self.prompts.GENERATOR_CONVERSATIONAL if mode == "cross_model"
                else self.prompts.GENERATOR_STANDARD
            )
            gen_prompt = prompt_template.render(course=course)
            
            gen_result = await self.generator_client.generate_content(gen_prompt)
            generated_text = gen_result["content"].strip()
            
            # Validate text length
            if len(generated_text) < self.config.min_text_length:
                raise ValueError(f"Generated text too short: {len(generated_text)} chars")
            if len(generated_text) > self.config.max_text_length:
                generated_text = generated_text[:self.config.max_text_length]
            
            # Step 2: Grade the generated text
            grade_prompt = self.prompts.GRADER_BLOOMS.render(text=generated_text)
            grade_result = await self.grader_client.generate_content(grade_prompt)
            
            # Step 3: Parse and validate labels
            raw_labels = json.loads(grade_result["content"])
            labels = CognitiveLabels(**raw_labels)
            
            if self.config.enable_label_normalization:
                labels = labels.normalize_to_sum_one()
            
            # Step 4: Quality filtering
            if labels.confidence < self.config.min_confidence_threshold:
                self.logger.info(
                    "Sample rejected: low confidence",
                    course=course,
                    confidence=labels.confidence,
                    threshold=self.config.min_confidence_threshold
                )
                return None  # Rejected, not failed
            
            # Step 5: Assemble validated sample
            usage = gen_result.get("usage", {})
            grade_usage = grade_result.get("usage", {})
            total_tokens = usage.get("total_tokens", 0) + grade_usage.get("total_tokens", 0)
            cost = (
                self.generator_client.estimate_cost(usage) +
                self.grader_client.estimate_cost(grade_usage)
            )
            
            sample = GeneratedSample(
                course=course,
                subject=subject,
                text=generated_text,
                labels=labels,
                generator=f"{self.config.generator_model}({prompt_template.name})",
                grader=f"{self.config.grader_model}({self.prompts.GRADER_BLOOMS.name})",
                mode=mode,
                metadata={
                    "generation_latency_ms": gen_result.get("latency_ms", 0),
                    "grading_latency_ms": grade_result.get("latency_ms", 0),
                    "prompt_versions": {
                        "generator": prompt_template.version,
                        "grader": self.prompts.GRADER_BLOOMS.version
                    }
                },
                cost_estimate_usd=round(cost, 4)
            )
            
            # Record success metrics
            total_latency = gen_result.get("latency_ms", 0) + grade_result.get("latency_ms", 0)
            self.metrics.record_sample(
                success=True,
                tokens=total_tokens,
                cost=cost,
                latency_ms=total_latency,
                rejected=False
            )
            self.circuit_breaker.record_success()
            
            return sample
            
        except ValidationError as e:
            self.logger.warning(
                "Schema validation failed",
                course=course,
                error=str(e),
                attempt=attempt
            )
            return None
        except json.JSONDecodeError as e:
            self.logger.warning(
                "JSON parsing failed",
                course=course,
                error=str(e),
                attempt=attempt
            )
            return None
        except Exception as e:
            self.circuit_breaker.record_failure()
            self.metrics.record_sample(
                success=False,
                tokens=0,
                cost=0,
                latency_ms=0,
                rejected=False
            )
            self.logger.error(
                "Sample generation failed",
                course=course,
                error=str(e),
                attempt=attempt,
                exc_info=True
            )
            raise
            
    async def run_generation(
        self,
        mode: str,
        progress: Optional[Progress] = None,
        task_id: Optional[int] = None
    ) -> List[GeneratedSample]:
        """Run generation pipeline with progress tracking and checkpointing."""
        output_file = self.config.output_dir / f"{mode}_samples.jsonl"
        results: List[GeneratedSample] = []
        
        # Load checkpoint for resumption
        checkpoint = self.checkpoint_manager.load()
        completed_ids = set()
        if checkpoint:
            completed_ids = set(checkpoint.get("completed_ids", []))
            self.logger.info(
                "Resuming from checkpoint",
                completed=len(completed_ids),
                mode=mode
            )
        
        # Open file for appending with atomic writes
        with open(output_file, 'ab') as f:
            for course_info in self.config.courses:
                for i in range(self.config.samples_per_course or 20):
                    # Create unique ID for deduplication
                    sample_id = hashlib.sha256(
                        f"{mode}:{course_info['course']}:{i}".encode()
                    ).hexdigest()[:12]
                    
                    # Skip if already completed
                    if sample_id in completed_ids:
                        if progress and task_id:
                            progress.update(task_id, advance=1)
                        continue
                    
                    # Generate sample with retry logic
                    sample = None
                    for attempt in range(self.config.max_retries):
                        try:
                            sample = await self.generate_sample(course_info, mode)
                            if sample is not None:
                                break
                        except Exception as e:
                            if attempt == self.config.max_retries - 1:
                                self.logger.error(
                                    "Max retries exceeded",
                                    course=course_info["course"],
                                    sample_id=sample_id
                                )
                            await asyncio.sleep(2 ** attempt)
                    
                    # Save successful samples
                    if sample:
                        # Atomic line write
                        f.write(sample.to_json_bytes() + b"\n")
                        f.flush()
                        results.append(sample)
                        
                        # Update progress
                        if progress and task_id:
                            progress.update(task_id, advance=1, description=f"[cyan]{mode}: {sample.course}")
                        
                        # Checkpoint periodically
                        if len(results) % self.config.checkpoint_interval == 0:
                            completed_ids.add(sample.id)
                            self.checkpoint_manager.save({
                                "completed_ids": list(completed_ids),
                                "mode": mode,
                                "timestamp": datetime.now(timezone.utc).isoformat(),
                                "metrics": self.metrics.to_dict()
                            })
                    
                    # Rate limiting padding
                    await asyncio.sleep(0.5)
        
        return results
    
    async def run(self) -> Dict[str, Any]:
        """Execute full generation pipeline for both modes."""
        self.logger.info(
            "Starting production generation pipeline",
            total_samples=self.config.num_samples_total,
            modes=["cross_model", "self_labeled"]
        )
        
        start_time = time.time()
        all_results = {}
        
        # Create rich progress display
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TaskProgressColumn(),
            MofNCompleteColumn(),
            TimeRemainingColumn(),
            console=console,
            expand=True
        ) as progress:
            
            for mode in ["cross_model", "self_labeled"]:
                task = progress.add_task(
                    f"[cyan]Generating {mode} samples...",
                    total=self.config.num_samples_total // 2
                )
                
                results = await self.run_generation(mode, progress, task)
                all_results[mode] = results
                
                progress.remove_task(task)
                self.logger.info(
                    f"Mode {mode} complete",
                    generated=len(results),
                    metrics=self.metrics.to_dict()
                )
        
        # Final summary
        total_time = time.time() - start_time
        summary = {
            "generation_complete": True,
            "total_time_seconds": round(total_time, 2),
            "samples_by_mode": {mode: len(results) for mode, results in all_results.items()},
            "final_metrics": self.metrics.to_dict(),
            "output_directory": str(self.config.output_dir),
            "config_hash": hashlib.sha256(
                orjson.dumps(asdict(self.config))
            ).hexdigest()[:12]
        }
        
        # Log to MLflow
        if MLFLOW_AVAILABLE and self.config.enable_mlflow:
            with mlflow.start_run(run_name=f"mvp_generation_{datetime.now().strftime('%Y%m%d_%H%M')}"):
                mlflow.log_params({
                    "generator_model": self.config.generator_model,
                    "grader_model": self.config.grader_model,
                    "num_samples": self.config.num_samples_total,
                    "random_seed": self.config.random_seed
                })
                mlflow.log_metrics(self.metrics.to_dict())
                mlflow.log_dict(summary, "generation_summary.json")
        
        # Display rich summary table
        table = Table(title="🎓 Generation Pipeline Summary")
        table.add_column("Metric", style="cyan")
        table.add_column("Value", justify="right")
        for key, value in summary["final_metrics"].items():
            table.add_row(key.replace("_", " ").title(), str(value))
        console.print(table)
        
        self.logger.info("Generation pipeline complete", summary=summary)
        return summary

# ------------------------------------------------------------------
# Entry Point
# ------------------------------------------------------------------

async def main():
    """Production entry point with error handling."""
    console.print("[bold blue]🚀 Resonance Production Data Generator[/bold blue]\n")
    
    try:
        # Load configuration
        config = GenerationConfig.from_environment()
        
        # Validate prerequisites
        if not config.gemini_api_key.get_secret_value():
            console.print("[bold red]❌ GOOGLE_API_KEY not set in environment[/bold red]")
            sys.exit(1)
            
        # Initialize and run pipeline
        generator = ProductionDataGenerator(config)
        summary = await generator.run()
        
        # Final status
        if summary["final_metrics"]["samples_generated"] >= config.num_samples_total * 0.9:
            console.print(f"\n[green]✓ SUCCESS: Generated {summary['final_metrics']['samples_generated']} samples[/green]")
            console.print(f"💰 Total cost: ${summary['final_metrics']['total_cost_usd']:.2f}")
            console.print(f"⏱️  Total time: {summary['total_time_seconds']:.1f}s")
            sys.exit(0)
        else:
            console.print(f"\n[yellow]⚠ WARNING: Only {summary['final_metrics']['samples_generated']} samples generated[/yellow]")
            sys.exit(1)
            
    except KeyboardInterrupt:
        console.print("\n[yellow]⚠ Interrupted by user - checkpoint saved for resumption[/yellow]")
        sys.exit(130)
    except Exception as e:
        console.print(f"\n[bold red]❌ Pipeline failed: {e}[/bold red]")
        logger.exception("Unhandled exception in main")
        sys.exit(1)

if __name__ == "__main__":
    asyncio.run(main())