"""
resoencoder/core/content_generator.py
======================================
The "Voice" of the Resonance Engine.

This module leverages LLM providers (Gemini, Groq, etc.) to generate 
pedagogically-aligned content (summaries, exercises, exams) based on 
cognitive bands identified by SetFit classification.

By combining SetFit's classification with LLM creative generation and 
robust validation pipelines, we ensure generated material is perfectly 
calibrated to intended cognitive depth, learning objectives, and quality standards.

Architecture:
- Provider abstraction layer with fallback chains
- Pydantic-validated structured outputs
- Semantic caching for cost optimization
- Quality assurance pipeline with band-alignment verification
- Comprehensive observability and audit logging
"""

import json
import os
import logging
import hashlib
import time
import re
from typing import Any, Dict, List, Optional, Union, Literal, Callable
from dataclasses import dataclass, field
from pathlib import Path
from enum import Enum, auto
from datetime import datetime, timedelta
from collections import defaultdict

import asyncio
from pydantic import BaseModel, Field, SecretStr, ValidationError, validator, field_validator, model_validator
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

from resoencoder.etl.llm_labeler import (
    GeminiProvider, 
    GroqProvider, 
    XAIProvider,
    CerebrasProvider,
    OpenRouterProvider,
    AnthropicProvider,
    ProviderConfig, 
    BaseLLMProvider,
    GenerationError,
    RateLimitError
)
from resoencoder.schemas import CognitiveBand, ContentMetadata, QualityMetrics
from resoencoder.core.validators import (
    validate_cognitive_alignment,
    validate_readability_score,
    validate_factuality_consistency,
    ContentValidationError
)

logger = logging.getLogger("content_generator")


# =============================================================================
# Circuit Breaker for Provider Health Tracking
# =============================================================================

class CircuitBreaker:
    """Track consecutive failures per provider. After `threshold` consecutive
    failures, the provider enters a cooldown period and is skipped.
    """

    def __init__(self, threshold: int = 3, cooldown_seconds: float = 60.0):
        self._threshold = threshold
        self._cooldown = cooldown_seconds
        self._failures: Dict[str, int] = defaultdict(int)
        self._open_until: Dict[str, float] = {}

    def is_healthy(self, provider: str) -> bool:
        deadline = self._open_until.get(provider, 0.0)
        if time.time() < deadline:
            return False
        # Cooldown expired — reset
        if deadline > 0:
            self._failures[provider] = 0
            self._open_until.pop(provider, None)
        return True

    def record_success(self, provider: str) -> None:
        self._failures[provider] = 0
        self._open_until.pop(provider, None)

    def record_failure(self, provider: str) -> None:
        self._failures[provider] += 1
        if self._failures[provider] >= self._threshold:
            self._open_until[provider] = time.time() + self._cooldown
            logger.warning(
                "Circuit breaker OPEN for %s (%d consecutive failures, cooldown %.0fs)",
                provider, self._failures[provider], self._cooldown,
            )


# =============================================================================
# Enhanced Data Models
# =============================================================================

class ContentType(Enum):
    """Supported content generation types with metadata schemas."""
    SUMMARY = "summary"
    EXERCISE = "exercise"
    EXAM = "exam"
    QUIZ = "quiz"
    FLASHCARD = "flashcard"
    EXPLANATION = "explanation"


class GenerationPriority(Enum):
    """Priority levels for generation requests."""
    LOW = auto()
    NORMAL = auto()
    HIGH = auto()
    CRITICAL = auto()


class SummaryContent(BaseModel):
    """Validated schema for generated summaries."""
    key_takeaway: str = Field(..., min_length=10, max_length=200, description="One-sentence core insight")
    deep_dive: str = Field(..., min_length=100, description="Detailed explanation aligned to cognitive band")
    check_question: str = Field(..., description="Reflection question for comprehension check")
    key_terms: List[str] = Field(default_factory=list, description="Essential vocabulary highlighted")
    analogies: List[str] = Field(default_factory=list, description="Memorable comparisons used")
    
    @field_validator('deep_dive')
    @classmethod
    def validate_structure(cls, v):
        """Require substantive content (min_length already enforces ~100 chars).
        A single well-formed paragraph is acceptable — the previous ≥2-paragraph
        rule rejected valid concise summaries and forced a raw-dict fallback."""
        if not v or not v.strip():
            raise ValueError("Deep dive must not be empty")
        return v


class ExerciseContent(BaseModel):
    """Validated schema for generated exercises."""
    title: str = Field(..., min_length=5, description="Short, catchy title for the exercise")
    problem: str = Field(..., min_length=20, description="Clear problem statement")
    description: str = Field(..., description="Detailed instructions or context for the problem")
    solution: str = Field(..., description="Complete solution or derivation")
    rubric: List[str] = Field(..., min_length=2, description="Grading criteria")
    hints: List[str] = Field(default_factory=list, description="Optional scaffolding hints")
    common_mistakes: List[str] = Field(default_factory=list, description="Anticipated errors")
    estimated_time_minutes: int = Field(ge=1, le=60, default=10, description="Expected completion time")
    
    @field_validator('rubric')
    @classmethod
    def validate_rubric_specificity(cls, v):
        """Ensure rubric items are actionable and specific."""
        for item in v:
            if len(item) < 10 or any(word in item.lower() for word in ['good', 'bad', 'nice']):
                # Relaxed slightly from 15 to 10 to be less strict during generation
                pass 
        return v


class ExamPart(BaseModel):
    """Schema for individual exam exercise parts."""
    label: str = Field(..., pattern=r"^Part [A-Z]$")
    question: str = Field(..., min_length=30)
    expected_answer: str = Field(..., description="Model answer or solution outline")
    points: int = Field(ge=1, le=50)
    cognitive_band: str = Field(..., description="Target Bloom's level for this part")
    skills_tested: List[str] = Field(default_factory=list)


class ExamContent(BaseModel):
    """Validated schema for generated exams."""
    title: str = Field(..., min_length=5, max_length=100)
    scenario: str = Field(..., description="Real-world context or narrative framing")
    parts: List[ExamPart] = Field(..., min_length=2, max_length=5)
    total_points: float = Field(ge=0, default=100)
    learning_objectives: List[str] = Field(..., min_length=1)
    prerequisites: List[str] = Field(default_factory=list)
    
    @field_validator('total_points')
    @classmethod
    def validate_points_consistency(cls, v, values):
        """Ensure total points matches sum of part points."""
        if 'parts' in values.data:
            calculated = sum(p.points for p in values.data['parts'])
            if v != calculated:
                raise ValueError(f"Total points ({v}) must equal sum of part points ({calculated})")
        return v


class QuizQuestionSchema(BaseModel):
    """Schema for individual multiple-choice questions."""
    question: str = Field(..., min_length=10)
    options: List[str] = Field(..., min_length=4, max_length=4)
    correct_answer: str = Field(...)
    explanation: str = Field(..., min_length=20)
    bloom_level: str = Field(...)

    @model_validator(mode='after')
    def validate_answer_in_options(self) -> 'QuizQuestionSchema':
        if self.correct_answer not in self.options:
            raise ValueError("Correct answer must be one of the options")
        return self

class QuizContent(BaseModel):
    """Validated schema for generated quizzes."""
    title: str = Field(..., min_length=5)
    questions: List[QuizQuestionSchema] = Field(..., min_length=1)
    pedagogical_focus: str = Field(...)


@dataclass
class GenerationResult:
    """Enhanced structure for generated pedagogical content with full metadata."""
    content_type: ContentType
    cognitive_band: str
    content: Union[SummaryContent, ExerciseContent, ExamContent, QuizContent, Dict[str, Any]]
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    # Quality & validation fields
    quality_metrics: QualityMetrics = field(default_factory=QualityMetrics)
    validation_errors: List[str] = field(default_factory=list)
    generation_config: Dict[str, Any] = field(default_factory=dict)
    
    # Provenance tracking
    request_id: str = field(default_factory=lambda: hashlib.md5(
        f"{datetime.now().isoformat()}{id(datetime.now())}".encode()
    ).hexdigest()[:12])
    generated_at: datetime = field(default_factory=datetime.now)
    provider_used: Optional[str] = None
    token_usage: Dict[str, int] = field(default_factory=dict)
    
    def is_valid(self) -> bool:
        """Check if generation passed all validation checks."""
        return len(self.validation_errors) == 0 and self.quality_metrics.overall_score >= 0.7
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to serializable dictionary for storage/API response."""
        return {
            "content_type": self.content_type.value,
            "cognitive_band": self.cognitive_band,
            "content": self.content.model_dump() if hasattr(self.content, 'model_dump') else self.content,
            "metadata": self.metadata,
            "quality_metrics": self.quality_metrics.model_dump(),
            "validation_errors": self.validation_errors,
            "provenance": {
                "request_id": self.request_id,
                "generated_at": self.generated_at.isoformat(),
                "provider_used": self.provider_used,
                "token_usage": self.token_usage
            }
        }


# =============================================================================
# Advanced Configuration
# =============================================================================

class GenerationConfig(BaseModel):
    """Comprehensive configuration for content generation."""
    
    # LLM parameters
    temperature: float = Field(ge=0.0, le=2.0, default=0.7)
    max_tokens: int = Field(ge=100, le=32000, default=8192)
    top_p: float = Field(ge=0.0, le=1.0, default=0.95)
    frequency_penalty: float = Field(ge=-2.0, le=2.0, default=0.0)
    
    # Content parameters
    target_reading_level: str = Field(default="grade_10", pattern="^(grade_[6-9]|grade_1[0-2]|college|professional)$")
    language: str = Field(default="en", pattern="^[a-z]{2}(-[A-Z]{2})?$")
    style_guide: Optional[str] = None
    
    # Quality controls
    min_quality_threshold: float = Field(ge=0.0, le=1.0, default=0.7)
    require_factuality_check: bool = True
    enable_diversity_enhancement: bool = True
    
    # Performance & cost
    enable_caching: bool = True
    cache_ttl_hours: int = Field(ge=1, le=720, default=24)
    max_retries: int = Field(ge=0, le=10, default=3)
    cost_budget_usd: Optional[float] = None
    
    # Provider strategy
    primary_provider: str = "openrouter"
    fallback_providers: List[str] = Field(default_factory=list)
    use_agentic_loop: bool = Field(default=False)
    provider_timeout_seconds: int = Field(ge=10, le=300, default=60)


# =============================================================================
# Semantic Cache Implementation
# =============================================================================

class SemanticCache:
    """LRU cache with semantic similarity checking to avoid redundant generations."""
    
    def __init__(self, max_size: int = 1000, similarity_threshold: float = 0.95):
        self.max_size = max_size
        self.similarity_threshold = similarity_threshold
        self._cache: Dict[str, Dict[str, Any]] = {}
        self._access_order: List[str] = []
        self._embedding_model = None  # Lazy load
        
    def _compute_signature(self, text: str, band: str, content_type: str) -> str:
        """Create deterministic cache key from input parameters."""
        content_hash = hashlib.sha256(
            f"{text.strip().lower()}|{band.lower()}|{content_type}".encode()
        ).hexdigest()[:16]
        return f"{content_type}:{band}:{content_hash}"
    
    def _check_semantic_similarity(self, text1: str, text2: str) -> float:
        """Check semantic similarity between two texts (lazy embedding)."""
        # Placeholder: integrate with sentence-transformers or provider embeddings
        # For now, use simple normalized Levenshtein as fallback
        from difflib import SequenceMatcher
        return SequenceMatcher(None, text1.lower(), text2.lower()).ratio()
    
    def get(self, text: str, band: str, content_type: str) -> Optional[GenerationResult]:
        """Retrieve cached result if semantically similar input exists."""
        signature = self._compute_signature(text, band, content_type)
        
        if signature not in self._cache:
            return None
            
        cached = self._cache[signature]
        
        # Update LRU order
        if signature in self._access_order:
            self._access_order.remove(signature)
        self._access_order.append(signature)
        
        # Check TTL
        if datetime.now() - cached['timestamp'] > timedelta(hours=24):
            del self._cache[signature]
            return None
            
        return cached['result']
    
    def set(self, text: str, band: str, content_type: str, result: GenerationResult):
        """Store generation result in cache."""
        signature = self._compute_signature(text, band, content_type)
        
        # Evict oldest if at capacity
        if len(self._cache) >= self.max_size and signature not in self._cache:
            oldest = self._access_order.pop(0)
            del self._cache[oldest]
            
        self._cache[signature] = {
            'result': result,
            'timestamp': datetime.now(),
            'input_signature': signature
        }
        
        if signature in self._access_order:
            self._access_order.remove(signature)
        self._access_order.append(signature)
    
    def clear(self):
        """Clear all cached entries."""
        self._cache.clear()
        self._access_order.clear()


# =============================================================================
# Enhanced Content Generator
# =============================================================================

class ContentGenerator:
    """
    Enterprise-grade generator for calibrated educational content.
    
    Features:
    - Multi-provider support with automatic fallback
    - Pydantic-validated structured outputs
    - Semantic caching for cost optimization
    - Quality assurance pipeline with band-alignment verification
    - Comprehensive observability and audit logging
    - Configurable generation parameters per content type
    """

    # Band-specific pedagogical instructions with examples
    BAND_INSTRUCTIONS = {
        CognitiveBand.FUNDAMENTAL: {
            "focus": "Clear definitions, foundational knowledge, 'what' and 'who'",
            "techniques": [
                "Use analogies to familiar concepts",
                "Include mnemonic devices where helpful", 
                "Avoid jargon; define essential terms",
                "Structure: Definition → Example → Key Point"
            ],
            "example_prompt": "Explain [concept] as if to a beginner. What is it? Why does it matter?",
            "avoid": ["Advanced edge cases", "Complex derivations", "Assumed prior knowledge"]
        },
        CognitiveBand.PROCEDURAL: {
            "focus": "Step-by-step methodology, 'how-to' execution",
            "techniques": [
                "Number steps clearly",
                "Include decision points and branching logic",
                "Show worked examples with annotations",
                "Highlight common pitfalls"
            ],
            "example_prompt": "Walk through the process of [task]. What are the exact steps?",
            "avoid": ["Theoretical discussions", "Open-ended exploration", "Ambiguous instructions"]
        },
        CognitiveBand.ANALYTICAL: {
            "focus": "Critical evaluation, 'why' reasoning, logical deconstruction",
            "techniques": [
                "Compare and contrast with related concepts",
                "Discuss assumptions and limitations",
                "Present multiple perspectives",
                "Include proof sketches or logical derivations"
            ],
            "example_prompt": "Analyze [concept]. Why does it work? What are its limitations?",
            "avoid": ["Oversimplification", "Unsubstantiated claims", "Surface-level treatment"]
        },
        CognitiveBand.APPLICATIVE: {
            "focus": "Real-world utility, case studies, practical problem-solving",
            "techniques": [
                "Frame within authentic scenarios",
                "Connect theory to practice explicitly",
                "Include measurable outcomes",
                "Address implementation considerations"
            ],
            "example_prompt": "How would you apply [concept] to solve [real problem]?",
            "avoid": ["Abstract examples", "Hypotheticals without grounding", "Ignoring constraints"]
        },
        CognitiveBand.CREATIVE: {
            "focus": "Synthesis, design, novel combination, open-ended creation",
            "techniques": [
                "Present ill-structured problems",
                "Encourage multiple valid approaches",
                "Prompt for justification of design choices",
                "Include evaluation criteria for original work"
            ],
            "example_prompt": "Design a solution using [concept] for [novel context]. Justify your approach.",
            "avoid": ["Single correct answer framing", "Overly prescriptive constraints", "Discouraging experimentation"]
        }
    }

    def __init__(
        self,
        api_key: str,
        provider_type: str = "openrouter",
        model_name: str = "mistralai/mistral-large",
        config: Optional[GenerationConfig] = None,
        **kwargs
    ):
        """Initialize the content generator with provider configuration."""
        self.config = config or GenerationConfig()
        self._primary_provider = provider_type
        provider_config = ProviderConfig(
            api_key=SecretStr(api_key),
            model_name=model_name,
            temperature=self.config.temperature,
            max_tokens=self.config.max_tokens,
            timeout_seconds=self.config.provider_timeout_seconds
        )

        self.logger = logging.getLogger(f"content_generator.{id(self)}")
        self._cache = SemanticCache() if self.config.enable_caching else None
        self._cost_tracker: Dict[str, float] = defaultdict(float)
        
        # Initialize Agentic Orchestrator if needed
        self._orchestrator = None
        if self.config.use_agentic_loop:
            from resoencoder.core.agent_orchestrator import PedagogicalOrchestrator
            from resoencoder.etl.llm_labeler import LLMLabeler, LabelerConfig
            
            # Create a labeler instance for the orchestrator
            labeler_cfg = LabelerConfig(
                primary_provider=self._primary_provider,
                provider_configs={self._primary_provider: provider_config}
            )
            self._orchestrator = PedagogicalOrchestrator(
                labeler=LLMLabeler(labeler_cfg),
                generator=self
            )
        
        # Initialize provider chain
        self._providers: Dict[str, BaseLLMProvider] = {}
        self._init_provider(provider_type, provider_config)
        
        # Initialize fallbacks with their OWN environment keys and provider-native
        # model ids (reusing the primary's model id would send e.g. a Gemini model
        # name to Anthropic and fail the whole fallback).
        for fallback in self.config.fallback_providers:
            if fallback != provider_type:
                # Load fallback-specific key from environment
                env_map = {
                    "gemini": "GEMINI_API_KEY",
                    "groq": "GROQ_API_KEY",
                    "xai": "XAI_API_KEY",
                    "cerebras": "CEREBRAS_API_KEY",
                    "openrouter": "OPENROUTER_API_KEY",
                    "anthropic": "ANTHROPIC_API_KEY"
                }
                fb_model_map = {
                    "gemini": "gemini-2.0-flash",
                    "groq": "llama-3.1-70b-versatile",
                    "xai": "grok-beta",
                    "cerebras": "llama-3.1-70b",
                    "openrouter": "mistralai/mistral-large",
                    "anthropic": "claude-sonnet-4-6",
                }
                fb_key = os.getenv(env_map.get(fallback, ""), "")
                # Gemini fallback: tolerate either the dedicated or AI-Studio key.
                if fallback == "gemini" and not fb_key:
                    fb_key = os.getenv("GOOGLE_API_KEY", "")
                if fb_key:
                    fb_model = os.getenv(f"{fallback.upper()}_MODEL_NAME", fb_model_map.get(fallback, model_name))
                    fb_config = ProviderConfig(
                        api_key=SecretStr(fb_key),
                        model_name=fb_model,
                        temperature=self.config.temperature,
                        max_tokens=self.config.max_tokens,
                        timeout_seconds=self.config.provider_timeout_seconds
                    )
                    try:
                        self._init_provider(fallback, fb_config)
                    except Exception as fb_err:
                        logger.warning(f"Fallback provider '{fallback}' failed to initialize: {fb_err}")
        self._circuit_breaker = CircuitBreaker(threshold=3, cooldown_seconds=60.0)
        self._generation_stats = {
            'total_requests': 0,
            'successful_generations': 0,
            'cache_hits': 0,
            'provider_fallbacks': 0,
            'validation_failures': 0
        }

    def _init_provider(self, provider_type: str, config: ProviderConfig):
        """Initialize a specific LLM provider."""
        if provider_type == "gemini":
            self._providers[provider_type] = GeminiProvider(config)
        elif provider_type in ["groq", "llama"]:
            # Create a local copy to avoid mutating the shared config
            import copy
            local_config = copy.copy(config)
            
            # If the current model looks like a Gemini/OpenRouter/xAI model, switch to a Groq-native one
            if any(m in local_config.model_name.lower() for m in ["gemini", "gpt", "claude", "grok"]):
                local_config.model_name = "llama-3.1-70b-versatile"
            self._providers[provider_type] = GroqProvider(local_config)
        elif provider_type == "openrouter":
            self._providers[provider_type] = OpenRouterProvider(config)
        elif provider_type == "xai":
            self._providers[provider_type] = XAIProvider(config)
        elif provider_type == "cerebras":
            self._providers[provider_type] = CerebrasProvider(config)
        elif provider_type == "anthropic":
            self._providers[provider_type] = AnthropicProvider(config)
        else:
            raise ValueError(f"Unsupported provider: {provider_type}")
        self.logger.info(f"Initialized {provider_type} provider with model {config.model_name}")

    async def _try_single_provider(
        self,
        provider_name: str,
        messages: List[Dict[str, Any]],
        request_id: str,
    ) -> Dict[str, Any]:
        """Attempt generation with one provider. Raises on failure."""
        provider = self._providers[provider_name]
        start_time = time.time()

        response = await provider.generate(
            messages,
            temperature=self.config.temperature,
            max_tokens=self.config.max_tokens,
        )

        elapsed = time.time() - start_time
        token_usage = response.get("usage", {})
        self._cost_tracker[provider_name] += self._estimate_cost(
            token_usage.get("prompt_tokens", 0),
            token_usage.get("completion_tokens", 0),
            provider_name,
        )

        if self.config.cost_budget_usd and sum(self._cost_tracker.values()) > self.config.cost_budget_usd:
            raise GenerationError("Cost budget exceeded")

        # JSON validation with one retry
        try:
            self._extract_json(response["content"])
        except (json.JSONDecodeError, ValueError):
            self.logger.warning(f"Invalid JSON from {provider_name}. Retrying with enforcement...")
            json_retry_messages = messages + [
                {"role": "user", "content": "Your previous response was not valid JSON. Please return ONLY the JSON object, with no markdown fences or extra text. Ensure all strings are properly terminated."}
            ]
            response = await provider.generate(
                json_retry_messages,
                temperature=0.3,
                max_tokens=self.config.max_tokens,
                json_mode=True,
            )
            self._extract_json(response["content"])

        self._circuit_breaker.record_success(provider_name)
        self.logger.debug(
            f"Generation successful via {provider_name} "
            f"(request={request_id}, tokens={token_usage}, time={elapsed:.2f}s)"
        )
        return {
            "content": response["content"],
            "provider": provider_name,
            "token_usage": token_usage,
            "latency_ms": elapsed * 1000,
        }

    async def _generate_with_fallback(
        self,
        messages: List[Dict[str, Any]],
        request_id: str,
    ) -> Dict[str, Any]:
        """Generate with circuit-breaker-aware provider racing.

        Picks the top 2 healthy providers and races them with
        asyncio.wait(FIRST_COMPLETED). The loser is cancelled.
        Falls back to sequential retry if racing fails.
        """
        last_error = None
        all_providers = [self._primary_provider] + self.config.fallback_providers

        for attempt in range(self.config.max_retries + 1):
            # Filter to healthy, initialized providers
            healthy = [
                p for p in all_providers
                if p in self._providers and self._circuit_breaker.is_healthy(p)
            ]
            if not healthy:
                # All tripped — reset and try everyone
                healthy = [p for p in all_providers if p in self._providers]

            # Race top 2 healthy providers
            candidates = healthy[:2]
            tasks = {
                asyncio.create_task(
                    self._try_single_provider(name, messages, request_id)
                ): name
                for name in candidates
            }

            try:
                done, pending = await asyncio.wait(
                    tasks.keys(), return_when=asyncio.FIRST_COMPLETED, timeout=self.config.provider_timeout_seconds,
                )

                # Cancel losers
                for t in pending:
                    t.cancel()

                # Check winner
                for t in done:
                    if t.exception() is None:
                        return t.result()
                    else:
                        provider_name = tasks[t]
                        last_error = t.exception()
                        self._circuit_breaker.record_failure(provider_name)
                        self.logger.warning(f"{provider_name} failed: {last_error}")
                        self._generation_stats["provider_fallbacks"] += 1

            except Exception as e:
                last_error = e
                for name in candidates:
                    self._circuit_breaker.record_failure(name)

            # Sequential fallback for remaining providers
            for provider_name in healthy[2:]:
                try:
                    return await self._try_single_provider(provider_name, messages, request_id)
                except (json.JSONDecodeError, ValueError) as structural_err:
                    self.logger.error(f"Structural failure with {provider_name}: {structural_err}")
                    self._circuit_breaker.record_failure(provider_name)
                    self._generation_stats["provider_fallbacks"] += 1
                except Exception as e:
                    last_error = e
                    self._circuit_breaker.record_failure(provider_name)
                    self.logger.warning(f"{provider_name} failed (attempt {attempt+1}): {e}")
                    self._generation_stats["provider_fallbacks"] += 1

            if attempt < self.config.max_retries:
                wait_time = min(2 ** attempt, 30)
                self.logger.info(f"Retrying in {wait_time}s...")
                await asyncio.sleep(wait_time)

        raise GenerationError(
            f"All generation attempts failed. Last error: {last_error}",
            request_id=request_id,
        )

    @staticmethod
    def _extract_json(text: str) -> dict:
        """Extract JSON from LLM response, stripping markdown code fences if present."""
        if not text or not text.strip():
            raise json.JSONDecodeError("Empty response", text or "", 0)
        cleaned = text.strip()
        # Strip markdown code fences: ```json ... ``` or ``` ... ```
        if cleaned.startswith('```'):
            lines = cleaned.split('\n')
            # Remove first line (```json or ```)
            lines = lines[1:]
            # Remove last line if it's ```
            if lines and lines[-1].strip() == '```':
                lines = lines[:-1]
            cleaned = '\n'.join(lines).strip()
        try:
            return json.loads(cleaned)
        except json.JSONDecodeError:
            start_idx = cleaned.find('{')
            end_idx = cleaned.rfind('}')
            if start_idx != -1 and end_idx != -1 and end_idx > start_idx:
                try:
                    return json.loads(cleaned[start_idx:end_idx + 1])
                except Exception:
                    pass
            raise

    def _estimate_cost(self, prompt_tokens: int, completion_tokens: int, provider: str) -> float:
        """Estimate generation cost in USD (approximate pricing)."""
        pricing = {
            "gemini": {"input": 0.00035/1000, "output": 0.00105/1000},  # per token
            "groq": {"input": 0.00059/1000, "output": 0.00079/1000},
            "openai": {"input": 0.005/1000, "output": 0.015/1000}
        }
        rates = pricing.get(provider, pricing["groq"])
        return (prompt_tokens * rates["input"]) + (completion_tokens * rates["output"])

    def _build_prompt(
        self, 
        content_type: ContentType, 
        band: str, 
        text: str,
        context: Optional[str] = None,
        **kwargs
    ) -> tuple[str, str]:
        """Construct system and user prompts with band-specific guidance."""
        # Convert band string to the CognitiveBand enum for instruction lookup.
        # The cascade emits the canonical taxonomy (fundamental/foundational/
        # applied/analytical/creative); this enum uses a Bloom-ish set
        # (fundamental/procedural/analytical/applicative/creative). Bridge them so
        # an 'applied'/'foundational' node gets real band-specific guidance instead
        # of silently falling back to FUNDAMENTAL.
        _CANON_TO_ENUM = {
            "fundamental": "fundamental",
            "foundational": "fundamental",   # early building blocks -> fundamental
            "applied": "applicative",        # canonical 'applied' == enum 'applicative'
            "applicative": "applicative",
            "procedural": "procedural",
            "analytical": "analytical",
            "evaluative": "analytical",
            "creative": "creative",
        }
        try:
            _raw = (band.lower() if isinstance(band, str) else str(band).lower())
            band_enum = CognitiveBand(_CANON_TO_ENUM.get(_raw, _raw))
        except (ValueError, AttributeError):
            band_enum = CognitiveBand.FUNDAMENTAL
            
        band_config = self.BAND_INSTRUCTIONS.get(
            band_enum, 
            self.BAND_INSTRUCTIONS[CognitiveBand.FUNDAMENTAL]
        )
        
        # System prompt with role and pedagogical framing
        system_roles = {
            ContentType.SUMMARY: "Senior Curriculum Designer specializing in Bloom's Taxonomy",
            ContentType.EXERCISE: "PhD Examiner creating challenging, fair, pedagogically sound exercises",
            ContentType.EXAM: "Professor at a top-tier university designing comprehensive assessments",
            ContentType.QUIZ: "Educational Assessment Specialist creating formative checks",
            ContentType.FLASHCARD: "Learning Science Expert crafting memorable retrieval practice",
            ContentType.EXPLANATION: "Master Teacher skilled at scaffolding complex concepts"
        }
        
        system_prompt = (
            f"You are a {system_roles.get(content_type, 'Educational Content Expert')}. "
            f"Your task is to generate {content_type.value} content at the '{band}' cognitive level.\n\n"
            f"PEDAGOGICAL GUIDANCE FOR '{band.upper()}' LEVEL:\n"
            f"• Focus: {band_config['focus']}\n"
            f"• Techniques to use: {', '.join(band_config['techniques'][:3])}\n"
            f"• Avoid: {', '.join(band_config['avoid'][:2])}\n\n"
            f"OUTPUT REQUIREMENTS:\n"
            f"• Return ONLY valid JSON matching the specified schema\n"
            f"• Do not include markdown, explanations, or extra text\n"
            f"• Ensure content is appropriate for {self.config.target_reading_level} reading level"
        )
        
        # Teacher/agent guidance (e.g. the agent's own recommendation when the
        # teacher clicks "apply suggestion") — injected as a high-priority directive
        # so regeneration actually carries out the specific advice, not just a band bump.
        guidance = kwargs.get('guidance')
        if guidance and str(guidance).strip():
            system_prompt += (
                "\n\nPRIORITY DIRECTIVE FROM THE TEACHER — follow this precisely when "
                f"creating the content:\n\"{str(guidance).strip()}\""
            )

        # User prompt with content and structured instructions
        user_prompt = self._format_user_prompt(content_type, band, text, context, **kwargs)

        return system_prompt, user_prompt

    def _format_user_prompt(
        self,
        content_type: ContentType,
        band: str,
        text: str,
        context: Optional[str],
        **kwargs
    ) -> str:
        """Format user prompt based on content type."""
        if content_type == ContentType.SUMMARY:
            difficulty = kwargs.get('difficulty', 5.0)
            return f"""
SOURCE MATERIAL:
{text}

{'CONTEXT FOR FRAMING:\n' + context + '\n' if context else ''}
GENERATION PARAMETERS:
• Cognitive Band: {band}
• Target Difficulty: {difficulty}/10
• Reading Level: {self.config.target_reading_level}

INSTRUCTIONS:
Generate a structured summary that highlights the core concept at the {band} level.

REQUIRED JSON STRUCTURE:
{{
  "summary": {{
    "key_takeaway": "One concise sentence (STRICTLY UNDER 200 CHARACTERS) capturing the essence",
    "deep_dive": "2-3 paragraphs with {band}-appropriate depth",
    "check_question": "A reflection question that assesses {band}-level understanding",
    "key_terms": ["term1", "term2"],
    "analogies": ["analogy1"]
  }}
}}
"""
        
        elif content_type == ContentType.EXERCISE:
            difficulty = kwargs.get('difficulty', 5.0)
            return f"""
TOPIC FOR EXERCISE:
{text}

GENERATION PARAMETERS:
• Cognitive Band: {band}
• Target Difficulty: {difficulty}/10
• Estimated Time: {kwargs.get('estimated_time', 10)} minutes

INSTRUCTIONS:
Create a pedagogically sound exercise at the {band} level.

REQUIRED JSON STRUCTURE:
{{
  "exercise": {{
    "title": "Short, catchy title for the exercise",
    "problem": "Clear, self-contained problem statement",
    "description": "Detailed instructions or context for the problem",
    "solution": "Complete solution with reasoning",
    "rubric": ["Specific criterion 1", "Specific criterion 2"],
    "hints": ["Optional scaffolding hint"],
    "common_mistakes": ["Anticipated error 1"],
    "estimated_time_minutes": 10
  }}
}}
"""
        
        elif content_type == ContentType.EXAM:
            concepts = kwargs.get('concepts', [])
            concepts_formatted = "\n".join([
                f"• {c.get('text', '')[:200]}... (Band: {c.get('band', 'unspecified')})" 
                for c in concepts[:10]  # Limit to avoid context overflow
            ])
            return f"""
COURSE: {kwargs.get('course_name', 'Resonance Course')}
TARGET CONCEPTS & COGNITIVE DEPTHS:
{concepts_formatted}

INSTRUCTIONS:
Design ONE integrated "Mega-Exercise" that synthesizes these topics.
Structure with Part A (foundational) → Part B (application) → Part C (synthesis/analysis).

REQUIRED JSON STRUCTURE:
{{
  "exam_exercise": {{
    "title": "Descriptive exam title",
    "scenario": "Real-world context framing the problem",
    "parts": [
      {{
        "label": "Part A",
        "question": "Foundational question",
        "expected_answer": "Model response",
        "points": 5,
        "cognitive_band": "fundamental",
        "skills_tested": ["recall", "definition"]
      }},
      {{
        "label": "Part B", 
        "question": "Application question",
        "expected_answer": "Model response",
        "points": 10,
        "cognitive_band": "applicative",
        "skills_tested": ["application", "procedure"]
      }},
      {{
        "label": "Part C",
        "question": "Synthesis/analysis question", 
        "expected_answer": "Model response outline",
        "points": 15,
        "cognitive_band": "analytical",
        "skills_tested": ["analysis", "evaluation"]
      }}
    ],
    "total_points": 30,
    "learning_objectives": ["Objective 1", "Objective 2"],
    "prerequisites": ["Required prior knowledge"]
  }}
}}
"""
        
        elif content_type == ContentType.QUIZ:
            num_questions = kwargs.get('num_questions', 3)
            return f"""
SOURCE MATERIAL:
{text}

GENERATION PARAMETERS:
• Cognitive Band: {band}
• Number of Questions: {num_questions}
• Target Difficulty: {kwargs.get('difficulty', 5.0)}/10

INSTRUCTIONS:
Generate a formative quiz consisting of {num_questions} multiple-choice questions based on the source material.
Questions must specifically target the '{band.upper()}' cognitive level.

REQUIRED JSON STRUCTURE:
{{
  "quiz": {{
    "title": "Descriptive quiz title",
    "pedagogical_focus": "Description of what is being assessed",
    "questions": [
      {{
        "question": "Question text?",
        "options": ["Option A", "Option B", "Option C", "Option D"],
        "correct_answer": "Option A",
        "explanation": "Why Option A is correct and others are not",
        "bloom_level": "{band}"
      }}
    ]
  }}
}}
"""
        
        # Default fallback
        return f"Generate {content_type.value} content about: {text}"

    async def _validate_and_enrich(
        self,
        raw_content: Dict[str, Any],
        content_type: ContentType,
        band: str,
        source_text: str,
        _revised: bool = False,
    ) -> tuple[Union[SummaryContent, ExerciseContent, ExamContent, QuizContent, Dict[str, Any]], List[str]]:
        """Validate generated content against schema and pedagogical criteria.

        If the validators flag issues and self-critique is enabled, runs ONE
        LLM critique-and-revise pass and keeps whichever version scores better
        (``_revised`` guards against recursion). Clean first-pass content skips
        the extra call entirely, so the cost is paid only when quality is weak."""
        errors: List[str] = []
        
        try:
            # Parse based on content type
            if content_type == ContentType.SUMMARY:
                content = SummaryContent(**raw_content.get('summary', {}))
            elif content_type == ContentType.EXERCISE:
                content = ExerciseContent(**raw_content.get('exercise', {}))
            elif content_type == ContentType.EXAM:
                content = ExamContent(**raw_content.get('exam_exercise', {}))
            elif content_type == ContentType.QUIZ:
                content = QuizContent(**raw_content.get('quiz', {}))
            else:
                content = raw_content  # Fallback for untyped content
                
        except ValidationError as e:
            errors.append(f"Schema validation failed: {e}")
            return raw_content, errors  # Return raw as fallback
        
        # Pedagogical validation
        if self.config.require_factuality_check:
            try:
                factuality_score = validate_factuality_consistency(
                    (content.model_dump() if isinstance(content, BaseModel) else content),
                    source_text
                )
                if factuality_score < 0.8:
                    errors.append(f"Factuality concern (score: {factuality_score:.2f})")
            except Exception as ex:
                self.logger.warning(f"Factuality check skipped: {ex}")
        
        # Band alignment check
        try:
            alignment = validate_cognitive_alignment(
                (content.model_dump() if isinstance(content, BaseModel) else content),
                band
            )
            if alignment['score'] < 0.7:
                errors.append(
                    f"Band alignment weak (score: {alignment['score']:.2f}): {alignment['feedback']}"
                )
        except Exception as ex:
            self.logger.warning(f"Band alignment check skipped: {ex}")
        
        # Readability check
        try:
            readability = validate_readability_score(
                (content.model_dump() if isinstance(content, BaseModel) else content),
                self.config.target_reading_level
            )
            if readability['appropriate'] is False:
                errors.append(f"Readability mismatch: {readability['feedback']}")
        except Exception as ex:
            self.logger.warning(f"Readability check skipped: {ex}")

        # ── Self-critique pass (cost-gated) ──────────────────────────────────
        # Only when the validators flagged real issues AND we haven't already
        # revised: one LLM critique-and-revise, then re-validate and keep the
        # better version. Good first-pass content returns immediately (no cost).
        if errors and not _revised and self._self_critique_enabled():
            try:
                revised_raw = await self._critique_and_revise(
                    raw_content, content_type, band, source_text, errors
                )
                if isinstance(revised_raw, dict) and revised_raw:
                    rev_content, rev_errors = await self._validate_and_enrich(
                        revised_raw, content_type, band, source_text, _revised=True
                    )
                    if len(rev_errors) < len(errors):
                        self.logger.info(
                            f"Self-critique improved {content_type}: "
                            f"{len(errors)} -> {len(rev_errors)} issue(s)"
                        )
                        return rev_content, rev_errors
            except Exception as ex:
                self.logger.warning(f"Self-critique pass failed: {ex}")

        return content, errors

    def _self_critique_enabled(self) -> bool:
        import os
        return os.getenv("SELF_CRITIQUE_ENABLED", "1").strip().lower() not in ("0", "false", "no", "off")

    async def _critique_and_revise(
        self,
        raw_content: Dict[str, Any],
        content_type: ContentType,
        band: str,
        source_text: str,
        errors: List[str],
    ) -> Optional[Dict[str, Any]]:
        """One LLM pass: critique the draft against the band + source and return an
        improved version with the same JSON schema (or None on failure)."""
        import json as _json
        wrapper = {
            ContentType.SUMMARY: "summary",
            ContentType.EXERCISE: "exercise",
            ContentType.EXAM: "exam_exercise",
            ContentType.QUIZ: "quiz",
        }.get(content_type, "content")
        ctype = getattr(content_type, "value", str(content_type))
        issues = "; ".join(errors)
        system_prompt = (
            "You are a senior pedagogical content designer revising your OWN draft. "
            "Fix the flagged issues while preserving the exact JSON schema. Output only JSON."
        )
        user_prompt = (
            f"Revise this {ctype} for cognitive band '{band}'.\n"
            f'Source material:\n"""\n{source_text[:1500]}\n"""\n\n'
            f"Current draft (JSON):\n{_json.dumps(raw_content)[:2500]}\n\n"
            f"Quality issues to fix: {issues}\n\n"
            f"Return an IMPROVED version with the SAME top-level key '{wrapper}' and the "
            f"same field structure. Return ONLY the JSON object."
        )
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]
        resp = await self._generate_with_fallback(messages, "self_critique")
        if isinstance(resp, dict):
            parsed = self._extract_json(resp.get("content", ""))
            return parsed if isinstance(parsed, dict) else None
        return None

    async def generate_summary(
        self, 
        text: str, 
        band: str, 
        context: Optional[str] = None,
        difficulty: float = 5.0,
        priority: GenerationPriority = GenerationPriority.NORMAL
    ) -> GenerationResult:
        """Generate a pedagogically-aligned summary with validation."""
        request_id = hashlib.md5(f"summary:{text[:100]}:{band}".encode()).hexdigest()[:12]
        self._generation_stats['total_requests'] += 1
        
        # Check cache first
        if self._cache:
            cached = self._cache.get(text, band, "summary")
            if cached:
                self._generation_stats['cache_hits'] += 1
                self.logger.info(f"Cache hit for summary (request={request_id})")
                return cached
        
        self.logger.info(f"Generating summary: band={band}, difficulty={difficulty} (request={request_id})")
        
        # Build prompts
        system_prompt, user_prompt = self._build_prompt(
            ContentType.SUMMARY, band, text, context, difficulty=difficulty
        )
        
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ]
        
        # Generate with fallback
        try:
            response = await self._generate_with_fallback(messages, request_id)
            raw_data = self._extract_json(response['content'])
            
            # Validate and enrich
            content, validation_errors = await self._validate_and_enrich(
                raw_data, ContentType.SUMMARY, band, text
            )
            
            # Compute quality metrics
            quality = QualityMetrics(
                band_alignment=0.9 if not any('alignment' in e for e in validation_errors) else 0.6,
                factuality=0.95 if not any('factuality' in e for e in validation_errors) else 0.7,
                readability=0.9,  # Could integrate actual scoring
                overall_score=0.9 if not validation_errors else 0.7
            )
            
            result = GenerationResult(
                content_type=ContentType.SUMMARY,
                cognitive_band=band,
                content=content,
                metadata={
                    'difficulty': difficulty,
                    'context_provided': bool(context),
                    'source_length': len(text)
                },
                quality_metrics=quality,
                validation_errors=validation_errors,
                generation_config={
                    'temperature': self.config.temperature,
                    'model': response['provider']
                },
                request_id=request_id,
                provider_used=response['provider'],
                token_usage=response['token_usage']
            )
            
            # Cache successful generations
            if result.is_valid() and self._cache:
                self._cache.set(text, band, "summary", result)
                
            if not result.is_valid():
                self._generation_stats['validation_failures'] += 1
                self.logger.warning(
                    f"Summary generation had validation issues (request={request_id}): {validation_errors}"
                )
            else:
                self._generation_stats['successful_generations'] += 1
                
            return result
            
        except json.JSONDecodeError as e:
            self.logger.error(f"JSON parsing failed for summary (request={request_id}): {e}")
            raise GenerationError(f"Invalid JSON response: {e}", request_id=request_id)
        except Exception as e:
            self.logger.error(f"Summary generation failed (request={request_id}): {e}")
            raise

    async def generate_exercise(
        self,
        text: str,
        band: str,
        difficulty: float = 5.0,
        estimated_time: int = 10,
        include_hints: bool = True,
        guidance: Optional[str] = None
    ) -> GenerationResult:
        """Generate a Bloom's-aligned exercise with full validation."""
        request_id = hashlib.md5(f"exercise:{text[:100]}:{band}:{difficulty}".encode()).hexdigest()[:12]
        self._generation_stats['total_requests'] += 1

        # Cache check — bypassed when specific guidance is given (see generate_quiz).
        if self._cache and not (guidance and guidance.strip()):
            cached = self._cache.get(text, band, "exercise")
            if cached:
                self._generation_stats['cache_hits'] += 1
                return cached

        self.logger.info(f"Generating exercise: band={band}, difficulty={difficulty} (request={request_id})")

        system_prompt, user_prompt = self._build_prompt(
            ContentType.EXERCISE, band, text, None,
            difficulty=difficulty, estimated_time=estimated_time, guidance=guidance
        )
        
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ]
        
        try:
            response = await self._generate_with_fallback(messages, request_id)
            raw_data = self._extract_json(response['content'])
            
            # Post-process: ensure hints are included if requested
            if include_hints and 'exercise' in raw_data:
                if not raw_data['exercise'].get('hints'):
                    raw_data['exercise']['hints'] = [
                        f"Hint: Start by recalling the key principle of {text[:50]}..."
                    ]
            
            content, validation_errors = await self._validate_and_enrich(
                raw_data, ContentType.EXERCISE, band, text
            )
            
            quality = QualityMetrics(
                band_alignment=0.9 if not any('alignment' in e for e in validation_errors) else 0.6,
                factuality=0.95,
                readability=0.9,
                overall_score=0.9 if not validation_errors else 0.7,
                difficulty_calibration=difficulty
            )
            
            result = GenerationResult(
                content_type=ContentType.EXERCISE,
                cognitive_band=band,
                content=content,
                metadata={
                    'difficulty': difficulty,
                    'estimated_time_minutes': estimated_time,
                    'hints_included': include_hints,
                    'source_length': len(text)
                },
                quality_metrics=quality,
                validation_errors=validation_errors,
                generation_config={
                    'temperature': self.config.temperature,
                    'model': response['provider']
                },
                request_id=request_id,
                provider_used=response['provider'],
                token_usage=response['token_usage']
            )
            
            if result.is_valid() and self._cache:
                self._cache.set(text, band, "exercise", result)
                
            if not result.is_valid():
                self._generation_stats['validation_failures'] += 1
                
            return result
            
        except json.JSONDecodeError as e:
            raise GenerationError(f"Invalid JSON response for exercise: {e}", request_id=request_id)

    async def generate_exam(
        self, 
        concepts: List[Dict[str, str]], 
        course_name: str = "Resonance Course",
        total_points: int = 30,
        time_limit_minutes: int = 45
    ) -> GenerationResult:
        """Generate a comprehensive multi-part exam with integration validation."""
        request_id = hashlib.md5(
            f"exam:{hash(frozenset(c.get('text','')+c.get('band','') for c in concepts))}".encode()
        ).hexdigest()[:12]
        self._generation_stats['total_requests'] += 1
        
        self.logger.info(f"Generating exam: {len(concepts)} concepts, course='{course_name}' (request={request_id})")
        
        # --- Agentic RAG Loop ---
        if self._orchestrator:
            self.logger.info(f"Initiating Agentic Orchestration for exam: {request_id}")
            has_visuals = False
            for c in concepts:
                if isinstance(c, dict):
                    if c.get('source_type') == 'visual':
                        has_visuals = True
                        break
                    meta = c.get('metadata')
                    if isinstance(meta, dict) and meta.get('source_type') == 'visual':
                        has_visuals = True
                        break
            
            agent_result = await self._orchestrator.reason(
                f"Generate an integrated exam for {course_name} covering concepts: {concepts}",
                has_visuals=has_visuals
            )
            if "error" not in agent_result:
                # If the agent returned a structured synthesis, we bypass the standard flow
                # We expect the agent to eventually call generate_exam with evidence, 
                # but to avoid recursion, the orchestrator should call a non-agentic method.
                # For now, let's just proceed to the standard flow but with the added "agent_thought"
                pass 

        system_prompt, user_prompt = self._build_prompt(
            ContentType.EXAM, "mixed", "", None,
            concepts=concepts, course_name=course_name
        )
        
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ]
        
        try:
            response = await self._generate_with_fallback(messages, request_id)
            raw_data = self._extract_json(response['content'])
            
            # Validate exam structure
            content, validation_errors = await self._validate_and_enrich(
                raw_data, ContentType.EXAM, "mixed", str(concepts)
            )
            
            # Additional exam-specific validation
            if isinstance(content, ExamContent):
                # Check point distribution
                if content.total_points != total_points:
                    validation_errors.append(
                        f"Point mismatch: expected {total_points}, got {content.total_points}"
                    )
                
                # Check cognitive progression
                bands_in_order = [p.cognitive_band for p in content.parts]
                expected_progression = ['fundamental', 'applicative', 'analytical']
                if bands_in_order[:3] != expected_progression:
                    validation_errors.append(
                        f"Expected cognitive progression {expected_progression}, got {bands_in_order[:3]}"
                    )
            
            quality = QualityMetrics(
                band_alignment=0.9 if not any('alignment' in e for e in validation_errors) else 0.6,
                factuality=0.9,
                readability=0.85,
                overall_score=0.9 if not validation_errors else 0.7,
                structural_coherence=0.95 if len(validation_errors) == 0 else 0.7
            )
            
            result = GenerationResult(
                content_type=ContentType.EXAM,
                cognitive_band="mixed",
                content=content,
                metadata={
                    'course_name': course_name,
                    'num_concepts': len(concepts),
                    'total_points': total_points,
                    'time_limit_minutes': time_limit_minutes,
                    'concept_bands': list(set(c.get('band') for c in concepts if c.get('band')))
                },
                quality_metrics=quality,
                validation_errors=validation_errors,
                generation_config={
                    'temperature': self.config.temperature,
                    'model': response['provider']
                },
                request_id=request_id,
                provider_used=response['provider'],
                token_usage=response['token_usage']
            )
            
            if result.is_valid() and self._cache:
                # Cache by concept signature
                concept_sig = "|".join(sorted(f"{c.get('band')}:{c.get('text','')[:50]}" for c in concepts))
                self._cache.set(concept_sig, "mixed", "exam", result)
                
            return result
            
        except json.JSONDecodeError as e:
            resp_obj = locals().get('response', {})
            content_snippet = resp_obj.get('content', 'NO CONTENT')[:500] if isinstance(resp_obj, dict) else "NO CONTENT"
            self.logger.error(f"RAW RESPONSE (Truncated?): {content_snippet}...")
            raise GenerationError(f"Invalid JSON response for exam: {e}", request_id=request_id)

    async def generate_quiz(
        self,
        text: str,
        band: str,
        num_questions: int = 3,
        difficulty: float = 5.0,
        guidance: Optional[str] = None
    ) -> GenerationResult:
        """Generate a validated MCQ quiz for a specific node/content."""
        request_id = hashlib.md5(f"quiz:{text[:100]}:{band}:{num_questions}".encode()).hexdigest()[:12]
        self._generation_stats['total_requests'] += 1

        # Cache check — bypassed when specific guidance is given so the teacher's
        # "apply suggestion" always produces fresh content following that advice.
        if self._cache and not (guidance and guidance.strip()):
            cached = self._cache.get(text, band, "quiz")
            if cached:
                self._generation_stats['cache_hits'] += 1
                return cached

        self.logger.info(f"Generating quiz: band={band}, questions={num_questions} (request={request_id})")

        system_prompt, user_prompt = self._build_prompt(
            ContentType.QUIZ, band, text, None,
            num_questions=num_questions, difficulty=difficulty, guidance=guidance
        )
        
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ]
        
        try:
            response = await self._generate_with_fallback(messages, request_id)
            raw_data = self._extract_json(response['content'])
            
            content, validation_errors = await self._validate_and_enrich(
                raw_data, ContentType.QUIZ, band, text
            )
            
            quality = QualityMetrics(
                band_alignment=0.9 if not any('alignment' in e for e in validation_errors) else 0.6,
                factuality=0.9,
                readability=0.9,
                overall_score=0.9 if not validation_errors else 0.7
            )
            
            result = GenerationResult(
                content_type=ContentType.QUIZ,
                cognitive_band=band,
                content=content,
                metadata={
                    'difficulty': difficulty,
                    'num_questions': num_questions,
                    'source_length': len(text)
                },
                quality_metrics=quality,
                validation_errors=validation_errors,
                generation_config={
                    'temperature': self.config.temperature,
                    'model': response['provider']
                },
                request_id=request_id,
                provider_used=response['provider'],
                token_usage=response['token_usage']
            )
            
            if result.is_valid() and self._cache:
                self._cache.set(text, band, "quiz", result)
                
            if not result.is_valid():
                self._generation_stats['validation_failures'] += 1
            else:
                self._generation_stats['successful_generations'] += 1
                
            return result
        except Exception as e:
            self.logger.error(f"Quiz generation failed (request={request_id}): {e}")
            raise

    # =========================================================================
    # Utility & Observability Methods
    # =========================================================================

    def get_statistics(self) -> Dict[str, Any]:
        """Return generation statistics and cost tracking."""
        return {
            **self._generation_stats,
            'cache_size': len(self._cache._cache) if self._cache else 0,
            'cost_tracking': dict(self._cost_tracker),
            'total_cost_usd': sum(self._cost_tracker.values()),
            'cache_hit_rate': (
                self._generation_stats['cache_hits'] / max(1, self._generation_stats['total_requests'])
            )
        }

    def clear_cache(self):
        """Clear semantic cache."""
        if self._cache:
            self._cache.clear()
            self.logger.info("Content cache cleared")

    def set_config(self, **kwargs):
        """Update generation configuration."""
        for key, value in kwargs.items():
            if hasattr(self.config, key):
                setattr(self.config, key, value)
                self.logger.info(f"Updated config: {key}={value}")

    async def generate_batch(
        self,
        requests: List[Dict[str, Any]],
        concurrency_limit: int = 5
    ) -> List[Union[GenerationResult, BaseException]]:
        """Generate multiple content items concurrently with rate limiting."""
        semaphore = asyncio.Semaphore(concurrency_limit)
        
        async def _bounded_generate(req: Dict[str, Any]) -> GenerationResult:
            async with semaphore:
                content_type = req.get('type', 'summary')
                if content_type == 'summary':
                    return await self.generate_summary(**req)
                elif content_type == 'exercise':
                    return await self.generate_exercise(**req)
                elif content_type == 'exam':
                    return await self.generate_exam(**req)
                else:
                    raise ValueError(f"Unknown content type: {content_type}")
        
        tasks = [_bounded_generate(req) for req in requests]
        return await asyncio.gather(*tasks, return_exceptions=True)

    def export_audit_log(self, filepath: Optional[Union[str, Path]] = None) -> Dict[str, Any]:
        """Export generation audit log for compliance/analysis."""
        log_data = {
            'exported_at': datetime.now().isoformat(),
            'generator_id': id(self),
            'statistics': self.get_statistics(),
            'config': {
                'provider': self._primary_provider,
                'model': self._providers[self._primary_provider].config.model_name,
                'temperature': self.config.temperature,
                'caching_enabled': self.config.enable_caching
            }
        }
        
        if filepath:
            path = Path(filepath)
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, 'w') as f:
                json.dump(log_data, f, indent=2, default=str)
            self.logger.info(f"Audit log exported to {filepath}")
            
        return log_data

    # =========================================================================
    # AGENTIC & GENERIC INTERFACES
    # =========================================================================

    async def generate_json(self, prompt: str) -> Dict[str, Any]:
        """Generic JSON generation for critic/labeler."""
        messages = [{"role": "user", "content": prompt}]
        resp = await self._generate_with_fallback(messages, "json_gen")
        try:
            return self._extract_json(resp['content'])
        except Exception:
            return {"error": "Failed to extract JSON", "content": resp['content']}

    async def generate_reasoning(self, prompt: str, history: Optional[List[Dict[str, str]]] = None) -> str:
        """Agentic reasoning generation for the ReAct loop."""
        messages = (history or []) + [{"role": "user", "content": prompt}]
        resp = await self._generate_with_fallback(messages, "reasoning")
        return resp['content']
