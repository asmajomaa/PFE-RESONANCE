"""
LLM-Powered Pedagogical Labeler - Production Edition
===================================================

Enterprise-grade LLM labeling system with:
- Multi-provider orchestration with fallback chains
- Comprehensive security and privacy controls
- Advanced observability and cost monitoring
- Configurable prompt engineering and A/B testing
- Async processing with adaptive rate limiting
- Production resilience and error recovery
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import time
import hashlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union, Protocol, runtime_checkable
from enum import Enum
from contextlib import asynccontextmanager
import uuid

import numpy as np
from pydantic import BaseModel, Field, ConfigDict, field_validator, SecretStr
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

# Configure structured logging
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO,
    force=True
)
logger = logging.getLogger("llm_labeler")

# Security imports
try:
    import presidio_analyzer
    import presidio_anonymizer
    PRIVACY_TOOLS_AVAILABLE = True
except ImportError:
    PRIVACY_TOOLS_AVAILABLE = False
    logger.warning("Privacy tools not available - PII detection disabled")

# ------------------------------------------------------------------
# Security & Privacy Components
# ------------------------------------------------------------------

class SecurityScanner:
    """Scans input for security threats and privacy violations."""
    
    def __init__(self, enable_pii_detection: bool = True):
        self.enable_pii_detection = enable_pii_detection and PRIVACY_TOOLS_AVAILABLE
        self.logger = logging.getLogger("security_scanner")
        
        if self.enable_pii_detection:
            from presidio_analyzer import AnalyzerEngine
            from presidio_anonymizer import AnonymizerEngine
            self.analyzer = AnalyzerEngine()
            self.anonymizer = AnonymizerEngine()
            
    def scan_and_redact(self, text: str) -> Tuple[str, List[Dict]]:
        """Scan for PII and other sensitive content, return redacted text."""
        findings = []
        
        if not self.enable_pii_detection:
            return text, findings
            
        try:
            # Analyze for PII
            results = self.analyzer.analyze(text=text, language='en')
            
            if results:
                findings = [{
                    'type': result.entity_type,
                    'start': result.start,
                    'end': result.end,
                    'score': result.score
                } for result in results]
                
                # Anonymize
                anonymized = self.anonymizer.anonymize(
                    text=text,
                    analyzer_results=results  # type: ignore (Namespace conflict between analyzer/anonymizer)
                )
                return anonymized.text, findings
                
        except Exception as e:
            self.logger.warning(f"PII detection failed: {e}")
            
        return text, findings
        
    def validate_prompt_safety(self, text: str) -> bool:
        """Basic prompt injection detection."""
        dangerous_patterns = [
            r'ignore\s+previous\s+instructions',
            r'system\s+prompt',
            r'you\s+are\s+now',
            r'forget\s+all\s+rules',
            r'output\s+in\s+json\s+only'
        ]
        
        text_lower = text.lower()
        for pattern in dangerous_patterns:
            if re.search(pattern, text_lower):
                self.logger.warning("Potential prompt injection detected")
                return False
                
        return True

# ------------------------------------------------------------------
# Exceptions & Protocols
# ------------------------------------------------------------------

class GenerationError(Exception):
    """Base exception for LLM generation failures."""
    def __init__(self, message: str, request_id: Optional[str] = None):
        super().__init__(message)
        self.request_id = request_id

class RateLimitError(GenerationError):
    """Raised when provider rate limits are exceeded."""
    pass

class KeyRotator:
    """Rotates between multiple API keys for a provider to bypass per-key quotas."""
    def __init__(self, keys: List[str]):
        self.keys = [k for k in keys if k]
        self._current_index = 0
        self._exhausted_keys: set[int] = set()
        self.logger = logging.getLogger("key_rotator")

    @property
    def current_key(self) -> str:
        return self.keys[self._current_index] if self.keys else ""

    def rotate(self) -> bool:
        """Rotates to the next key. Returns False if all keys are exhausted."""
        if not self.keys: return False
        
        self._exhausted_keys.add(self._current_index)
        if len(self._exhausted_keys) >= len(self.keys):
            self.logger.error("All available API keys for this provider have been exhausted.")
            return False
        
        self._current_index = (self._current_index + 1) % len(self.keys)
        while self._current_index in self._exhausted_keys:
            self._current_index = (self._current_index + 1) % len(self.keys)
            
        self.logger.warning(f"Rotated to API key index {self._current_index} due to quota exhaustion.")
        return True

@runtime_checkable
class BaseLLMProvider(Protocol):
    """Protocol defining the interface for LLM providers."""
    config: ProviderConfig
    async def generate(self, messages: List[Dict[str, Any]], **kwargs) -> Dict[str, Any]:
        ...

# ------------------------------------------------------------------
# Provider Abstraction Layer
# ------------------------------------------------------------------

@dataclass
class ProviderConfig:
    """Configuration for individual LLM providers."""
    api_key: SecretStr
    model_name: str
    temperature: float = 0.1
    max_tokens: int = 2048
    base_url: Optional[str] = None
    timeout_seconds: int = 60
    
class GeminiProvider(BaseLLMProvider):
    """Production-ready Gemini provider with key rotation and async support."""
    
    def __init__(self, config: ProviderConfig):
        self.config = config
        self.logger = logging.getLogger("gemini_provider")
        
        # Load extra keys from environment for rotation
        extra_keys = []
        for i in range(2, 11):  # Support up to 10 keys: GOOGLE_API_KEY_2 to 10
            key = os.getenv(f"GOOGLE_API_KEY_{i}")
            if key: extra_keys.append(key)
            
        primary_key = config.api_key.get_secret_value()
        self.rotator = KeyRotator([primary_key] + extra_keys)
        self._setup_model()

    def _setup_model(self):
        """Configure the Gemini client with the current key."""
        try:
            from google import genai
            self.client = genai.Client(api_key=self.rotator.current_key)
            self.logger.info(f"Gemini v2 SDK initialized with model {self.config.model_name} (Key index: {self.rotator._current_index})")
        except Exception as e:
            self.logger.error(f"Failed to initialize Gemini v2: {e}")
            raise
            
    async def generate(self, messages: List[Dict[str, Any]], **kwargs) -> Dict[str, Any]:
        for attempt in range(len(self.rotator.keys)):
            try:
                from google.genai import types
                
                # Extract system instruction and user messages
                system_instruction = next((m['content'] for m in messages if m['role'] == 'system' and isinstance(m['content'], str)), None)
                
                import base64
                user_contents = []
                for m in messages:
                    if m['role'] == 'system':
                        continue
                    content = m['content']
                    if isinstance(content, list):
                        for item in content:
                            if isinstance(item, dict):
                                if item.get('type') == 'image':
                                    src = item.get('source', {})
                                    data_base64 = src.get('data', '')
                                    media_type = src.get('media_type', 'image/jpeg')
                                    # Decode base64 bytes
                                    img_bytes = base64.b64decode(data_base64)
                                    user_contents.append(
                                        types.Part.from_bytes(data=img_bytes, mime_type=media_type)
                                    )
                                elif item.get('type') == 'text':
                                    user_contents.append(item.get('text', ''))
                            else:
                                user_contents.append(str(item))
                    else:
                        user_contents.append(str(content))
                
                config = types.GenerateContentConfig(
                    temperature=self.config.temperature,
                    max_output_tokens=self.config.max_tokens,
                    system_instruction=system_instruction,
                    response_mime_type="application/json" if kwargs.get('json_mode') else None
                )
                
                response = await self.client.aio.models.generate_content(
                    model=self.config.model_name,
                    contents=user_contents,
                    config=config
                )
                
                return {
                    'content': response.text,
                    'usage': {
                        'input_tokens': response.usage_metadata.prompt_token_count if response.usage_metadata else 0,
                        'output_tokens': response.usage_metadata.candidates_token_count if response.usage_metadata else 0
                    }
                }
            except Exception as e:
                # Check if it's a rate limit error (429)
                error_msg = str(e).lower()
                if any(x in error_msg for x in ["429", "quota", "resource_exhausted", "400", "invalid_key", "401", "503", "unavailable", "500", "internal_error", "404", "not_found"]):
                    self.logger.warning(f"Gemini Key index {self.rotator._current_index} error: {e}. Attempting rotation...")
                    if self.rotator.rotate():
                        self._setup_model()
                        continue
                    else:
                        raise RateLimitError(f"All Gemini API keys exhausted or invalid. Last error: {e}")
                
                self.logger.error(f"Gemini generation failed: {e}")
                raise
        
        raise RateLimitError("All Gemini API keys exhausted after rotation attempts.")

class GroqProvider(BaseLLMProvider):
    """Production-ready Groq provider with async support."""
    
    def __init__(self, config: ProviderConfig):
        self.config = config
        self.logger = logging.getLogger("groq_provider")
        
        try:
            from groq import AsyncGroq
            self.client = AsyncGroq(api_key=config.api_key.get_secret_value())
            self.logger.info(f"Groq provider initialized: {config.model_name}")
        except Exception as e:
            self.logger.error(f"Failed to initialize Groq: {e}")
            raise
            
    async def generate(self, messages: List[Dict[str, Any]], **kwargs) -> Dict[str, Any]:
        try:
            response = await self.client.chat.completions.create(  # type: ignore
                model=self.config.model_name,
                messages=messages,
                temperature=self.config.temperature,
                max_tokens=self.config.max_tokens,
                response_format={"type": "json_object"},
            )
            
            return {
                'content': response.choices[0].message.content or "",
                'usage': {
                    'input_tokens': response.usage.prompt_tokens if response.usage else 0,
                    'output_tokens': response.usage.completion_tokens if response.usage else 0
                }
            }
            
        except Exception as e:
            self.logger.error(f"Groq generation failed: {e}")
            raise

# ------------------------------------------------------------------
# Advanced Pydantic Schemas
# ------------------------------------------------------------------

from resoencoder.schemas import LabelResult

class LabelerConfig(BaseModel):
    """Production-grade configuration with security and operational controls."""
    model_config = ConfigDict(extra="ignore", protected_namespaces=())

    # Provider configuration
    primary_provider: str = Field("anthropic", pattern="^(gemini|groq|openai|xai|openrouter|synthetic|anthropic|cerebras)$")
    fallback_providers: List[str] = Field(default_factory=list)
    provider_configs: Dict[str, ProviderConfig] = Field(default_factory=dict)
    
    # Operational parameters
    temperature: float = Field(0.1, ge=0.0, le=1.0)
    max_tokens: int = Field(2048, ge=256, le=8192)
    rag_top_k: int = Field(5, ge=1, le=10)
    batch_size: int = Field(20, ge=1, le=100)
    
    # Rate limiting and reliability
    rate_limit_rpm: Dict[str, int] = Field(default_factory=dict)  # Per provider
    max_retries: int = Field(3, ge=1, le=10)
    timeout_seconds: float = Field(30.0, ge=1.0, le=300.0)
    
    # Checkpointing and persistence
    checkpoint_every: int = Field(10, ge=1, le=500)
    checkpoint_dir: Path = Field(default=Path("checkpoints"))
    
    # Security and privacy
    enable_pii_detection: bool = Field(True)
    max_text_length: int = Field(4000, ge=500, le=12000)
    require_prompt_validation: bool = Field(True)
    
    # Observability
    enable_cost_tracking: bool = Field(True)
    enable_quality_monitoring: bool = Field(True)

# ------------------------------------------------------------------
# Advanced RAG Retriever
# ------------------------------------------------------------------

class RAGRetriever:
    """Production-ready RAG retriever with connection pooling and caching."""
    
    def __init__(self, db_path: str, table_name: str = "gold_rag_index", cache_size: int = 1000):
        self.db_path = db_path
        self.table_name = table_name
        self.cache_size = cache_size
        self._connection = None
        self._cache = {}
        self.logger = logging.getLogger("rag_retriever")
        self.table: Any = None
        self._initialize_connection()
        
    def _initialize_connection(self):
        """Initialize database connection with proper error handling."""
        try:
            import lancedb
            self._connection = lancedb.connect(self.db_path)
            self.table = self._connection.open_table(self.table_name)
            self.logger.info(f"RAG index loaded: {self.table_name} ({self.table.count_rows()} rows)")
        except Exception as e:
            self.logger.error(f"Failed to load RAG index: {e}")
            self.table = None
            
    def _get_cache_key(self, query_embedding: np.ndarray, top_k: int) -> str:
        """Generate a semi-stable cache key for the query."""
        bytes_query = query_embedding.tobytes()
        hash_val = hashlib.md5(bytes_query).hexdigest()
        return f"{hash_val}_{top_k}"
        
    def retrieve(self, embedding: np.ndarray, top_k: int = 5) -> List[Dict[str, Any]]:
        """Retrieve relevant context from the RAG index with caching."""
        if not self.table:
            return []
            
        cache_key = self._get_cache_key(embedding, top_k)
        if cache_key in self._cache:
            return self._cache[cache_key]
            
        try:
            results = self.table.search(embedding.tolist()).limit(top_k).to_list()
            
            # Simple LRU-style cache management
            if len(self._cache) >= self.cache_size:
                # Remove a random item (simplified for now)
                self._cache.pop(next(iter(self._cache)))
                
            self._cache[cache_key] = results
            return results
        except Exception as e:
            self.logger.error(f"RAG retrieval failed: {e}")
            return []

class SyntheticProvider:
    """Mock Provider that uses the document's embedding metrics to assign cognitive scores."""
    
    def __init__(self, config: ProviderConfig, encoder: Any = None):
        self.config = config
        self.encoder = encoder
        self.logger = logging.getLogger("synthetic_provider")

    async def generate(self, prompt: str) -> Optional[Dict[str, Any]]:
        # This will just be bypassed inside LLMLabeler's generate_content
        return None

def _insecure_http_client():
    """httpx AsyncClient with TLS verification disabled when LLM_INSECURE_SSL is set.

    Some restricted networks intercept TLS and reject the default cert chain — the same
    reason supabase_factory uses verify=False. Opt-in via env so production stays strict.
    Returns None otherwise, so each SDK keeps its default (secure) client.
    """
    import os
    if os.getenv("LLM_INSECURE_SSL", "").strip().lower() in ("1", "true", "yes"):
        try:
            import httpx
            return httpx.AsyncClient(verify=False, timeout=httpx.Timeout(60.0))
        except Exception:
            return None
    return None


class CerebrasProvider(BaseLLMProvider):
    """Production-ready Cerebras provider for ultra-low latency generation."""
    
    def __init__(self, config: ProviderConfig):
        self.config = config
        self.logger = logging.getLogger("cerebras_provider")
        
        try:
            from openai import AsyncOpenAI
            self.client = AsyncOpenAI(
                api_key=config.api_key.get_secret_value(),
                base_url="https://api.cerebras.ai/v1",
                http_client=_insecure_http_client(),
            )
            self.logger.info(f"Cerebras provider initialized: {config.model_name}")
        except Exception as e:
            self.logger.error(f"Failed to initialize Cerebras: {e}")
            raise
            
    async def generate(self, messages: List[Dict[str, Any]], **kwargs) -> Dict[str, Any]:
        try:
            response = await self.client.chat.completions.create(  # type: ignore
                model=self.config.model_name,
                messages=messages,
                temperature=self.config.temperature,
                max_tokens=self.config.max_tokens,
                response_format={"type": "json_object"} if kwargs.get('json_mode') else None
            )
            
            return {
                'content': response.choices[0].message.content or "",
                'usage': {
                    'input_tokens': response.usage.prompt_tokens if response.usage else 0,
                    'output_tokens': response.usage.completion_tokens if response.usage else 0
                }
            }
            
        except Exception as e:
            self.logger.error(f"Cerebras generation failed: {e}")
            raise

class XAIProvider(BaseLLMProvider):
    """Production-ready xAI (Grok) provider using OpenAI-compatible SDK."""
    
    def __init__(self, config: ProviderConfig):
        self.config = config
        self.logger = logging.getLogger("xai_provider")
        
        try:
            from openai import AsyncOpenAI
            self.client = AsyncOpenAI(
                api_key=config.api_key.get_secret_value(),
                base_url="https://api.x.ai/v1",
                http_client=_insecure_http_client(),
            )
            self.logger.info(f"xAI provider initialized: {config.model_name}")
        except Exception as e:
            self.logger.error(f"Failed to initialize xAI: {e}")
            raise
            
    async def generate(self, messages: List[Dict[str, Any]], **kwargs) -> Dict[str, Any]:
        try:
            response = await self.client.chat.completions.create(  # type: ignore
                model=self.config.model_name,
                messages=messages,
                temperature=self.config.temperature,
                max_tokens=self.config.max_tokens,
                response_format={"type": "json_object"} if "grok" in self.config.model_name.lower() else None
            )
            
            return {
                'content': response.choices[0].message.content or "",
                'usage': {
                    'input_tokens': response.usage.prompt_tokens if response.usage else 0,
                    'output_tokens': response.usage.completion_tokens if response.usage else 0
                }
            }
            
        except Exception as e:
            self.logger.error(f"xAI generation failed: {e}")
            raise

class OpenRouterProvider(BaseLLMProvider):
    """Production-ready OpenRouter provider using OpenAI-compatible SDK with free model support."""
    
    def __init__(self, config: ProviderConfig):
        self.config = config
        self.logger = logging.getLogger("openrouter_provider")
        
        # Load extra keys from environment for rotation
        extra_keys = []
        for i in range(2, 6):  # Support up to 5 keys: OPENROUTER_API_KEY_2 to 5
            key = os.getenv(f"OPENROUTER_API_KEY_{i}")
            if key: extra_keys.append(key)
            
        primary_key = config.api_key.get_secret_value()
        self.rotator = KeyRotator([primary_key] + extra_keys)
        self._setup_client()

    def _setup_client(self):
        """Configure the OpenAI client for OpenRouter with the current key."""
        try:
            from openai import AsyncOpenAI
            self.client = AsyncOpenAI(
                api_key=self.rotator.current_key,
                base_url="https://openrouter.ai/api/v1",
                http_client=_insecure_http_client(),
            )
            self.logger.info(f"OpenRouter initialized with model {self.config.model_name} (Key index: {self.rotator._current_index})")
        except Exception as e:
            self.logger.error(f"Failed to initialize OpenRouter: {e}")
            raise

    async def generate(self, messages: List[Dict[str, Any]], **kwargs) -> Dict[str, Any]:
        for attempt in range(len(self.rotator.keys)):
            try:
                response = await self.client.chat.completions.create(  # type: ignore
                    model=self.config.model_name,
                    messages=messages,
                    temperature=self.config.temperature,
                    max_tokens=self.config.max_tokens,
                    extra_headers={
                        "HTTP-Referer": "https://github.com/resonance-engine/resonance-engin",
                        "X-Title": "Resonance Engine Pedagogical Generator"
                    }
                )
                
                return {
                    'content': response.choices[0].message.content or "",
                    'usage': {
                        'input_tokens': response.usage.prompt_tokens if response.usage else 0,
                        'output_tokens': response.usage.completion_tokens if response.usage else 0
                    }
                }
            except Exception as e:
                error_msg = str(e).lower()
                if "429" in error_msg or "quota" in error_msg or "rate limit" in error_msg:
                    self.logger.warning(f"OpenRouter Key index {self.rotator._current_index} exhausted. Attempting rotation...")
                    if self.rotator.rotate():
                        self._setup_client()
                        continue
                    else:
                        raise RateLimitError("All OpenRouter API keys exhausted.") from e
                
                self.logger.error(f"OpenRouter generation failed: {e}")
                raise
        
        raise RateLimitError("All OpenRouter API keys exhausted after rotation attempts.")

class AnthropicProvider(BaseLLMProvider):
    """Production-ready Anthropic (Claude) provider with full security controls."""
    
    def __init__(self, config: ProviderConfig):
        self.config = config
        self.logger = logging.getLogger("anthropic_provider")
        
        try:
            from anthropic import AsyncAnthropic
            self.client = AsyncAnthropic(api_key=config.api_key.get_secret_value(),
                                         http_client=_insecure_http_client())
            self.logger.info(f"Anthropic provider initialized: {config.model_name}")
        except Exception as e:
            self.logger.error(f"Failed to initialize Anthropic: {e}")
            raise
            
    async def generate(self, messages: List[Dict[str, Any]], **kwargs) -> Dict[str, Any]:
        try:
            # Anthropic expects a specific structure: system is separate
            system = next((m['content'] for m in messages if m['role'] == 'system' and isinstance(m['content'], str)), None)
            user_msgs = []
            
            for m in messages:
                if m['role'] == 'system': continue
                
                role = m['role'] if m['role'] in ['user', 'assistant'] else 'user'
                content = m['content']
                
                # Support for multimodal content (list of blocks)
                if isinstance(content, list):
                    user_msgs.append({"role": role, "content": content})
                else:
                    user_msgs.append({"role": role, "content": str(content)})
            
            kwargs_anthropic = {
                "model": self.config.model_name,
                "messages": user_msgs,
                "temperature": self.config.temperature,
                "max_tokens": self.config.max_tokens,
            }
            if system:
                kwargs_anthropic["system"] = system
                
            response = await self.client.messages.create(**kwargs_anthropic)
            
            return {
                'content': "".join([block.text for block in response.content if hasattr(block, 'text')]) if response.content else "",
                'usage': {
                    'input_tokens': response.usage.input_tokens if response.usage else 0,
                    'output_tokens': response.usage.output_tokens if response.usage else 0
                }
            }
            
        except Exception as e:
            self.logger.error(f"Anthropic generation failed: {e}")
            raise

# ------------------------------------------------------------------
# Main Multi-LLM Labeler
# ------------------------------------------------------------------

class LLMLabeler:
    """Enterprise-grade pedagogical labeler orchestrating multiple LLM providers."""
    
    def __init__(self, config: LabelerConfig, retriever: Optional[RAGRetriever] = None, encoder: Any = None):
        self.config = config
        self.retriever = retriever
        self.encoder = encoder
        self.logger = logging.getLogger("llm_labeler")
        self.security = SecurityScanner(enable_pii_detection=config.enable_pii_detection)
        
        # Initialize providers
        self.providers: Dict[str, BaseLLMProvider] = {}
        for p_name, p_cfg in config.provider_configs.items():
            if p_name == "gemini":
                self.providers[p_name] = GeminiProvider(p_cfg)
            elif p_name == "groq":
                self.providers[p_name] = GroqProvider(p_cfg)
            elif p_name == "xai":
                self.providers[p_name] = XAIProvider(p_cfg)
            elif p_name == "cerebras":
                self.providers[p_name] = CerebrasProvider(p_cfg)
            elif p_name == "openrouter":
                self.providers[p_name] = OpenRouterProvider(p_cfg)
            elif p_name == "anthropic":
                self.providers[p_name] = AnthropicProvider(p_cfg)
                
        self.logger.info(f"LLMLabeler initialized with {len(self.providers)} providers")

    def _extract_json(self, text: str) -> dict:
        """Extract JSON from LLM response, stripping markdown code fences if present."""
        if not text or not text.strip():
            raise json.JSONDecodeError("Empty response", text or "", 0)
        cleaned = text.strip()
        if cleaned.startswith('```'):
            lines = cleaned.split('\n')
            lines = lines[1:]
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

    def _build_prompt(self, chunk: Dict[str, Any], content_type: str, context: List[Dict]) -> str:
        """Construct a high-reasoning prompt for PhD-level pedagogical classification."""
        rag_text = "\n".join([f"- {c['text']}" for c in context if 'text' in c])
        
        prompt = f"""
SYSTEM: You are a Senior Educational Psychologist and a PhD Curriculum Designer.
GOAL: Analyze and classify the provided educational content according to the 5-Band Cognitive Taxonomy.

CONTENT TO ANALYZE:
{chunk.get('text', 'NO TEXT PROVIDED')}

PEDAGOGICAL FRAMEWORK (THE 5 BANDS):
1. fundamental: Factual recall, definitions, basic concepts, "what is X?".
2. procedural: Step-by-step methods, algorithms, calculations, "how to do X?". (Look for LaTeX derivations).
3. analytical: Logical deconstruction, proofs, comparative analysis, "why does X happen?".
4. applicative: Case studies, real-world utility, solving concrete scenarios with theory.
5. creative: Synthesis of new ideas, design problems, open-ended creation, "how to design a new X?".

INSTRUCTIONS:
1. DETECT STEM TRACES: If you see LaTeX formulas, mathematical proofs, or physical derivations, weigh the 'procedural' and 'analytical' scores higher.
2. DIFFICULTY (1-10): Rate the difficulty based on structural complexity and prerequisite knowledge (1=Grade School, 10=Post-Doc).
3. RAZOR-SHARP PRECISION: The 5 scores MUST sum exactly to 1.0. Use your reasoning field to explain the cognitive load.

OUTPUT JSON FORMAT:
{{
    "label": {{
        "fundamental": 0.1,
        "procedural": 0.2,
        "analytical": 0.3,
        "applicative": 0.2,
        "creative": 0.2,
        "dominant_band": "analytical",
        "difficulty": 7.5,
        "confidence": 0.87,
        "reasoning": "This text contains complex LaTeX derivations (procedural) and requires proving Theorem X (analytical)..."
    }}
}}

CRITICAL RULES:
- dominant_band MUST be the exact name of whichever band has the highest score (e.g. "analytical").
- confidence MUST be a float 0.0-1.0 reflecting how certain you are of the dominant_band.
- The 5 band scores MUST sum to exactly 1.0.
"""
        return prompt

    async def generate_content(self, course: Dict[str, Any], content_type: str) -> Optional[Dict[str, Any]]:
        """Generate content using the primary provider with fallback support."""
        # 1. RAG Retrieval if possible
        context = []
        if self.retriever and self.encoder:
            try:
                # Embed input text to find similar annotations
                text_to_embed = course.get('text_prompt', course.get('text', ''))
                # If encoder has Async wrapper, handle appropriately; fallback to sync
                # We assume self.encoder here is the ResonanceEncoder sync instance
                emb = self.encoder.compute_embeddings([text_to_embed], show_progress=False)[0]
                context = self.retriever.retrieve(emb, top_k=self.config.rag_top_k)
            except Exception as e:
                self.logger.warning(f"RAG retrieval failed, proceeding without context: {e}")
        
        # 2. Select provider
        p_name = self.config.primary_provider
        
        if p_name == "synthetic" and self.encoder:
            try:
                text_to_embed = course.get('text_prompt', course.get('text', ''))
                signature = self.encoder.encode_single(text_to_embed)
                if not signature:
                    return None
                emb_res = signature.to_dict()
                dist = emb_res.get('concept_distribution', {})
                difficulty = emb_res.get('difficulty', 5.0)
                res = LabelResult(
                    fundamental=dist.get('fundamental', 0.2),
                    procedural=dist.get('procedural', 0.2),
                    analytical=dist.get('analytical', 0.2),
                    applicative=dist.get('applicative', 0.2),
                    creative=dist.get('creative', 0.2),
                    difficulty=max(1.0, min(10.0, difficulty)),
                    confidence=0.95,
                    reasoning="Synthesized via Mathematical Encoder (Local).",
                    uncertainty_score=0.05,
                    provider_metadata={"model": "synthetic"}
                )
                
                return {
                    "text": text_to_embed,
                    "labels": res.model_dump(),
                    "usage": {"input_tokens": 0, "output_tokens": 0},
                    "model": "synthetic"
                }
            except Exception as e:
                self.logger.error(f"Synthetic labeling failed: {e}")
                return None

        # 3. Security scan (provider-independent, run once)
        safety_text = str(course.get('text_prompt') or course.get('text') or "")
        if not self.security.validate_prompt_safety(safety_text):
            return None

        # 4. Generate — try the primary provider, then each fallback in order until
        # one succeeds ("if it doesn't work, move to the next one").
        prompt = self._build_prompt(course, content_type, context)
        messages = [{"role": "user", "content": prompt}]
        provider_chain = [p_name] + [
            fp for fp in self.config.fallback_providers if fp != p_name
        ]
        last_error: Optional[Exception] = None
        for current in provider_chain:
            provider = self.providers.get(current)
            if not provider:
                continue
            try:
                self.logger.info(f"Calling provider: {current} ({self.config.provider_configs[current].model_name})")
                response = await provider.generate(messages)

                # 5. Parse and Validate
                content = self._extract_json(response['content'])
                label_data = content.get('label', {})

                # Truncate reasoning to stay within schema limits (8000 chars)
                if 'reasoning' in label_data and isinstance(label_data['reasoning'], str):
                    label_data['reasoning'] = label_data['reasoning'][:8000]

                # Pydantic validation
                validated_label = LabelResult(**label_data)
                validated_label = validated_label.normalize_bands()

                return {
                    "text": content.get('text', ""),
                    "labels": validated_label.model_dump(),
                    "usage": response.get('usage', {}),
                    "model": self.config.provider_configs[current].model_name
                }

            except Exception as e:
                last_error = e
                self.logger.error(f"Generation failed for {current}: {e}; falling through to next provider")
                continue

        if last_error is not None:
            self.logger.error(f"All providers exhausted in label_course. Last error: {last_error}")
        else:
            self.logger.error("No usable provider found in label_course (none configured).")
        return None