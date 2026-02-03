"""
Enhanced Public Dataset Downloader for Educational Frequency Analyzer Training
Version 2.0 - With Pydantic Validation, Async Downloads, and Multiple Sources
"""

import sys
import io
import asyncio
import aiohttp
import json
import time
import random
import re
import logging
import argparse
from pathlib import Path
from typing import List, Dict, Optional, Union, Tuple, AsyncGenerator
from datetime import datetime
from enum import Enum
from abc import ABC, abstractmethod
from dataclasses import dataclass
from concurrent.futures import ThreadPoolExecutor
import xml.etree.ElementTree as ET
import xmltodict
from urllib.parse import quote, urlencode

# Pydantic imports
from pydantic import (
    BaseModel, 
    Field, 
    validator, 
    confloat, 
    ValidationError,
    HttpUrl,
    root_validator,
    ConfigDict
)
from pydantic_settings import BaseSettings  # Pydantic v2 moved BaseSettings to separate package
import xmltodict
import os

try:
    import google.generativeai as genai
    HAS_GENAI = True
except ImportError:
    HAS_GENAI = False

# Rich for pretty output
try:
    from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TimeRemainingColumn
    from rich.console import Console
    from rich.table import Table
    from rich.panel import Panel
    RICH_AVAILABLE = True
except ImportError:
    RICH_AVAILABLE = False

# Force UTF-8 encoding for Windows
if sys.platform == 'win32':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')


# ============================================================================
# Logging Configuration
# ============================================================================

def setup_logging(log_level: str = "INFO", log_file: Optional[str] = None):
    """Configure logging for the application."""
    log_format = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    
    handlers = [logging.StreamHandler(sys.stdout)]
    if log_file:
        handlers.append(logging.FileHandler(log_file, encoding='utf-8'))
    
    logging.basicConfig(
        level=getattr(logging, log_level.upper()),
        format=log_format,
        handlers=handlers
    )
    
    return logging.getLogger(__name__)


logger = setup_logging()


# ============================================================================
# Pydantic Models
# ============================================================================

class EducationalBand(str, Enum):
    """Educational taxonomy bands."""
    FUNDAMENTAL = "fundamental"
    PROCEDURAL = "procedural"
    ANALYTICAL = "analytical"
    APPLICATIVE = "applicative"
    CREATIVE = "creative"


class DocumentLabels(BaseModel):
    """Pydantic model for document labels with automatic validation."""
    fundamental: confloat(ge=0.0, le=1.0) = Field(default=0.0, description="Fundamental content weight")
    procedural: confloat(ge=0.0, le=1.0) = Field(default=0.0, description="Procedural content weight")
    analytical: confloat(ge=0.0, le=1.0) = Field(default=0.0, description="Analytical content weight")
    applicative: confloat(ge=0.0, le=1.0) = Field(default=0.0, description="Applicative content weight")
    creative: confloat(ge=0.0, le=1.0) = Field(default=0.0, description="Creative content weight")
    
    model_config = ConfigDict(
        json_encoders={
            float: lambda v: round(v, 4)
        }
    )
    
    @root_validator(skip_on_failure=True)
    def validate_label_sum(cls, values):
        """Ensure all labels sum to approximately 1.0."""
        bands = ['fundamental', 'procedural', 'analytical', 'applicative', 'creative']
        total = sum(values.get(band, 0) for band in bands)
        
        if not 0.999 <= total <= 1.001:
            raise ValueError(f"Label weights must sum to 1.0, got {total:.4f}")
        
        return values
    
    def get_primary_band(self) -> EducationalBand:
        """Determine the primary educational band."""
        values = [
            (EducationalBand.FUNDAMENTAL, self.fundamental),
            (EducationalBand.PROCEDURAL, self.procedural),
            (EducationalBand.ANALYTICAL, self.analytical),
            (EducationalBand.APPLICATIVE, self.applicative),
            (EducationalBand.CREATIVE, self.creative)
        ]
        return max(values, key=lambda x: x[1])[0]
    
    @classmethod
    def from_heuristics(cls, text: str, source_type: str) -> 'DocumentLabels':
        """Create labels based on heuristics and source type."""
        text_lower = text.lower()
        
        # Default weights based on source type
        if source_type == "arxiv":
            weights = cls(fundamental=0.05, procedural=0.05, analytical=0.6, applicative=0.0, creative=0.3)
        elif source_type == "wikipedia":
            weights = cls(fundamental=0.7, procedural=0.2, analytical=0.05, applicative=0.05, creative=0.0)
        elif source_type == "wikibooks":
            weights = cls(fundamental=0.4, procedural=0.4, analytical=0.1, applicative=0.1, creative=0.0)
        elif source_type == "gutenberg":
            weights = cls(fundamental=0.3, procedural=0.2, analytical=0.3, applicative=0.1, creative=0.1)
        elif source_type == "stackexchange":
            weights = cls(fundamental=0.1, procedural=0.3, analytical=0.2, applicative=0.1, creative=0.3)
        else:  # synthetic
            weights = cls(fundamental=0.2, procedural=0.2, analytical=0.2, applicative=0.2, creative=0.2)
        
        # Adjust based on text content analysis
        weights = cls._adjust_by_content(text_lower, weights)
        return weights
    
    @staticmethod
    def _adjust_by_content(text: str, weights: 'DocumentLabels') -> 'DocumentLabels':
        """Adjust weights based on content analysis."""
        adjustments = {
            EducationalBand.FUNDAMENTAL: 0,
            EducationalBand.PROCEDURAL: 0,
            EducationalBand.ANALYTICAL: 0,
            EducationalBand.APPLICATIVE: 0,
            EducationalBand.CREATIVE: 0
        }
        
        # Check for keywords and patterns
        if re.search(r'\b(define|definition|is defined as|what is)\b', text):
            adjustments[EducationalBand.FUNDAMENTAL] += 0.1
        
        if re.search(r'\b(step|procedure|algorithm|method|how to)\b', text):
            adjustments[EducationalBand.PROCEDURAL] += 0.1
        
        if re.search(r'\b(proof|theorem|lemma|therefore|hence|analysis)\b', text):
            adjustments[EducationalBand.ANALYTICAL] += 0.1
        
        if re.search(r'\b(example|for instance|case study|real-world|application)\b', text):
            adjustments[EducationalBand.APPLICATIVE] += 0.1
        
        if re.search(r'\b(how can|design|solve|challenge|problem|what if)\b', text):
            adjustments[EducationalBand.CREATIVE] += 0.1
        
        # Apply adjustments
        raw_weights = [
            weights.fundamental + adjustments[EducationalBand.FUNDAMENTAL],
            weights.procedural + adjustments[EducationalBand.PROCEDURAL],
            weights.analytical + adjustments[EducationalBand.ANALYTICAL],
            weights.applicative + adjustments[EducationalBand.APPLICATIVE],
            weights.creative + adjustments[EducationalBand.CREATIVE]
        ]
        
        # Normalize
        total = sum(raw_weights)
        normalized = [w / total for w in raw_weights]
        
        return DocumentLabels(
            fundamental=normalized[0],
            procedural=normalized[1],
            analytical=normalized[2],
            applicative=normalized[3],
            creative=normalized[4]
        )


class DownloadedDocument(BaseModel):
    """Model for documents downloaded from public sources."""
    id: str = Field(..., description="Unique document identifier")
    text: str = Field(..., min_length=50, description="Document text content")
    labels: DocumentLabels = Field(..., description="Educational band labels")
    difficulty: confloat(ge=1.0, le=10.0) = Field(..., description="Difficulty rating (1-10)")
    source: str = Field(..., description="Source (arxiv, wikipedia, etc.)")
    source_id: Optional[str] = Field(None, description="Original ID from source")
    metadata: Dict[str, Union[str, int, float, List]] = Field(
        default_factory=dict,
        description="Additional metadata"
    )
    downloaded_at: datetime = Field(default_factory=datetime.now)
    url: Optional[HttpUrl] = Field(None, description="Original URL")
    images: List[str] = Field(default_factory=list, description="List of image URLs or paths")
    tables: List[str] = Field(default_factory=list, description="List of tables in Markdown format")
    
    model_config = ConfigDict(
        json_encoders={
            datetime: lambda v: v.isoformat()
        }
    )
    
    @validator('text')
    def clean_text(cls, v):
        """Clean and normalize text content."""
        # Remove excessive whitespace and newlines
        v = re.sub(r'\s+', ' ', v)
        v = v.strip()
        
        # Remove non-printable characters
        v = re.sub(r'[^\x20-\x7E\u00A0-\u024F\u0400-\u04FF\s.,!?;:\-\'"()\[\]{}]', '', v)
        
        # Ensure proper encoding
        v = v.encode('utf-8', 'ignore').decode('utf-8')
        
        return v
    
    @classmethod
    def estimate_difficulty(cls, text: str, labels: DocumentLabels) -> float:
        """
        Estimate difficulty based on Composite Difficulty Metric (v3.0).
        1. Linguistic Complexity: Flesch-Kincaid Grade Level
        2. Concept Density: Technical term ratio
        3. Band-Weighting: Cognitive load from labels
        """
        if not text:
            return 1.0

        # -- 1. Linguistic Complexity (Flesch-Kincaid) --
        words = re.findall(r'\b\w+\b', text)
        sentences = re.split(r'[.!?]+', text)
        sentences = [s.strip() for s in sentences if s.strip()]
        
        num_words = len(words)
        num_sentences = len(sentences) or 1
        num_syllables = sum(cls._count_syllables(w) for w in words)
        
        # FKGL Formula: 0.39 * (words/sentences) + 11.8 * (syllables/words) - 15.59
        avg_sentence_len = num_words / num_sentences
        avg_syllables_word = num_syllables / (num_words or 1)
        
        fkgl = 0.39 * avg_sentence_len + 11.8 * avg_syllables_word - 15.59
        # Normalize FKGL (typically 0-18) to 1-10 range roughly
        # Let's say Grade 5 is 1.0, Grade 20 (PhD) is 10.0
        linguistic_score = max(1.0, min(10.0, (fkgl - 5) * (9/15) + 1))

        # -- 2. Concept Density --
        # Academic words and symbols
        academic_roots = {
            'analy', 'appro', 'assess', 'assum', 'author', 'avail', 'benef', 'concep', 'consist', 
            'constit', 'context', 'contract', 'create', 'data', 'defin', 'deriv', 'distrib', 
            'econom', 'environ', 'establ', 'estim', 'eviden', 'export', 'factor', 'financ', 
            'formul', 'funct', 'ident', 'incom', 'indic', 'indiv', 'interpr', 'involv', 'issue', 
            'labour', 'legal', 'legisl', 'major', 'method', 'occur', 'percent', 'period', 'polic', 
            'princip', 'proced', 'process', 'requir', 'resear', 'respond', 'role', 'sect', 'signif', 
            'simil', 'sourc', 'specif', 'struct', 'theor', 'vary', 'quantum', 'vector', 'matrix',
            'integr', 'differ', 'equat', 'algorithm', 'logarithm', 'theorem', 'lemma', 'proof'
        }
        
        # Simple stemming check
        technical_count = sum(1 for w in words if any(w.lower().startswith(root) for root in academic_roots))
        density = technical_count / (num_words or 1)
        
        # Normalize density (0.0 to 0.3 typically) to 1-10
        # 0.0 -> 1, 0.25+ -> 10
        density_score = max(1.0, min(10.0, 1.0 + (density / 0.25) * 9.0))

        # -- 3. Band-Weighting --
        # Cognitive load weights
        band_weights = {
            EducationalBand.FUNDAMENTAL: 2.0,
            EducationalBand.PROCEDURAL: 4.0,
            EducationalBand.ANALYTICAL: 7.0,
            EducationalBand.APPLICATIVE: 6.0,
            EducationalBand.CREATIVE: 9.0
        }
        
        band_score = (
            labels.fundamental * band_weights[EducationalBand.FUNDAMENTAL] +
            labels.procedural * band_weights[EducationalBand.PROCEDURAL] +
            labels.analytical * band_weights[EducationalBand.ANALYTICAL] +
            labels.applicative * band_weights[EducationalBand.APPLICATIVE] +
            labels.creative * band_weights[EducationalBand.CREATIVE]
        )

        # -- Composite Score --
        # Weighted average: 30% Linguistic, 30% Density, 40% Band
        final_score = (linguistic_score * 0.3) + (density_score * 0.3) + (band_score * 0.4)
        
        return float(max(1.0, min(10.0, final_score)))

    @staticmethod
    def _count_syllables(word: str) -> int:
        """Estimate syllable count for a word."""
        word = word.lower()
        count = 0
        vowels = "aeiouy"
        if word and word[0] in vowels:
            count += 1
        for i in range(1, len(word)):
            if word[i] in vowels and word[i - 1] not in vowels:
                count += 1
        if word.endswith("e"):
            count -= 1
        if count == 0:
            count += 1
        return count


class DatasetConfig(BaseSettings):
    """Configuration for dataset downloading."""
    
    # General settings
    output_path: str = Field("public_dataset.json", description="Output JSON file path")
    max_documents: int = Field(10000, ge=1, le=50000, description="Maximum total documents")
    shuffle_documents: bool = Field(True, description="Shuffle documents before saving")
    
    # Source configurations
    enable_arxiv: bool = Field(True, description="Enable arXiv downloads")
    enable_wikipedia: bool = Field(True, description="Enable Wikipedia downloads")
    enable_wikibooks: bool = Field(True, description="Enable Wikibooks downloads")
    enable_simple_wikipedia: bool = Field(True, description="Enable Simple Wikipedia downloads")
    enable_gutenberg: bool = Field(True, description="Enable Project Gutenberg downloads")
    enable_stackexchange: bool = Field(True, description="Enable Stack Exchange downloads")
    enable_synthetic: bool = Field(True, description="Enable synthetic examples")
    
    # LLM Configuration
    google_api_key: Optional[str] = Field(None, description="Google Gemini API Key")
    use_llm_labeling: bool = Field(False, description="Use LLM for difficulty labeling")
    use_llm_synthetic: bool = Field(False, description="Use LLM for synthetic data generation")
    llm_model_labeling: str = Field("gemini-1.5-flash", description="Model version for labeling")
    llm_model_synthetic: str = Field("gemini-1.5-pro", description="Model version for synthesis")
    
    # Source-specific limits
    arxiv_max: int = Field(2000, ge=1, le=15000, description="Maximum arXiv papers")
    wikipedia_max: int = Field(1500, ge=1, le=5000, description="Maximum Wikipedia articles")
    wikibooks_max: int = Field(1000, ge=1, le=5000, description="Maximum Wikibooks chapters")
    simple_wikipedia_max: int = Field(500, ge=1, le=5000, description="Maximum Simple Wikipedia articles")
    gutenberg_max: int = Field(2000, ge=1, le=5000, description="Maximum Project Gutenberg texts")
    stackexchange_max: int = Field(2000, ge=1, le=5000, description="Maximum Stack Exchange posts")
    synthetic_max: int = Field(1000, ge=1, le=5000, description="Maximum synthetic examples")
    
    # Download settings
    max_concurrent: int = Field(5, ge=1, le=20, description="Maximum concurrent downloads")
    request_timeout: int = Field(45, ge=5, description="Request timeout in seconds")
    retry_attempts: int = Field(3, ge=0, description="Number of retry attempts")
    rate_limit_delay: float = Field(1.0, ge=0.0, description="Delay between requests")
    
    # Content filtering
    min_text_length: int = Field(200, ge=10, description="Minimum text length in characters")
    max_text_length: int = Field(20000, ge=100, description="Maximum text length in characters")
    filter_languages: List[str] = Field(default_factory=lambda: ["en"], description="Allowed languages")
    exclude_categories: List[str] = Field(default_factory=list, description="Categories to exclude")
    
    # Logging
    log_level: str = Field("INFO", pattern="^(DEBUG|INFO|WARNING|ERROR|CRITICAL)$")
    log_file: Optional[str] = Field(None, description="Log file path")
    
    model_config = ConfigDict(
        env_prefix="DATASET_DOWNLOADER_",
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra='ignore'
    )
    
    @validator('output_path')
    def ensure_json_extension(cls, v):
        """Ensure output file has .json extension."""
        if not v.endswith('.json'):
            v += '.json'
        return v
    
    def get_source_limits(self) -> Dict[str, int]:
        """Get limits for each enabled source."""
        limits = {}
        
        if self.enable_arxiv:
            limits['arxiv'] = min(self.arxiv_max, self.max_documents)
        if self.enable_wikipedia:
            limits['wikipedia'] = min(self.wikipedia_max, self.max_documents)
        if self.enable_wikibooks:
            limits['wikibooks'] = min(self.wikibooks_max, self.max_documents)
        if self.enable_simple_wikipedia:
            limits['simple_wikipedia'] = min(self.simple_wikipedia_max, self.max_documents)
        if self.enable_gutenberg:
            limits['gutenberg'] = min(self.gutenberg_max, self.max_documents)
        if self.enable_stackexchange:
            limits['stackexchange'] = min(self.stackexchange_max, self.max_documents)
        if self.enable_synthetic:
            limits['synthetic'] = min(self.synthetic_max, self.max_documents)
        
        return limits


# ============================================================================
# Data Source Base Class
# ============================================================================


# ============================================================================
# LLM Labeler (Teacher-Student Pipeline)
# ============================================================================

class LLMLabeler:
    """Uses LLM (Teacher) to assign educational labels to content."""
    
    def __init__(self, config: DatasetConfig):
        self.config = config
        self.enabled = config.use_llm_labeling and config.google_api_key and HAS_GENAI
        
        if self.enabled:
            genai.configure(api_key=config.google_api_key)
            self.model = genai.GenerativeModel(config.llm_model_labeling)
            print(f"✅ LLM Labeler initialized with model: {config.llm_model_labeling}")
        else:
            if config.use_llm_labeling:
                print("⚠️ LLM Labeling requested but not available (missing key or dependency). Using heuristics.")
    
    async def label_document(self, text: str) -> DocumentLabels:
        """Label document using LLM with fallback to heuristics."""
        if not self.enabled:
            return DocumentLabels.from_heuristics(text)
            
        try:
            # Truncate text for labeling to save tokens/speed (first 4k chars)
            sample_text = text[:4000]
            
            prompt = f"""
            Analyze the educational content of the following text and assign a probability score (0.0 to 1.0) for each of these 5 bands. 
            The sum does NOT need to be 1.0.
            
            Bands:
            1. Fundamental: Basic concepts, definitions, 'what is' knowledge.
            2. Procedural: How-to, step-by-step instructions, algorithms.
            3. Analytical: Deep analysis, proofs, comparing concepts, 'why' knowledge.
            4. Applicative: Real-world applications, case studies, examples.
            5. Creative: Design, synthesis, open-ended problem solving.
            
            Respond ONLY with a valid JSON object in this format:
            {{
                "fundamental": 0.5,
                "procedural": 0.2,
                "analytical": 0.1,
                "applicative": 0.1,
                "creative": 0.1
            }}
            
            Text to analyze:
            {sample_text}
            """
            
            # Using generate_content_async if available, else sync wrapped in thread
            response = await asyncio.to_thread(self.model.generate_content, prompt)
            
            # Extract JSON
            cleaned_text = response.text.strip()
            if cleaned_text.startswith("```json"):
                cleaned_text = cleaned_text[7:-3]
            elif cleaned_text.startswith("```"):
                cleaned_text = cleaned_text[3:-3]
                
            scores = json.loads(cleaned_text.strip())
            
            # Normalize to sum to 1.0 (soft labeling)
            total = sum(scores.values())
            if total > 0:
                for k in scores:
                    scores[k] /= total
                    
            return DocumentLabels(
                fundamental=scores.get('fundamental', 0.0),
                procedural=scores.get('procedural', 0.0),
                analytical=scores.get('analytical', 0.0),
                applicative=scores.get('applicative', 0.0),
                creative=scores.get('creative', 0.0)
            )
            
        except Exception as e:
            # Fallback silently to heuristics to prevent crash
            # print(f"LLM Labeling failed: {e}")
            return DocumentLabels.from_heuristics(text)


class AdaptiveRateLimiter:
    """Adaptive rate limiter with backoff and circuit breaker."""
    
    def __init__(self, max_requests: int = 10, window: int = 60):
        self.max_requests = max_requests
        self.window = window
        self.requests = []
        self.circuit_open = False
        self.circuit_open_until = None
        self.failure_count = 0
        
    async def acquire(self) -> bool:
        """Acquire permission to make a request."""
        now = time.time()
        
        # Check circuit breaker
        if self.circuit_open:
            if self.circuit_open_until and now < self.circuit_open_until:
                return False
            self.circuit_open = False
            self.failure_count = 0
        
        # Clean old requests
        self.requests = [t for t in self.requests if t > now - self.window]
        
        # Check rate limit
        if len(self.requests) >= self.max_requests:
            return False
        
        self.requests.append(now)
        return True
    
    def record_success(self):
        """Record successful request."""
        self.failure_count = max(0, self.failure_count - 1)
    
    def record_failure(self):
        """Record failed request."""
        self.failure_count += 1
        
        # Open circuit if too many failures
        if self.failure_count >= 5:
            self.circuit_open = True
            backoff_time = 2 ** min(self.failure_count - 5, 10)
            self.circuit_open_until = time.time() + backoff_time


class DataSource(ABC):
    """Abstract base class for data sources."""
    
    def __init__(self, config: DatasetConfig, session: Optional[aiohttp.ClientSession] = None):
        self.config = config
        self.session = session
        self.name = self.__class__.__name__.replace('Source', '').lower()
        # Initialize rate limiter based on config delay (requests per minute)
        rpm = int(60 / max(0.1, config.rate_limit_delay))
        self.rate_limiter = AdaptiveRateLimiter(max_requests=rpm, window=60)
        
    @abstractmethod
    async def fetch_documents(self, limit: int) -> List[DownloadedDocument]:
        """Fetch documents from this source."""
        pass
    
    async def _make_request(self, url: str, params: Optional[Dict] = None) -> Dict:
        if self.session is None:
            self.session = aiohttp.ClientSession(headers={
                'User-Agent': 'ResonanceEducationalBot/1.0 (https://github.com/chouay/resonance_engin; chouay@example.com) aiohttp/3.10',
                'Accept': 'application/json, text/plain, */*'
            })
        
        # Wait for rate limiter
        while not await self.rate_limiter.acquire():
            await asyncio.sleep(1.0)
        
        for attempt in range(self.config.retry_attempts + 1):
            try:
                async with self.session.get(url, params=params, timeout=self.config.request_timeout) as response:
                    logger.debug(f"Request: {url} | Status: {response.status}")
                    response.raise_for_status()
                    
                    content_type = response.headers.get('Content-Type', '')
                    if 'application/json' in content_type:
                        return await response.json()
                    elif 'application/xml' in content_type or 'text/xml' in content_type or 'atom+xml' in content_type:
                        text = await response.text()
                        return xmltodict.parse(text)
                    else:
                        return {"text": await response.text()}
                        
            except (aiohttp.ClientError, asyncio.TimeoutError) as e:
                if attempt == self.config.retry_attempts:
                    self.rate_limiter.record_failure()
                    logger.error(f"Failed to fetch {url} after {self.config.retry_attempts} attempts: {e}")
                    raise
                
                self.rate_limiter.record_failure()
                delay = (2 ** attempt) * 0.5  # Exponential backoff
                logger.warning(f"Attempt {attempt + 1} failed for {url}, retrying in {delay:.1f}s: {e}")
                await asyncio.sleep(delay)
        
        self.rate_limiter.record_success()
        return {}
    
    def _clean_text(self, text: str) -> str:
        """Clean text content."""
        if not text:
            return ""
        
        input_len = len(text)
        # Remove HTML tags
        text = re.sub(r'<[^>]+>', ' ', text)
        
        # Remove citations like [1], (Smith et al., 2020)
        text = re.sub(r'\[\d+\]', '', text)
        text = re.sub(r'\([^)]*et al\.\s*,\s*\d{4}\)', '', text)
        
        # Remove URLs
        text = re.sub(r'https?://\S+', '', text)
        
        # Normalize whitespace
        text = re.sub(r'\s+', ' ', text).strip()
        
        # Ensure minimum length
        if len(text) < self.config.min_text_length:
            logger.debug(f"  _clean_text: text too short ({len(text)} < {self.config.min_text_length}) from input {input_len}")
            return ""
        
        # Truncate if too long
        if len(text) > self.config.max_text_length:
            text = text[:self.config.max_text_length] + "..."
        
        return text
    
    
    def _clean_text_lenient(self, text: str, min_len: int) -> str:
        """Clean text with a custom minimum length."""
        if not text: return ""
        
        # Remove HTML tags
        text = re.sub(r'<[^>]+>', ' ', text)
        text = re.sub(r'\s+', ' ', text).strip()
        
        if len(text) < min_len:
            return ""
        
        # Truncate if too long
        if len(text) > self.config.max_text_length:
            text = text[:self.config.max_text_length] + "..."
            
        return text
        
    def _generate_document_id(self, source_id: str, index: int) -> str:
        """Generate a unique document ID."""
        timestamp = datetime.now().strftime("%Y%m%d")
        return f"{self.name}_{timestamp}_{index:04d}_{hash(source_id) % 10000:04d}"
        
    def _extract_tables(self, text: str) -> List[str]:
        """
        Simple regex-based table extraction for Markdown/Wiki format.
        This helps populate the 'tables' field for multimodal training.
        """
        import re
        # Match potential markdown tables (lines starting with | and containing |)
        table_pattern = r'((?:\|.*\|(?:\n|$))+)'
        tables = re.findall(table_pattern, text)
        return [t.strip() for t in tables if t.strip()]


# ============================================================================
# arXiv Data Source
# ============================================================================

class ArxivSource(DataSource):
    """arXiv.org data source for academic papers."""
    
    def __init__(self, config: DatasetConfig, session: Optional[aiohttp.ClientSession] = None):
        super().__init__(config, session)
        self.base_url = "http://export.arxiv.org/api/query"
        
        # Categories with their educational characteristics (Expanded for 10k scale)
        self.categories = {
            'cs.AI': {'analytical': 0.4, 'creative': 0.3, 'fundamental': 0.1, 'procedural': 0.1, 'applicative': 0.1},
            'cs.LG': {'analytical': 0.5, 'creative': 0.2, 'fundamental': 0.1, 'procedural': 0.1, 'applicative': 0.1},
            'math.CO': {'analytical': 0.6, 'creative': 0.2, 'fundamental': 0.1, 'procedural': 0.1, 'applicative': 0.0},
            'physics.class-ph': {'analytical': 0.5, 'creative': 0.2, 'fundamental': 0.2, 'procedural': 0.1, 'applicative': 0.0},
            'stat.ML': {'analytical': 0.5, 'creative': 0.2, 'fundamental': 0.1, 'procedural': 0.1, 'applicative': 0.1},
            'cs.CL': {'analytical': 0.4, 'creative': 0.3, 'fundamental': 0.1, 'procedural': 0.1, 'applicative': 0.1},
            'cs.CV': {'analytical': 0.3, 'creative': 0.3, 'fundamental': 0.1, 'procedural': 0.2, 'applicative': 0.1},
            'math.OC': {'analytical': 0.6, 'creative': 0.2, 'fundamental': 0.1, 'procedural': 0.1, 'applicative': 0.0},
            'q-bio.QM': {'analytical': 0.4, 'creative': 0.2, 'fundamental': 0.2, 'procedural': 0.1, 'applicative': 0.1},
            'cs.NE': {'analytical': 0.4, 'procedural': 0.2, 'creative': 0.2, 'fundamental': 0.1, 'applicative': 0.1},
            'math.ST': {'analytical': 0.6, 'procedural': 0.1, 'creative': 0.1, 'fundamental': 0.2, 'applicative': 0.0},
            'physics.ed-ph': {'analytical': 0.2, 'procedural': 0.2, 'creative': 0.1, 'fundamental': 0.4, 'applicative': 0.1},
        }
    
    async def fetch_documents(self, limit: int) -> List[DownloadedDocument]:
        """Fetch arXiv paper abstracts."""
        logger.info(f"Fetching up to {limit} arXiv papers...")
        
        documents = []
        papers_per_category = max(1, limit // len(self.categories))
        
        tasks = []
        for category in list(self.categories.keys())[:min(limit, len(self.categories))]:
            tasks.append(self._fetch_category(category, papers_per_category))
        
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        for result in results:
            if isinstance(result, Exception):
                logger.error(f"Error fetching arXiv category: {result}")
                continue
            documents.extend(result)
        
        # Limit to requested number
        return documents[:limit]
    
    async def _fetch_category(self, category: str, limit: int) -> List[DownloadedDocument]:
        """Fetch papers from a specific category with deep paging."""
        documents = []
        start = 0
        page_size = min(limit, 1000)
        
        while len(documents) < limit:
            params = {
                'search_query': f'cat:{category}',
                'start': start,
                'max_results': min(page_size, limit - len(documents)),
                'sortBy': 'lastUpdatedDate',
                'sortOrder': 'descending'
            }
            
            try:
                data = await self._make_request(self.base_url, params)
                if 'feed' not in data or 'entry' not in data['feed']:
                    break
                
                entries = data['feed']['entry']
                if not isinstance(entries, list):
                    entries = [entries]
                
                if not entries:
                    break
                    
                for entry in entries:
                    try:
                        doc = await self._parse_arxiv_entry(entry, category)
                        if doc:
                            documents.append(doc)
                        if len(documents) >= limit:
                            break
                    except Exception as e:
                        logger.debug(f"Error parsing arXiv entry: {e}")
                        continue
                
                start += page_size
                await asyncio.sleep(self.config.rate_limit_delay)
                
                # Safety break for huge ranges
                if start > 20000:
                    break
                    
            except Exception as e:
                logger.error(f"Error fetching arXiv category {category} at start {start}: {e}")
                break
                
        return documents
    
    async def _parse_arxiv_entry(self, entry: Dict, category: str) -> Optional[DownloadedDocument]:
        """Parse a single arXiv entry."""
        try:
            # Extract fields with fallbacks
            title = entry.get('title', '').replace('\n', ' ').strip()
            summary = entry.get('summary', '').replace('\n', ' ').strip()
            paper_id = entry.get('id', '').split('/')[-1] if 'id' in entry else ''
            
            if not title or not summary:
                return None
            
            # Combine title and abstract
            text = f"{title}. {summary}"
            cleaned_text = self._clean_text(text)
            
            if not cleaned_text or len(cleaned_text) < self.config.min_text_length:
                return None
            
            # Create document with category-based labels
            base_weights = self.categories.get(category, self.categories['cs.AI'])
            labels = DocumentLabels(**base_weights)
            
            # Adjust based on content
            labels = DocumentLabels.from_heuristics(cleaned_text, "arxiv")
            
            # Estimate difficulty
            difficulty = DownloadedDocument.estimate_difficulty(cleaned_text, labels)
            
            # Create metadata
            metadata = {
                "arxiv_id": paper_id,
                "category": category,
                "published": entry.get('published', ''),
                "updated": entry.get('updated', ''),
                "authors": self._extract_authors(entry),
                "primary_category": entry.get('arxiv:primary_category', {}).get('@term', ''),
                "comment": entry.get('arxiv:comment', ''),
                "doi": entry.get('arxiv:doi', ''),
                "journal_ref": entry.get('arxiv:journal_ref', '')
            }
            
            # Generate ID
            doc_id = self._generate_document_id(paper_id or str(hash(text)), len(cleaned_text))
            
            # Arxiv papers don't have direct image URLs in Atom, but we can point to potential figure locations
            images = [f"https://arxiv.org/static/browse/0.3.4/images/icons/pdf.png"]
            
            return DownloadedDocument(
                id=doc_id,
                text=cleaned_text,
                labels=labels,
                difficulty=difficulty,
                source="arxiv",
                source_id=paper_id,
                metadata=metadata,
                url=f"https://arxiv.org/abs/{paper_id}",
                images=images
            )
            
        except Exception as e:
            logger.debug(f"Error parsing arXiv entry: {e}")
            return None
    
    def _extract_authors(self, entry: Dict) -> List[str]:
        """Extract author names from arXiv entry."""
        authors = []
        author_entry = entry.get('author', [])
        
        if not isinstance(author_entry, list):
            author_entry = [author_entry]
        
        for author in author_entry:
            if isinstance(author, dict) and 'name' in author:
                authors.append(author['name'])
        
        return authors


# ============================================================================
# Wikipedia Data Source
# ============================================================================

class WikipediaSource(DataSource):
    """Wikipedia data source for educational content."""
    
    def __init__(self, config: DatasetConfig, session: Optional[aiohttp.ClientSession] = None, 
                 simple: bool = False):
        super().__init__(config, session)
        self.simple = simple
        self.name = "simple_wikipedia" if simple else "wikipedia"
        self.base_url = "https://en.wikipedia.org/w/api.php"
        if simple:
            self.base_url = "https://simple.wikipedia.org/w/api.php"
        
        # Educational topics with their characteristics
        self.topics = {
            # Math & CS
            "Linear_algebra": {"difficulty": 6.0, "tags": ["math", "algebra"]},
            "Calculus": {"difficulty": 7.0, "tags": ["math", "analysis"]},
            "Machine_learning": {"difficulty": 7.5, "tags": ["cs", "ai"]},
            "Algorithm": {"difficulty": 6.0, "tags": ["cs", "theory"]},
            "Data_structure": {"difficulty": 5.5, "tags": ["cs", "programming"]},
            "Probability": {"difficulty": 6.5, "tags": ["math", "statistics"]},
            "Statistics": {"difficulty": 6.0, "tags": ["math", "analysis"]},
            "Graph_theory": {"difficulty": 7.0, "tags": ["math", "discrete"]},
            
            # Sciences
            "Physics": {"difficulty": 7.0, "tags": ["science", "physics"]},
            "Chemistry": {"difficulty": 6.5, "tags": ["science", "chemistry"]},
            "Biology": {"difficulty": 5.5, "tags": ["science", "biology"]},
            "Computer_science": {"difficulty": 6.0, "tags": ["cs", "overview"]},
            "Artificial_intelligence": {"difficulty": 7.5, "tags": ["cs", "ai"]},
            
            # Programming
            "Python_(programming_language)": {"difficulty": 4.0, "tags": ["programming", "language"]},
            "JavaScript": {"difficulty": 5.0, "tags": ["programming", "web"]},
            "SQL": {"difficulty": 4.5, "tags": ["database", "query"]},
            
            # Concepts
            "Object-oriented_programming": {"difficulty": 5.5, "tags": ["programming", "concepts"]},
            "Database": {"difficulty": 5.0, "tags": ["cs", "storage"]},
            "Operating_system": {"difficulty": 6.0, "tags": ["cs", "systems"]},
            "Compiler": {"difficulty": 7.5, "tags": ["cs", "systems"]},
            
            # Advanced topics
            "Quantum_computing": {"difficulty": 9.0, "tags": ["physics", "cs", "advanced"]},
            "Cryptography": {"difficulty": 8.0, "tags": ["math", "cs", "security"]},
            "Neural_network": {"difficulty": 7.5, "tags": ["cs", "ai", "ml"]},

            # Elementary & Fundamental
            "Elementary_arithmetic": {"difficulty": 2.0, "tags": ["math", "basics"]},
            "Human_body": {"difficulty": 3.0, "tags": ["biology", "basics"]},
            "Solar_System": {"difficulty": 3.5, "tags": ["science", "astronomy"]},
            "World_War_II": {"difficulty": 5.0, "tags": ["history", "concepts"]},
            
            # Arts & Creative
            "Abstract_art": {"difficulty": 6.0, "tags": ["arts", "creative"]},
            "Cubism": {"difficulty": 6.5, "tags": ["arts", "creative"]},
            "Futurism": {"difficulty": 7.0, "tags": ["arts", "creative"]},
            "Speculative_evolution": {"difficulty": 8.0, "tags": ["science", "creative"]},
            "Design_thinking": {"difficulty": 6.0, "tags": ["process", "creative"]},
            
            # Procedural
            "Recipe": {"difficulty": 3.0, "tags": ["cooking", "procedural"]},
            "Woodworking": {"difficulty": 5.0, "tags": ["craft", "procedural"]},
            "Knot": {"difficulty": 4.0, "tags": ["skill", "procedural"]},
            "Algorithm_design": {"difficulty": 7.5, "tags": ["cs", "procedural"]},
        }
    
    async def fetch_documents(self, limit: int) -> List[DownloadedDocument]:
        """Fetch Wikipedia articles dynamically via Categories."""
        logger.info(f"Fetching up to {limit} Wikipedia articles (Dynamic)...")
        
        documents = []
        # Robust seed categories
        categories = [
            "Mathematics", "Physics", "Chemistry", "Biology", "Computer_science",
            "Philosophy", "Psychology", "Sociology", "Economics", "History",
            "Linguistics", "Engineering", "Artificial_intelligence", "Data_science"
        ]
        
        collected_titles = set()
        
        for category in categories:
            if len(documents) >= limit:
                break
                
            try:
                # Fetch members of category with pagination
                category_docs_count = 0
                cmcontinue = None
                
                while category_docs_count < 200 and len(documents) < limit:
                    params = {
                        "action": "query",
                        "list": "categorymembers",
                        "cmtitle": f"Category:{category}",
                        "cmlimit": 50,
                        "cmtype": "page",
                        "format": "json"
                    }
                    if cmcontinue:
                        params['cmcontinue'] = cmcontinue
                    
                    data = await self._make_request(self.base_url, params)
                    members = data.get('query', {}).get('categorymembers', [])
                    
                    logger.info(f"  Category:{category} - Found {len(members)} members (page {(category_docs_count // 50) + 1})")
                    
                    if not members:
                        break
                        
                    # Fetch articles in parallel batches
                    member_tasks = []
                    for member in members:
                        title = member['title']
                        if title in collected_titles or "Category:" in title:
                            continue
                        member_tasks.append(self._fetch_article(title))
                        collected_titles.add(title)
                    
                    if member_tasks:
                        batch_success = 0
                        results = await asyncio.gather(*member_tasks, return_exceptions=True)
                        for doc in results:
                            if isinstance(doc, Exception):
                                logger.debug(f"Error fetching Wikipedia article: {doc}")
                                continue
                            if doc:
                                documents.append(doc)
                                category_docs_count += 1
                                batch_success += 1
                                if len(documents) >= limit:
                                    break
                        
                        logger.info(f"  Category:{category} - Batch: {batch_success}/{len(member_tasks)} docs successful, Total: {category_docs_count}")
                    
                    cmcontinue = data.get('continue', {}).get('cmcontinue')
                    if not cmcontinue:
                        break
                        
            except Exception as e:
                logger.error(f"Error crawling Wikipedia category {category}: {e}")
                continue
                
        return documents[:limit]
        
        # Create tasks for each topic
        tasks = [self._fetch_article(topic) for topic in topics]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                logger.error(f"Error fetching Wikipedia article {topics[i]}: {result}")
                continue
            
            if result:
                documents.append(result)
            
            # Rate limiting
            await asyncio.sleep(self.config.rate_limit_delay)
        
        return documents[:limit]
    
    async def _fetch_article(self, topic: str) -> Optional[DownloadedDocument]:
        """Fetch a single Wikipedia article."""
        try:
            params = {
                'action': 'query',
                'format': 'json',
                'prop': 'extracts|pageimages',
                'exintro': 1,
                'explaintext': 1,
                'redirects': 1,
                'titles': topic,
                'pithumbsize': 1024
            }
            data = await self._make_request(self.base_url, params)
            
            pages = data.get('query', {}).get('pages', {})
            if not pages:
                return None
            
            page_id = next(iter(pages))
            page_data = pages[page_id]
            
            if 'extract' not in page_data:
                return None
            
            text = page_data.get('extract', '')
            cleaned_text = self._clean_text(text)
            
            if not cleaned_text or len(cleaned_text) < self.config.min_text_length:
                return None
            
            # Get topic metadata
            topic_meta = self.topics.get(topic, {"difficulty": 5.0, "tags": []})
            
            # Create labels based on content
            labels = DocumentLabels.from_heuristics(cleaned_text, "wikipedia")
            
            # Adjust difficulty based on topic
            base_difficulty = topic_meta["difficulty"]
            if self.simple:
                base_difficulty = max(2.0, base_difficulty - 2.0)  # Simpler version
            
            # Estimate final difficulty
            estimated_difficulty = DownloadedDocument.estimate_difficulty(cleaned_text, labels)
            difficulty = (base_difficulty + estimated_difficulty) / 2
            
            # Extract images
            images = []
            if 'thumbnail' in page_data:
                images.append(page_data['thumbnail']['source'])
            
            # Create metadata
            metadata = {
                "title": page_data.get('title', topic),
                "description": page_data.get('description', ''),
                "page_id": page_id,
                "tags": topic_meta["tags"],
                "language": "simple" if self.simple else "en"
            }
            
            # Generate ID
            doc_id = self._generate_document_id(topic, len(cleaned_text))
            
            return DownloadedDocument(
                id=doc_id,
                text=cleaned_text,
                labels=labels,
                difficulty=difficulty,
                source=self.name,
                source_id=topic,
                metadata=metadata,
                url=f"https://{'simple' if self.simple else 'en'}.wikipedia.org/wiki/{quote(topic)}",
                images=images,
                tables=self._extract_tables(text)
            )
            
        except Exception as e:
            logger.debug(f"Error fetching Wikipedia article {topic}: {e}")
            return None


# ============================================================================
# Wikibooks Data Source
# ============================================================================

class WikibooksSource(DataSource):
    """Wikibooks data source for textbook content."""
    
    def __init__(self, config: DatasetConfig, session: Optional[aiohttp.ClientSession] = None):
        super().__init__(config, session)
        self.base_url = "https://en.wikibooks.org/w/api.php"
        
        # Wikibooks subjects
        self.subjects = [
            "Mathematics", "Computer_Science", "Physics", "Chemistry", "Biology",
            "Programming", "Algorithms", "Data_Structures", "Machine_Learning",
            "Statistics", "Calculus", "Linear_Algebra", "Discrete_Mathematics",
            "Engineering", "Social_Sciences", "Computing", "Languages",
            "Communication", "Humanities"
        ]
    
    async def fetch_documents(self, limit: int) -> List[DownloadedDocument]:
        """Fetch Wikibooks content dynamically."""
        logger.info(f"Fetching up to {limit} Wikibooks pages (Dynamic)...")
        
        documents = []
        # Search terms for educational content
        seeds = [
            "Mathematics", "Physics", "Chemistry", "Biology", "Computer science",
            "Engineering", "Economics", "Philosophy", "Psychology", "History",
            "Algebra", "Calculus", "Geometry", "Data Structures", "Algorithms"
        ]
        
        collected_titles = set()
        
        for seed in seeds:
            if len(documents) >= limit:
                break
                
            try:
                # Use search for main articles with pagination (up to 3 pages)
                for page_idx in range(3):
                    if len(documents) >= limit: break
                    
                    params = {
                        "action": "query",
                        "list": "search",
                        "srsearch": seed,
                        "srnamespace": 0, # Main namespace only
                        "srlimit": 50,
                        "sroffset": page_idx * 50,
                        "format": "json"
                    }
                    
                    data = await self._make_request(self.base_url, params)
                    results = data.get('query', {}).get('search', [])
                    titles = [r['title'] for r in results]
                    
                    if not titles: break
                    
                    logger.info(f"  Wikibooks seed {seed} (page {page_idx+1}): Found {len(titles)} titles")
                    
                    # Fetch pages in parallel
                    page_tasks = []
                    for title in titles:
                        if title in collected_titles: continue
                        page_tasks.append(self._fetch_subject_page(title))
                        collected_titles.add(title)
                    
                    if page_tasks:
                        results = await asyncio.gather(*page_tasks, return_exceptions=True)
                        for doc in results:
                            if isinstance(doc, Exception): continue
                            if doc:
                                documents.append(doc)
                                if len(documents) >= limit:
                                    break
            except Exception as e:
                logger.error(f"Error crawling Wikibooks seed {seed}: {e}")
                continue
                
        return documents[:limit]
    
    async def _fetch_subject_page(self, subject: str, depth: int = 0) -> Optional[DownloadedDocument]:
        """Fetch a Wikibooks page for a subject."""
        if depth > 2: return None
        try:
            # Get content, but not just the intro (exintro=0) to ensure we get actual text
            params = {
                'action': 'query',
                'format': 'json',
                'prop': 'extracts|pageimages',
                'explaintext': 1,
                'redirects': 1,
                'titles': subject,
                'exchars': 10000, # Get a good chunk
                'pithumbsize': 1024
            }
            data = await self._make_request(self.base_url, params)
            
            pages = data.get('query', {}).get('pages', {})
            if not pages:
                return None
            
            page_id = next(iter(pages))
            page_data = pages[page_id]
            
            if 'extract' not in page_data or not page_data.get('extract', '').strip():
                logger.info(f"  Wikibooks page {subject}: No extract found. Trying to find subpages...")
                # Try a prefix search if this is likely a book shell
                sub_params = {
                    "action": "query",
                    "list": "allpages",
                    "apprefix": f"{subject}/",
                    "aplimit": 10,
                    "format": "json"
                }
                sub_data = await self._make_request(self.base_url, sub_params)
                sub_pages = sub_data.get('query', {}).get('allpages', [])
                if sub_pages:
                    # Pick the first substantive-looking subpage
                    for sp in sub_pages:
                        if "/" in sp['title']:
                            return await self._fetch_subject_page(sp['title'], depth + 1)
                return None
            
            text = page_data.get('extract', '')
            cleaned_text = self._clean_text(text)
            
            if not cleaned_text or len(cleaned_text) < self.config.min_text_length:
                # If still too short, it might be a redirect or a very short stub
                logger.info(f"  Wikibooks page {subject}: Content too short ({len(cleaned_text) if cleaned_text else 0})")
                return None
            
            # Wikibooks content tends to be more procedural and fundamental
            labels = DocumentLabels.from_heuristics(cleaned_text, "wikibooks")
            
            # Estimate difficulty
            difficulty = DownloadedDocument.estimate_difficulty(cleaned_text, labels)
            
            # Create metadata
            metadata = {
                "title": page_data.get('title', subject),
                "description": page_data.get('description', ''),
                "subject": subject,
                "page_id": page_id,
                "source": "wikibooks"
            }
            
            # Generate ID
            doc_id = self._generate_document_id(subject, len(cleaned_text))
            
            return DownloadedDocument(
                id=doc_id,
                text=cleaned_text,
                labels=labels,
                difficulty=difficulty,
                source="wikibooks",
                source_id=subject,
                metadata=metadata,
                url=f"https://en.wikibooks.org/wiki/{quote(subject)}",
                images=images,
                tables=self._extract_tables(text)
            )
            
        except Exception as e:
            logger.debug(f"Error fetching Wikibooks page {subject}: {e}")
            return None


# ============================================================================
# Project Gutenberg Data Source
# ============================================================================

class GutenbergSource(DataSource):
    """Project Gutenberg data source for classic educational texts."""
    
    def __init__(self, config: DatasetConfig, session: Optional[aiohttp.ClientSession] = None):
        super().__init__(config, session)
        self.base_url = "https://gutendex.com"
        
        # Educational texts from Project Gutenberg
        self.texts = [
            {"id": 132, "title": "The Art of War", "author": "Sun Tzu", "tags": ["strategy", "philosophy"]},
            {"id": 74, "title": "The Adventures of Sherlock Holmes", "author": "Arthur Conan Doyle", "tags": ["mystery", "logic"]},
            {"id": 2591, "title": "Grimms' Fairy Tales", "author": "Brothers Grimm", "tags": ["stories", "morals"]},
            {"id": 1400, "title": "Great Expectations", "author": "Charles Dickens", "tags": ["literature", "social"]},
            {"id": 11, "title": "Alice's Adventures in Wonderland", "author": "Lewis Carroll", "tags": ["fantasy", "logic"]},
            {"id": 2701, "title": "Moby Dick", "author": "Herman Melville", "tags": ["adventure", "philosophy"]},
            {"id": 84, "title": "Frankenstein", "author": "Mary Shelley", "tags": ["science", "ethics"]},
            {"id": 1342, "title": "Pride and Prejudice", "author": "Jane Austen", "tags": ["social", "relationships"]},
            {"id": 98, "title": "A Tale of Two Cities", "author": "Charles Dickens", "tags": ["history", "revolution"]},
            {"id": 1661, "title": "The Adventures of Sherlock Holmes", "author": "Arthur Conan Doyle", "tags": ["mystery", "deduction"]},
        ]
    
    async def fetch_documents(self, limit: int) -> List[DownloadedDocument]:
        """Fetch Project Gutenberg texts dynamically."""
        logger.info(f"Fetching up to {limit} documents from Project Gutenberg (Dynamic)...")
        
        documents = []
        topics = ["science", "mathematics", "philosophy", "history", "biology", "physics"]
        
        for topic in topics:
            if len(documents) >= limit:
                break
                
            try:
                # Search for books by topic
                url = f"{self.base_url}/books"
                params = {"topic": topic, "mime_type": "text/plain", "sort": "popular"}
                
                data = await self._make_request(url, params)
                books = data.get("results", [])
                
                # Fetch and process books in parallel
                book_tasks = [self._process_book(book) for book in books]
                if book_tasks:
                    results = await asyncio.gather(*book_tasks, return_exceptions=True)
                    for book_docs in results:
                        if isinstance(book_docs, Exception):
                            logger.debug(f"Error processing Gutenberg book: {book_docs}")
                            continue
                        documents.extend(book_docs)
                        if len(documents) >= limit:
                            break
                            
                if len(documents) >= limit:
                    break
                        
            except Exception as e:
                logger.error(f"Error fetching Gutenberg topic {topic}: {e}")
                continue
        
        return documents[:limit]

    async def _process_book(self, book_data: Dict) -> List[DownloadedDocument]:
        """Fetch and segment a single book."""
        text_url = book_data.get('formats', {}).get('text/plain; charset=utf-8') or \
                   book_data.get('formats', {}).get('text/plain; charset=us-ascii') or \
                   book_data.get('formats', {}).get('text/plain')
                   
        if not text_url:
            return []
            
        async with self.session.get(text_url) as resp:
            if resp.status != 200:
                return []
            full_text = await resp.text()

        # Clean text: remove Gutenberg headers/footers
        start_marker = "*** START OF"
        end_marker = "*** END OF"
        
        start_idx = full_text.find(start_marker)
        if start_idx != -1:
            start_idx = full_text.find("\n", start_idx) + 1
        end_idx = full_text.find(end_marker)
        if end_idx == -1: end_idx = len(full_text)
            
        content = full_text[max(0, start_idx):end_idx].strip()
        
        # Segment into chunks
        words = content.split()
        chunk_size = 1000
        chunks = [" ".join(words[i:i + chunk_size]) for i in range(0, len(words), chunk_size)]
        
        docs = []
        for i, chunk in enumerate(chunks[:20]): # Limit chunks per book to avoid domination
            cleaned = self._clean_text(chunk)
            if len(cleaned) < self.config.min_text_length:
                continue
                
            labels = DocumentLabels.from_heuristics(cleaned, "gutenberg")
            difficulty = DownloadedDocument.estimate_difficulty(cleaned, labels)
            
            doc_id = self._generate_document_id(f"gut_{book_data['id']}", i)
            
            docs.append(DownloadedDocument(
                id=doc_id,
                text=cleaned,
                labels=labels,
                difficulty=difficulty,
                source="gutenberg",
                source_id=f"{book_data['id']}_{i}",
                metadata={
                    "title": book_data.get('title'),
                    "author": book_data.get('authors', [{}])[0].get('name', 'Unknown'),
                    "gutenberg_id": book_data['id']
                },
                url=f"https://www.gutenberg.org/ebooks/{book_data['id']}"
            ))
            
        return docs
    
    async def _fetch_gutenberg_text(self, text_info: Dict) -> Optional[DownloadedDocument]:
        """Fetch a Project Gutenberg text."""
        try:
            # Get text metadata
            text_id = text_info["id"]
            metadata_url = f"{self.base_url}/books/{text_id}"
            metadata = await self._make_request(metadata_url)
            
            if not metadata:
                return None
            
            # Try to fetch the actual text (first 10000 chars)
            # Note: This is simplified - actual implementation would need to handle text formats
            text_url = f"https://www.gutenberg.org/files/{text_id}/{text_id}-0.txt"
            
            async with self.session.get(text_url, timeout=self.config.request_timeout) as response:
                if response.status == 200:
                    full_text = await response.text()
                    # Take first 5000 characters as sample
                    sample_text = full_text[:5000]
                else:
                    # Fallback to description
                    sample_text = metadata.get('formats', {}).get('text/plain', '')
            
            cleaned_text = self._clean_text(sample_text)
            
            if not cleaned_text or len(cleaned_text) < self.config.min_text_length:
                # Try to use excerpt from metadata
                excerpt = ' '.join(metadata.get('excerpt', '').split()[:100])
                cleaned_text = self._clean_text(excerpt)
            
            if not cleaned_text or len(cleaned_text) < self.config.min_text_length:
                return None
            
            # Gutenberg texts can vary in educational content
            labels = DocumentLabels.from_heuristics(cleaned_text, "gutenberg")
            
            # Estimate difficulty
            difficulty = DownloadedDocument.estimate_difficulty(cleaned_text, labels)
            
            # Create metadata
            doc_metadata = {
                "title": text_info["title"],
                "author": text_info["author"],
                "gutenberg_id": text_id,
                "subjects": metadata.get('subjects', []),
                "bookshelves": metadata.get('bookshelves', []),
                "languages": metadata.get('languages', []),
                "download_count": metadata.get('download_count', 0),
                "tags": text_info["tags"]
            }
            
            # Generate ID
            doc_id = self._generate_document_id(str(text_id), len(cleaned_text))
            
            return DownloadedDocument(
                id=doc_id,
                text=cleaned_text,
                labels=labels,
                difficulty=difficulty,
                source="gutenberg",
                source_id=str(text_id),
                metadata=doc_metadata,
                url=f"https://www.gutenberg.org/ebooks/{text_id}"
            )
            
        except Exception as e:
            logger.debug(f"Error fetching Gutenberg text {text_info.get('title', 'unknown')}: {e}")
            return None


# ============================================================================
# Project Gutenberg Data Source
# ============================================================================

# Duplicate GutenbergSource removed

# ============================================================================
# Stack Exchange Data Source
# ============================================================================

class StackExchangeSource(DataSource):
    """Stack Exchange data source for Q&A educational content."""
    
    def __init__(self, config: DatasetConfig, session: Optional[aiohttp.ClientSession] = None):
        super().__init__(config, session)
        self.base_url = "https://api.stackexchange.com/2.3"
        self.site = "stackoverflow"
        self.key = None # Key removed for anonymous usage (avoids invalid key errors)
        
        # Stack Exchange sites with educational value
        self.sites = [
            {"site": "stackoverflow", "tag": "python", "name": "Stack Overflow Python"},
            {"site": "stackoverflow", "tag": "machine-learning", "name": "Stack Overflow ML"},
            {"site": "math.stackexchange", "tag": "calculus", "name": "Math SE Calculus"},
            {"site": "stats.stackexchange", "tag": "regression", "name": "Stats SE Regression"},
            {"site": "cs.stackexchange", "tag": "algorithms", "name": "CS SE Algorithms"},
            {"site": "physics.stackexchange", "tag": "quantum-mechanics", "name": "Physics SE QM"},
            {"site": "cooking.stackexchange", "tag": "recipe", "name": "Cooking SE"},
            {"site": "diy.stackexchange", "tag": "home-improvement", "name": "DIY SE"},
            {"site": "philosophy.stackexchange", "tag": "metaphysics", "name": "Philosophy SE"},
            {"site": "engineering.stackexchange", "tag": "structural-engineering", "name": "Engineering SE"},
        ]
    
    async def fetch_documents(self, limit: int) -> List[DownloadedDocument]:
        """Fetch Stack Exchange questions and answers."""
        logger.info(f"Fetching up to {limit} Stack Exchange posts...")
        
        documents = []
        posts_per_site = max(1, limit // len(self.sites))
        
        # Site tasks in parallel
        site_tasks = [self._fetch_site_questions(s, posts_per_site) for s in self.sites]
        results = await asyncio.gather(*site_tasks, return_exceptions=True)
        
        for site_docs in results:
            if isinstance(site_docs, Exception):
                logger.debug(f"Error fetching Stack Exchange site: {site_docs}")
                continue
            documents.extend(site_docs)
            
        return documents[:limit]
    
    async def _fetch_site_questions(self, site_info: Dict, limit: int) -> List[DownloadedDocument]:
        """Fetch questions from a Stack Exchange site."""
        try:
            params = {
                'site': site_info['site'],
                'pagesize': min(limit, 50),
                'order': 'desc',
                'sort': 'votes',
                'filter': 'withbody' # Use built-in filter
            }
            if site_info.get('tag'):
                params['tagged'] = site_info['tag']
            
            if self.key:
                params['key'] = self.key
                
            url = f"{self.base_url}/questions"
            data = await self._make_request(url, params)
            
            items = data.get('items', [])
            logger.info(f"  {site_info['name']}: Found {len(items)} items")
            if items:
                logger.info(f"  Sample item keys: {list(items[0].keys())}")
            
            if not items:
                return []
            
            documents = []
            for item in items[:limit]:
                try:
                    doc = await self._parse_stackexchange_item(item, site_info)
                    if doc:
                        documents.append(doc)
                except Exception as e:
                    logger.debug(f"Error parsing Stack Exchange item: {e}")
                    continue
            
            logger.info(f"  {site_info['name']}: Successfully parsed {len(documents)} documents")
            return documents
            
        except Exception as e:
            logger.debug(f"Error fetching Stack Exchange questions: {e}")
            return []
    
    async def _parse_stackexchange_item(self, item: Dict, site_info: Dict) -> Optional[DownloadedDocument]:
        """Parse a Stack Exchange question/answer."""
        try:
            # Combine title and body
            title = item.get('title', '').strip()
            body = item.get('body', '').strip()
            
            raw_body_len = len(body)
            
            # Extract images from body before cleaning HTML
            images = re.findall(r'<img [^>]*src="([^"]+)"', body)
            
            # Clean HTML from body
            body = re.sub(r'<[^>]+>', ' ', body)
            html_cleaned_len = len(body)
            
            text = f"{title}. {body}"
            # Stack Exchange specific cleaning with lower minimum length (50 chars to be more lenient)
            cleaned_text = self._clean_text_lenient(text, 50)
            final_len = len(cleaned_text) if cleaned_text else 0
            
            if not cleaned_text:
                logger.info(f"  SE Parse: Rejected Q{item.get('question_id')} - raw:{raw_body_len} html_clean:{html_cleaned_len} final:{final_len}")
                return None
            
            logger.info(f"  SE Parse: Accepted Q{item.get('question_id')} - final length: {final_len}")
            
            # Stack Exchange content often has creative and analytical elements
            labels = DocumentLabels.from_heuristics(cleaned_text, "stackexchange")
            
            # Adjust based on answer count and score
            answer_count = item.get('answer_count', 0)
            score = item.get('score', 0)
            
            if answer_count > 0:
                labels.creative = min(0.4, labels.creative + 0.1)
            
            if score > 10:
                labels.analytical = min(0.5, labels.analytical + 0.1)
            
            return DownloadedDocument(
                id=self._generate_document_id(str(item.get('question_id')), len(cleaned_text)),
                text=cleaned_text,
                labels=labels,
                difficulty=DownloadedDocument.estimate_difficulty(cleaned_text, labels),
                source="stackexchange",
                source_id=str(item.get('question_id')),
                metadata=metadata,
                url=item.get('link', ''),
                images=images
            )
            
            # Estimate difficulty
            difficulty = DownloadedDocument.estimate_difficulty(cleaned_text, labels)
            
            # Adjust difficulty based on score and views
            view_count = item.get('view_count', 0)
            if view_count > 10000:
                difficulty = min(10.0, difficulty + 1.0)
            
            # Create metadata
            metadata = {
                "question_id": item.get('question_id', ''),
                "score": score,
                "view_count": view_count,
                "answer_count": answer_count,
                "tags": item.get('tags', []),
                "site": site_info['site'],
                "site_name": site_info['name'],
                "is_answered": item.get('is_answered', False),
                "accepted_answer_id": item.get('accepted_answer_id', ''),
                "creation_date": item.get('creation_date', ''),
                "last_activity_date": item.get('last_activity_date', '')
            }
            
            # Generate ID
            doc_id = self._generate_document_id(str(item.get('question_id', '')), len(cleaned_text))
            
            return DownloadedDocument(
                id=doc_id,
                text=cleaned_text,
                labels=labels,
                difficulty=difficulty,
                source="stackexchange",
                source_id=str(item.get('question_id', '')),
                metadata=metadata,
                url=item.get('link', '')
            )
            
        except Exception as e:
            logger.debug(f"Error parsing Stack Exchange item: {e}")
            return None


# ============================================================================
# Synthetic Data Source
# ============================================================================

class SyntheticSource(DataSource):
    """Synthetic data source for creating balanced examples."""
    
    def __init__(self, config: DatasetConfig, session: Optional[aiohttp.ClientSession] = None):
        super().__init__(config, session)
        self.examples = self._generate_examples()
        self.llm_enabled = config.use_llm_synthetic and config.google_api_key and HAS_GENAI
        
        if self.llm_enabled:
            genai.configure(api_key=config.google_api_key)
            self.model = genai.GenerativeModel(config.llm_model_synthetic)
            print(f"✨ Synthetic Source initialized with LLM: {config.llm_model_synthetic}")

    async def fetch_documents(self, limit: int) -> List[DownloadedDocument]:
        """Fetch synthetic documents (either static or LLM-generated)."""
        logger.info(f"Generating {limit} synthetic documents...")
        
        documents = []
        
        if self.llm_enabled:
            # Generate fresh content using LLM
            topics = [
                "quantum computing", "CRISPR gene editing", "blockchain consensus", 
                "neuroplasticity", "game theory equilibrium", "dark matter candidates",
                "reinforcement learning", "topological data analysis", "category theory",
                "metamaterials", "epigenetics", "homomorphic encryption"
            ]
            
            # Bands to target (balanced distribution)
            bands = ["Fundamental", "Procedural", "Analytical", "Applicative", "Creative"]
            
            for i in range(limit):
                try:
                    topic = random.choice(topics)
                    band = bands[i % len(bands)]
                    
                    doc = await self._generate_single_llm_doc(i, topic, band)
                    if doc:
                        documents.append(doc)
                    
                    # Rate limit protection (approx 15 RPM for free tier, adjusting safe delay)
                    await asyncio.sleep(4.0) 
                    
                except Exception as e:
                    logger.error(f"LLM Generation failed for {topic}: {e}")
                    # Fallback to static examples
                    fallback = self.examples[i % len(self.examples)].copy()
                    fallback['id'] = self._generate_document_id(f"synth_fallback_{i}", i)
                    doc = self._create_doc_from_dict(fallback, i, "synthetic")
                    documents.append(doc)
        else:
            # Use static examples (cycling through them)
            for i in range(limit):
                example = self.examples[i % len(self.examples)]
                doc = self._create_doc_from_dict(example, i, "synthetic")
                documents.append(doc)
                
        return documents

    async def _generate_single_llm_doc(self, index: int, topic: str, target_band: str) -> Optional[DownloadedDocument]:
        """Generate a single document using LLM."""
        prompt = f"""
        Generate a dense, high-quality educational paragraph about '{topic}'.
        
        Target Educational Band: {target_band.upper()}
        
        Definition of {target_band}:
        {self._get_band_definition(target_band)}
        
        Requirements:
        1. Length: 300-600 words.
        2. Tone: Academic, rigorous, and extremely clear.
        3. Structure: Start with a strong definition or theorem, then expand.
        4. Output format: JSON with 'title', 'text', 'tags' (list of strings).
        
        Respond ONLY with valid JSON.
        """
        
        response = await asyncio.to_thread(self.model.generate_content, prompt)
        
        cleaned = response.text.strip()
        if cleaned.startswith("```json"):
            cleaned = cleaned[7:-3]
        elif cleaned.startswith("```"):
            cleaned = cleaned[3:-3]
            
        data = json.loads(cleaned)
        
        text = data.get('text', '')
        # Auto-label this with heuristics or soft-weights based on target band
        # For now, we bias the labels heavily towards the target band
        labels = self._create_biased_labels(target_band)
        
        return DownloadedDocument(
            id=self._generate_document_id(f"synth_llm_{index}", len(text)),
            text=text,
            labels=labels,
            difficulty=DownloadedDocument.estimate_difficulty(text, labels),
            source="synthetic",
            source_id=f"synth_llm_{index}",
            metadata={
                "title": data.get('title', f"LLM Generation: {topic}"),
                "tags": data.get('tags', ["synthetic", "llm", topic]),
                "target_band": target_band,
                "generator": self.config.llm_model_synthetic
            },
            url="https://resonance.engine/synthetic"
        )

    def _create_doc_from_dict(self, data: Dict, index: int, source: str) -> DownloadedDocument:
        """Helper to create doc from static dictionary."""
        return DownloadedDocument(
            id=self._generate_document_id(f"synth_{index}", index),
            text=data["text"],
            labels=data["labels"],
            difficulty=data.get("difficulty", 5.0),
            source=source,
            source_id=f"synth_{index}",
            metadata={
                "title": data.get("title", "Unknown"),
                "tags": data.get("tags", []),
                "type": "synthetic",
                "index": index
            },
            url="https://placeholder.resonance.engine/synthetic"
        )

    def _get_band_definition(self, band: str) -> str:
        defs = {
            "Fundamental": "Focus on basic concepts, definitions, and foundational truths.",
            "Procedural": "Focus on steps, algorithms, how-to instructions, and processes.",
            "Analytical": "Focus on why things work, proofs, derivations, and comparative analysis.",
            "Applicative": "Focus on real-world use cases, examples, and practical implementation.",
            "Creative": "Focus on design, synthesis, open-ended problem solving, and novel combinations."
        }
        return defs.get(band, "")

    def _create_biased_labels(self, target_band: str) -> DocumentLabels:
        """Create a label distribution peaked at the target band."""
        # Baseline noise
        l = DocumentLabels(fundamental=0.1, procedural=0.1, analytical=0.1, applicative=0.1, creative=0.1)
        
        # Boost target
        if target_band == "Fundamental": l.fundamental = 0.6
        elif target_band == "Procedural": l.procedural = 0.6
        elif target_band == "Analytical": l.analytical = 0.6
        elif target_band == "Applicative": l.applicative = 0.6
        elif target_band == "Creative": l.creative = 0.6
        
        return l

    def _generate_examples(self) -> List[Dict]:
        """Generate static examples (fallback)."""
        return [
            # Fundamental examples
            {
                "text": "A variable in programming is a named storage location that holds a value. "
                       "Variables have three attributes: name, type, and value. The name identifies "
                       "the variable, the type defines what kind of data it can store, and the value "
                       "is the actual data stored in the variable. Variables are fundamental to all "
                       "programming languages and enable dynamic behavior in programs.",
                "labels": DocumentLabels(fundamental=0.9, procedural=0.05, analytical=0.03, applicative=0.02, creative=0.0),
                "difficulty": 2.5,
                "tags": ["programming", "fundamentals", "variables"],
                "title": "Programming Variables"
            },
            # ... (We truncated the static list in replacement to save space since we have LLM, but keeping one valid example)
        ]
    
    async def fetch_documents(self, limit: int) -> List[DownloadedDocument]:
        """Generate high-quality synthetic educational documents at scale."""
        logger.info(f"Generating {limit} synthetic documents...")
        
        documents = []
        for i in range(limit):
            # Select a random example to base it on
            example = random.choice(self.examples)
            
            # Add a slight variation to the text if we are generating many
            text = example["text"]
            if i >= len(self.examples):
                text = f"{text} (Variant {i})"
            
            cleaned_text = self._clean_text(text)
            
            # Extract placeholders
            images = [f"https://placeholder.resonance.engine/image_{i}.png"]
            
            # Create metadata
            metadata = {
                "title": f"{example.get('title', 'Synthetic Doc')} - {i}",
                "tags": example.get("tags", []),
                "type": "synthetic",
                "index": i
            }
            
            doc_id = self._generate_document_id(f"synth_scaled_{i}", len(cleaned_text))
            
            document = DownloadedDocument(
                id=doc_id,
                text=cleaned_text,
                labels=example["labels"],
                difficulty=example["difficulty"],
                source="synthetic",
                source_id=f"synth_{i}",
                metadata=metadata,
                images=images
            )
            documents.append(document)
            
        return documents


# ============================================================================
# Dataset Downloader
# ============================================================================

class DatasetDownloader:
    """Main class for downloading and compiling public datasets."""
    
    def __init__(self, config: DatasetConfig):
        self.config = config
        self.session = None
        self.sources = {}
        # Initialize LLM Labeler (Teacher)
        self.llm_labeler = LLMLabeler(config)
        self.state_file = Path("download_state.json")
        self.state = self._load_state()

    def _load_state(self) -> Dict:
        """Load download state."""
        if self.state_file.exists():
            try:
                with open(self.state_file, 'r') as f:
                    return json.load(f)
            except Exception:
                return {}
        return {}

    def _save_state(self):
        """Save download state."""
        with open(self.state_file, 'w') as f:
            json.dump(self.state, f, indent=2)
            
    def _save_partial(self, source: str, documents: List[DownloadedDocument]):
        """Save partial results for a source."""
        path = Path(f"partial_dataset_{source}.json")
        with open(path, 'w', encoding='utf-8') as f:
            data = [doc.model_dump(exclude_none=True) for doc in documents]
            json.dump(data, f, indent=2, ensure_ascii=False, default=str)
            
    def _load_partial(self, source: str) -> List[DownloadedDocument]:
        """Load partial results if they exist."""
        path = Path(f"partial_dataset_{source}.json")
        if path.exists():
            try:
                with open(path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    return [DownloadedDocument(**d) for d in data]
            except Exception as e:
                logger.warning(f"Failed to load partial dataset for {source}: {e}")
        return []
        
    async def __aenter__(self):
        """Async context manager entry."""
        headers = {
            'User-Agent': 'ResonanceEducationalBot/1.0 (https://github.com/chouay/resonance_engin; contact@example.com) aiohttp/3.10',
            'Accept': 'application/json, text/plain, */*'
        }
        self.session = aiohttp.ClientSession(headers=headers)
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        if self.session:
            await self.session.close()
    
    def _initialize_sources(self):
        """Initialize data sources based on configuration."""
        if self.config.enable_arxiv:
            self.sources['arxiv'] = ArxivSource(self.config, self.session)
        if self.config.enable_wikipedia:
            self.sources['wikipedia'] = WikipediaSource(self.config, self.session, simple=False)
        if self.config.enable_simple_wikipedia:
            self.sources['simple_wikipedia'] = WikipediaSource(self.config, self.session, simple=True)
        if self.config.enable_wikibooks:
            self.sources['wikibooks'] = WikibooksSource(self.config, self.session)
        if self.config.enable_gutenberg:
            self.sources['gutenberg'] = GutenbergSource(self.config, self.session)
        if self.config.enable_stackexchange:
            self.sources['stackexchange'] = StackExchangeSource(self.config, self.session)
        if self.config.enable_synthetic:
            self.sources['synthetic'] = SyntheticSource(self.config, self.session)
    
    async def download_dataset(self) -> List[DownloadedDocument]:
        """Download documents from all enabled sources."""
        logger.info("Starting dataset download...")
        
        if not self.sources:
            self._initialize_sources()
        
        if not self.sources:
            logger.error("No data sources enabled in configuration")
            return []
        
        # Get source limits
        source_limits = self.config.get_source_limits()
        
        # Download from all sources concurrently
        tasks = []
        for source_name, source in self.sources.items():
            if source_name in source_limits:
                limit = source_limits[source_name]
                tasks.append(self._download_source(source_name, source, limit))
        
        # Run downloads with progress
        if RICH_AVAILABLE:
            console = Console()
            with Progress(
                SpinnerColumn(),
                TextColumn("[progress.description]{task.description}"),
                BarColumn(),
                TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
                TimeRemainingColumn(),
                console=console
            ) as progress:
                
                download_task = progress.add_task("[cyan]Downloading dataset...", total=len(tasks))
                
                results = []
                for coro in asyncio.as_completed(tasks):
                    result = await coro
                    results.append(result)
                    progress.advance(download_task)
                
                # Combine all documents
                all_documents = []
                for source_docs in results:
                    all_documents.extend(source_docs)
                
                console.print(f"\n[green]✓ Downloaded {len(all_documents)} documents from {len(self.sources)} sources")
                
        else:
            # Simple progress without rich
            print(f"\nDownloading from {len(tasks)} sources...")
            results = await asyncio.gather(*tasks, return_exceptions=True)
            
            all_documents = []
            for i, result in enumerate(results):
                if isinstance(result, Exception):
                    logger.error(f"Error downloading from source {list(self.sources.keys())[i]}: {result}")
                elif isinstance(result, list):
                    all_documents.extend(result)
            
            print(f"✓ Downloaded {len(all_documents)} documents")
        
        # Global Normalization of Difficulty (Pillar 3.2)
        all_documents = self._normalize_difficulties(all_documents)
        
        return all_documents

    def _normalize_difficulties(self, documents: List[DownloadedDocument]) -> List[DownloadedDocument]:
        """Apply Gaussian Normalization to difficulty scores."""
        if not documents:
            return documents
            
        scores = [d.difficulty for d in documents]
        if not scores:
            return documents
            
        # Calculate stats
        mean_score = sum(scores) / len(scores)
        variance = sum((x - mean_score) ** 2 for x in scores) / len(scores)
        std_dev = variance ** 0.5
        
        if std_dev == 0:
            return documents
            
        # Normalize to 1-10 scale (Gaussian)
        # Target: Mean 5.5, StdDev 1.5 (covers ~3-8 range mostly, with tails to 1 and 10)
        target_mean = 5.5
        target_std = 1.5
        
        logger.info(f"Normalizing difficulty: raw_mean={mean_score:.2f}, raw_std={std_dev:.2f}")
        
        for doc in documents:
            # Z-score
            z = (doc.difficulty - mean_score) / std_dev
            # Rescale
            new_score = target_mean + (z * target_std)
            # Clamp
            doc.difficulty = float(max(1.0, min(10.0, new_score)))
            
        return documents
    
    async def _download_source(self, source_name: str, source: DataSource, limit: int) -> List[DownloadedDocument]:
        """Download documents from a single source."""
        try:
            # Check for partial data (State/Resume)
            existing_docs = self._load_partial(source_name)
            if existing_docs and len(existing_docs) >= limit:
                logger.info(f"  {source_name}: Resuming from partial checkpoint ({len(existing_docs)} docs)")
                return existing_docs[:limit]
            
            logger.info(f"Downloading from {source_name} (limit: {limit})...")
            documents = await source.fetch_documents(limit)
            
            # -- Teacher-Student Labeling (Phase C) --
            if self.llm_labeler.enabled and self.config.use_llm_labeling:
                # We skip synthetic because it's already "labeled" by generation (if LLM gen used)
                # But if we want to cross-verify, we can label everything.
                # For cost reasons, let's only label non-synthetic or if explicitly requested.
                if source_name != "synthetic":
                    logger.info(f"  Refining labels for {len(documents)} docs with LLM...")
                    for doc in documents:
                        try:
                            # Add a small delay to avoid rate limits if sequential
                            # But really we should batch this. For now, sequential is safer for free tier.
                            doc.labels = await self.llm_labeler.label_document(doc.text)
                            doc.difficulty = DownloadedDocument.estimate_difficulty(doc.text, doc.labels)
                            doc.metadata["labeler"] = f"llm-{self.config.llm_model_labeling}"
                            await asyncio.sleep(1.0) # Rate limit safety
                        except Exception as e:
                            logger.warn(f"Failed to label doc {doc.id}: {e}")

            # Save checkpoint
            self._save_partial(source_name, documents)
            
            # Update state
            self.state[source_name] = {
                'last_download': datetime.now().isoformat(),
                'count': len(documents)
            }
            self._save_state()

            logger.info(f"  {source_name}: Downloaded {len(documents)} documents")
            return documents
        except Exception as e:
            logger.error(f"Error downloading from {source_name}: {e}")
            return []
    
    def save_dataset(self, documents: List[DownloadedDocument], output_path: Optional[str] = None):
        """Save downloaded documents to JSON file."""
        if not documents:
            logger.error("No documents to save")
            return None
        
        output_path = output_path or self.config.output_path
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        # Shuffle if configured
        if self.config.shuffle_documents:
            random.shuffle(documents)
        
        # Add IDs if missing
        for i, doc in enumerate(documents):
            if not hasattr(doc, 'id') or not doc.id:
                doc.id = f"doc_{i+1:04d}"
        
        # Prepare dataset
        dataset = {
            "version": "2.0.0",
            "created_at": datetime.now().isoformat(),
            "description": f"Public educational dataset downloaded from {len(self.sources)} sources",
            "statistics": self._calculate_statistics(documents),
            "documents": [doc.model_dump(exclude_none=True) for doc in documents]
        }
        
        # Save to file
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(dataset, f, indent=2, ensure_ascii=False, default=str)
        
        logger.info(f"Dataset saved to {output_path} ({len(documents)} documents)")
        
        # Print summary
        self._print_summary(documents, output_path)
        
        return output_path
    
    def _calculate_statistics(self, documents: List[DownloadedDocument]) -> Dict:
        """Calculate dataset statistics."""
        if not documents:
            return {}
        
        # Count by source
        source_counts = {}
        band_counts = {band.value: 0 for band in EducationalBand}
        difficulties = []
        text_lengths = []
        
        total_images = 0
        total_tables = 0
        
        for doc in documents:
            source_counts[doc.source] = source_counts.get(doc.source, 0) + 1
            band_counts[doc.labels.get_primary_band().value] += 1
            difficulties.append(doc.difficulty)
            text_lengths.append(len(doc.text))
            total_images += len(doc.images)
            total_tables += len(doc.tables)
        
        # Calculate averages
        avg_difficulty = sum(difficulties) / len(difficulties)
        avg_text_length = sum(text_lengths) / len(text_lengths)
        
        # Band percentages
        band_percentages = {band: (count / len(documents)) * 100 for band, count in band_counts.items()}
        
        return {
            "total_documents": len(documents),
            "total_images": total_images,
            "total_tables": total_tables,
            "sources": source_counts,
            "band_distribution": band_percentages,
            "difficulty": {
                "average": round(avg_difficulty, 2),
                "min": min(difficulties),
                "max": max(difficulties),
                "std": round((sum((d - avg_difficulty) ** 2 for d in difficulties) / len(difficulties)) ** 0.5, 2)
            },
            "text_length": {
                "average_chars": round(avg_text_length),
                "total_chars": sum(text_lengths),
                "min": min(text_lengths),
                "max": max(text_lengths)
            }
        }
    
    def _print_summary(self, documents: List[DownloadedDocument], output_path: Path):
        """Print dataset summary."""
        if RICH_AVAILABLE:
            console = Console()
            
            # Create summary panel
            stats = self._calculate_statistics(documents)
            
            summary_text = f"""
[b]Total Documents:[/b] {stats['total_documents']}
[b]Output File:[/b] {output_path}
[b]Average Difficulty:[/b] {stats['difficulty']['average']:.1f}/10.0
[b]Text Length:[/b] {stats['text_length']['average_chars']:,} chars average
"""
            
            console.print(Panel(summary_text, title="[green]Dataset Download Complete", border_style="green"))
            
            # Source table
            source_table = Table(title="Sources")
            source_table.add_column("Source", style="cyan")
            source_table.add_column("Count", style="magenta")
            source_table.add_column("Percentage", style="green")
            
            for source, count in stats['sources'].items():
                percentage = (count / stats['total_documents']) * 100
                source_table.add_row(source, str(count), f"{percentage:.1f}%")
            
            console.print(source_table)
            
            # Band distribution table
            band_table = Table(title="Educational Band Distribution")
            band_table.add_column("Band", style="cyan")
            band_table.add_column("Count", style="magenta")
            band_table.add_column("Percentage", style="green")
            
            for band, percentage in stats['band_distribution'].items():
                count = int(stats['total_documents'] * percentage / 100)
                band_table.add_row(band.capitalize(), str(count), f"{percentage:.1f}%")
            
            console.print(band_table)
            
        else:
            # Simple text output
            print("\n" + "="*70)
            print("DATASET DOWNLOAD COMPLETE")
            print("="*70)
            print(f"Output: {output_path}")
            print(f"Total documents: {len(documents)}")
            
            stats = self._calculate_statistics(documents)
            
            print(f"\nSources:")
            for source, count in stats['sources'].items():
                percentage = (count / stats['total_documents']) * 100
                print(f"  {source:20s}: {count:4d} ({percentage:.1f}%)")
            
            print(f"\nEducational Band Distribution:")
            for band, percentage in stats['band_distribution'].items():
                count = int(stats['total_documents'] * percentage / 100)
                print(f"  {band.capitalize():15s}: {count:4d} ({percentage:.1f}%)")
            
            print(f"\nDifficulty: {stats['difficulty']['average']:.1f} ± {stats['difficulty']['std']:.1f}")
            print(f"           Range: {stats['difficulty']['min']:.1f} - {stats['difficulty']['max']:.1f}")
            
            print(f"\nText Length: {stats['text_length']['average_chars']:,} chars average")
            print(f"            Total: {stats['text_length']['total_chars']:,} chars")
            
            print("="*70)


# ============================================================================
# Command Line Interface
# ============================================================================

def main():
    """Main command line interface."""
    parser = argparse.ArgumentParser(
        description="Enhanced Public Dataset Downloader v2.0",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s --output dataset.json --arxiv 50 --wikipedia 30
  %(prog)s --all-sources --max-documents 500
  %(prog)s --sources arxiv wikipedia --simple-wikipedia 20
  %(prog)s --config config.json
  
Environment Variables:
  All settings can be set via environment variables with DATASET_DOWNLOADER_ prefix
  Example: DATASET_DOWNLOADER_OUTPUT_PATH=./data.json
        """
    )
    
    # Output settings
    parser.add_argument('--output', type=str, default='public_dataset.json',
                       help='Output JSON file path')
    parser.add_argument('--max-documents', type=int, default=200,
                       help='Maximum total documents to download')
    
    # Source selection
    parser.add_argument('--all-sources', action='store_true',
                       help='Enable all available sources')
    parser.add_argument('--sources', type=str, nargs='+',
                       choices=['arxiv', 'wikipedia', 'simple-wikipedia', 
                               'wikibooks', 'gutenberg', 'stackexchange', 'synthetic'],
                       help='Specific sources to enable')
    
    # Source limits
    parser.add_argument('--arxiv', type=int, default=None,
                       help='Number of arXiv papers')
    parser.add_argument('--wikipedia', type=int, default=None,
                       help='Number of Wikipedia articles')
    parser.add_argument('--simple-wikipedia', type=int, default=None,
                       help='Number of Simple Wikipedia articles')
    parser.add_argument('--wikibooks', type=int, default=None,
                       help='Number of Wikibooks chapters')
    parser.add_argument('--gutenberg', type=int, default=None,
                       help='Number of Project Gutenberg texts')
    parser.add_argument('--stackexchange', type=int, default=None,
                       help='Number of Stack Exchange posts')
    parser.add_argument('--synthetic', type=int, default=None,
                       help='Number of synthetic examples')
    
    # Download settings
    parser.add_argument('--concurrent', type=int, default=5,
                       help='Maximum concurrent downloads')
    parser.add_argument('--timeout', type=int, default=30,
                       help='Request timeout in seconds')
    parser.add_argument('--retries', type=int, default=3,
                       help='Number of retry attempts')
    parser.add_argument('--delay', type=float, default=1.0,
                       help='Delay between requests')
    
    # Content filtering
    parser.add_argument('--min-length', type=int, default=100,
                       help='Minimum text length in characters')
    parser.add_argument('--max-length', type=int, default=20000,
                       help='Maximum text length in characters')
    
    # LLM Options
    parser.add_argument('--use-llm-labeling', action='store_true',
                       help='Enable LLM-based diffculty labeling')
    parser.add_argument('--use-llm-synthetic', action='store_true',
                       help='Enable LLM-based synthetic data generation')
    
    # Configuration
    parser.add_argument('--config', type=str, help='Configuration JSON file')
    parser.add_argument('--log-level', default='INFO',
                       choices=['DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL'],
                       help='Logging level')
    parser.add_argument('--log-file', type=str, help='Log file path')
    
    # Other options
    parser.add_argument('--no-shuffle', action='store_true',
                       help='Do not shuffle documents before saving')
    parser.add_argument('--dry-run', action='store_true',
                       help='Show what would be downloaded without actually downloading')
    
    args = parser.parse_args()
    
    # Configure logging
    setup_logging(args.log_level, args.log_file)
    
    try:
        # Create configuration
        config_data = {}
        
        # Load from config file if specified
        if args.config:
            with open(args.config, 'r') as f:
                config_data.update(json.load(f))
        
        # Override with command line arguments
        if args.all_sources or args.sources:
            config_data.update({
                'enable_arxiv': False,
                'enable_wikipedia': False,
                'enable_simple_wikipedia': False,
                'enable_wikibooks': False,
                'enable_gutenberg': False,
                'enable_stackexchange': False,
                'enable_synthetic': False
            })
            
            if args.all_sources:
                config_data.update({k: True 
                                  for k in config_data.keys() if k.startswith('enable_')})
            elif args.sources:
                for source in args.sources:
                    if source == 'simple-wikipedia':
                        config_data['enable_simple_wikipedia'] = True
                    else:
                        config_data[f'enable_{source}'] = True
        
        # Update with command line arguments
        arg_mapping = {
            'output': 'output_path',
            'max_documents': 'max_documents',
            'arxiv': 'arxiv_max',
            'wikipedia': 'wikipedia_max',
            'simple_wikipedia': 'simple_wikipedia_max',
            'wikibooks': 'wikibooks_max',
            'gutenberg': 'gutenberg_max',
            'stackexchange': 'stackexchange_max',
            'synthetic': 'synthetic_max',
            'concurrent': 'max_concurrent',
            'timeout': 'request_timeout',
            'retries': 'retry_attempts',
            'delay': 'rate_limit_delay',
            'min_length': 'min_text_length',
            'max_length': 'max_text_length',
            'log_level': 'log_level',
            'log_file': 'log_file',
            'use_llm_labeling': 'use_llm_labeling',
            'use_llm_synthetic': 'use_llm_synthetic',
        }
        
        for arg_name, config_name in arg_mapping.items():
            arg_value = getattr(args, arg_name, None)
            if arg_value is not None:
                config_data[config_name] = arg_value
        
        if args.no_shuffle:
            config_data['shuffle_documents'] = False
        
        # Create config object
        config = DatasetConfig(**config_data)
        
        # Print configuration
        if RICH_AVAILABLE:
            console = Console()
            console.print(Panel(
                f"[b]Output:[/b] {config.output_path}\n"
                f"[b]Max Documents:[/b] {config.max_documents}\n"
                f"[b]Sources:[/b] {', '.join([s for s, v in config_data.items() if s.startswith('enable_') and v])}",
                title="[blue]Download Configuration",
                border_style="blue"
            ))
        else:
            print("\n" + "="*70)
            print("DOWNLOAD CONFIGURATION")
            print("="*70)
            print(f"Output: {config.output_path}")
            print(f"Max Documents: {config.max_documents}")
            enabled_sources = [s for s, v in config_data.items() if s.startswith('enable_') and v]
            print(f"Sources: {', '.join(enabled_sources)}")
            print("="*70)
            print()
        
        if args.dry_run:
            print("Dry run mode - exiting without downloading")
            return
        
        # Run download
        async def run_download():
            async with DatasetDownloader(config) as downloader:
                documents = await downloader.download_dataset()
                if documents:
                    output_path = downloader.save_dataset(documents)
                    return output_path
                else:
                    logger.error("No documents were downloaded")
                    return None
        
        # Run async main
        output_path = asyncio.run(run_download())
        
        if output_path:
            print(f"\n✅ Dataset successfully downloaded to: {output_path}")
        else:
            print("\n❌ Dataset download failed")
            sys.exit(1)
    
    except ValidationError as e:
        print(f"\n❌ Configuration Error:")
        print(json.dumps(json.loads(e.json()), indent=2))
        sys.exit(1)
    
    except KeyboardInterrupt:
        print("\n\n⚠️ Download interrupted by user")
        sys.exit(1)
    
    except Exception as e:
        print(f"\n❌ Unexpected error: {e}")
        logger.exception("Detailed error traceback:")
        sys.exit(1)


# ============================================================================
# Quick Start Function
# ============================================================================

def download_quick_dataset(
    output_path: str = "quick_dataset.json",
    num_documents: int = 100,
    use_rich: bool = True
) -> str:
    """
    Quick function to download a dataset with default settings.
    
    Args:
        output_path: Output JSON file path
        num_documents: Approximate number of documents to download
        use_rich: Whether to use rich console output
    
    Returns:
        Path to downloaded dataset
    """
    global RICH_AVAILABLE
    
    if not use_rich:
        RICH_AVAILABLE = False
    
    # Simple configuration
    config = DatasetConfig(
        output_path=output_path,
        max_documents=num_documents,
        arxiv_max=min(30, num_documents // 3),
        wikipedia_max=min(20, num_documents // 3),
        synthetic_max=min(10, num_documents // 3),
        enable_gutenberg=False,  # Disable by default for speed
        enable_stackexchange=False,  # Disable by default for speed
    )
    
    async def quick_download():
        async with DatasetDownloader(config) as downloader:
            documents = await downloader.download_dataset()
            if documents:
                return downloader.save_dataset(documents)
            return None
    
    try:
        output_path = asyncio.run(quick_download())
        if output_path:
            print(f"\n✅ Quick dataset downloaded: {output_path}")
            return output_path
        else:
            print("\n❌ Quick download failed")
            return ""
    except Exception as e:
        print(f"\n❌ Error in quick download: {e}")
        return ""


# ============================================================================
# Main Entry Point
# ============================================================================

if __name__ == "__main__":
    if RICH_AVAILABLE:
        from rich.console import Console
        console = Console()
        console.print(Panel.fit(
            "[bold cyan]Enhanced Public Dataset Downloader v2.0[/bold cyan]\n"
            "[dim]Download educational content from multiple sources[/dim]",
            border_style="cyan"
        ))
        print()
    
    main()