"""
Production-Grade Dataset Quality Analyzer v2.0
Enterprise-ready with streaming, async, security, and extensibility.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import mmap
import os
import re
import signal
import gzip
import sys
import time
import warnings
from abc import ABC, abstractmethod
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum, auto
from pathlib import Path
from typing import (
    Any,
    AsyncIterator,
    Callable,
    Dict,
    Generic,
    Iterator,
    List,
    Literal,
    Optional,
    Protocol,
    Set,
    Tuple,
    TypeVar,
    Union,
)
import zlib

# Third-party imports with graceful degradation
try:
    import numpy as np # type: ignore
    from numpy.typing import NDArray
    NUMPY_AVAILABLE = True
except ImportError:
    NUMPY_AVAILABLE = False

try:
    import orjson  # Faster JSON processing
    ORJSON_AVAILABLE = True
except ImportError:
    ORJSON_AVAILABLE = False

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    class BaseModel:
        def __init__(self, **kwargs: Any) -> None: ...
        def model_dump(self, **kwargs: Any) -> dict[str, Any]: ...
        def dict(self, **kwargs: Any) -> dict[str, Any]: ...
        # Standard attributes used across the engine to avoid attribute-access errors
        total_documents: int
        total_words: int
        total_sentences: int
        total_unique_words: int
        source_distribution: Dict[str, int]
        band_distribution: Dict[str, int]
        word_count_distribution: Dict[str, int]
        word_count_stats: Dict[str, float]
        sentence_count_stats: Dict[str, float]
        vocab_stats: Dict[str, float]
        ttr_stats: Dict[str, float]
        short_documents: List[Dict[str, Any]]
        long_documents: List[Dict[str, Any]]
        empty_documents: List[Dict[str, Any]]
        low_vocab_documents: List[Dict[str, Any]]
        duplicates: List[Dict[str, Any]]
        quality_scores: Dict[str, Any]
        processing_summary: Dict[str, Any]
        recommendations: List[str]
        priority: str
        analyzer_version: str
        analysis_timestamp: Any
    def Field(default: Any = None, default_factory: Any = None, **kwargs: Any) -> Any: ...
    def field_validator(*args: Any, **kwargs: Any) -> Any: ...
    class ConfigDict(dict): pass
    PYDANTIC_AVAILABLE = True
else:
    try:
        from pydantic import BaseModel, ConfigDict, Field, field_validator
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

try:
    import aiofiles
    AIOFILES_AVAILABLE = True
except ImportError:
    AIOFILES_AVAILABLE = False

try:
    from nltk.tokenize import sent_tokenize
    from nltk.stem import PorterStemmer, WordNetLemmatizer
    from nltk.corpus import stopwords
    NLTK_AVAILABLE = True
except ImportError:
    NLTK_AVAILABLE = False

# Configure structured logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - [%(filename)s:%(lineno)d] - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)

# Windows console encoding fix
if sys.platform == 'win32':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except (AttributeError, Exception):
        pass


# ============================================================================
# CONFIGURATION & SCHEMAS
# ============================================================================

class AnalysisLevel(Enum):
    """Analysis depth levels for performance tuning"""
    BASIC = auto()      # Word/sentence counts only
    STANDARD = auto()   # + Vocabulary, readability
    DEEP = auto()       # + NLP, semantic analysis
    FORENSIC = auto()   # + Duplicate detection, anomaly detection


class OutputFormat(Enum):
    """Available output formats"""
    CONSOLE = "console"
    JSON = "json"
    JSONL = "jsonl"           # Streaming JSON lines
    HTML = "html"
    MARKDOWN = "markdown"
    CSV = "csv"
    PARQUET = "parquet"       # For large-scale analytics
    JUNIT = "junit"           # CI/CD integration


class ThresholdConfig(BaseModel):
    """Configuration for quality thresholds and processing limits"""
    
    model_config = ConfigDict(arbitrary_types_allowed=True)
    
    # Text length (words)
    short_doc_words: int = 100
    long_doc_words: int = 10000
    empty_doc_threshold: int = 5
    min_docs_for_training: int = 10000
    short_doc_percent_threshold: float = 0.05
    min_avg_words_per_doc: int = 200
    
    # Proportions
    duplicate_percent_threshold: float = 0.1
    max_duplicate_ratio: float = 0.3
    
    # Category targets (e.g., DocLayNet labels)
    band_targets: Dict[str, float] = Field(default_factory=lambda: {
        'text': 0.6,
        'title': 0.1,
        'table': 0.1,
        'figure': 0.1,
        'list': 0.1
    })
    
    # Resource limits
    max_workers: int = Field(default_factory=lambda: os.cpu_count() or 4)
    chunk_size: int = 1000
    use_streaming_threshold_mb: float = 100.0


class DocumentMetrics(BaseModel):
    """Metadata and metrics for a single document"""
    
    model_config = ConfigDict(arbitrary_types_allowed=True)
    
    document_id: str
    source: str
    word_count: int
    sentence_count: int
    vocab_size: int
    unique_ratio: float
    avg_word_length: float
    avg_sentence_length: float
    dominant_band: Optional[str] = None
    band_scores: Dict[str, float] = Field(default_factory=dict)
    readability_score: Optional[float] = None
    checksum: str
    processing_time_ms: float
    language_detected: Optional[str] = None
    duplicate_of: Optional[str] = None
    quality_flags: List[str] = Field(default_factory=list)
    
    def to_dict(self) -> Dict[str, Any]:
        return self.model_dump()


class DatasetMetrics(BaseModel):
    """Aggregated metrics for the entire dataset"""
    
    model_config = ConfigDict(arbitrary_types_allowed=True)
    
    total_documents: int
    total_words: int
    total_sentences: int
    total_unique_words: int
    
    source_distribution: Dict[str, int]
    band_distribution: Dict[str, int]
    word_count_distribution: Dict[str, int]
    
    word_count_stats: Dict[str, float]
    sentence_count_stats: Dict[str, float]
    vocab_stats: Dict[str, float]
    ttr_stats: Dict[str, float]
    
    short_documents: List[Dict[str, Any]]
    long_documents: List[Dict[str, Any]]
    empty_documents: List[Dict[str, Any]]
    low_vocab_documents: List[Dict[str, Any]]
    duplicates: List[Dict[str, Any]]
    
    quality_scores: Dict[str, float]
    processing_summary: Dict[str, Any]
    recommendations: List[str]
    priority: Literal["critical", "high", "medium", "low"]
    
    analyzer_version: str = "2.0.0"
    analysis_timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    
if not PYDANTIC_AVAILABLE:
    ThresholdConfig = dataclass(ThresholdConfig) # type: ignore
    DocumentMetrics = dataclass(DocumentMetrics) # type: ignore
    DatasetMetrics = dataclass(DatasetMetrics) # type: ignore


# ============================================================================
# SECURITY & VALIDATION
# ============================================================================

class SecureSerializer:
    """Secure serialization avoiding pickle vulnerabilities"""
    
    @staticmethod
    def compute_checksum(text: str) -> str:
        """SHA-256 based checksum (secure alternative to MD5)"""
        return hashlib.sha256(text.encode('utf-8')).hexdigest()[:16]
    
    @staticmethod
    def safe_json_dump(obj: Any, path: Path) -> None:
        """Safe JSON serialization with atomic writes"""
        temp_path = path.with_suffix('.tmp')
        try:
            if ORJSON_AVAILABLE:
                with open(temp_path, 'wb') as f:
                    f.write(orjson.dumps(obj, option=orjson.OPT_INDENT_2))
            else:
                with open(temp_path, 'w', encoding='utf-8') as f:
                    json.dump(obj, f, indent=2, default=str)
            
            # Atomic rename
            temp_path.replace(path)
            logger.info(f"Saved data to {path}")
            
        except Exception:
            temp_path.unlink(missing_ok=True)
            raise
    
    @staticmethod
    def safe_json_load(path: Path) -> Any:
        """Safe JSON loading with size limits"""
        max_size = 100 * 1024 * 1024  # 100MB limit
        
        if path.stat().st_size > max_size:
            raise ValueError(f"File too large: {path}")
        
        if ORJSON_AVAILABLE:
            with open(path, 'rb') as f:
                return orjson.loads(f.read())
        else:
            with open(path, 'r', encoding='utf-8') as f:
                return json.load(f)


class DocumentValidator:
    """Schema validation for documents"""
    
    REQUIRED_FIELDS = {'id', 'text'}
    ALLOWED_TYPES = {
        'id': (str, int),
        'text': str,
        'source': str,
        'labels': dict,
        'metadata': dict
    }
    
    @classmethod
    def validate(cls, doc: Dict[str, Any]) -> Tuple[bool, List[str], Dict[str, Any]]:
        """
        Validate document structure.
        Returns: (is_valid, issues, sanitized_doc)
        """
        issues = []
        sanitized = {}
        
        # Check required fields
        missing = cls.REQUIRED_FIELDS - set(doc.keys())
        if missing:
            issues.append(f"Missing required fields: {missing}")
            return False, issues, {}
        
        # Type validation and sanitization
        for field, expected_types in cls.ALLOWED_TYPES.items():
            if field not in doc:
                continue
                
            value = doc[field]
            if not isinstance(value, expected_types):
                issues.append(f"Field '{field}': expected {expected_types}, got {type(value)}")
                continue
            
            # Sanitize
            if field == 'text':
                # Limit text size to prevent memory attacks
                if len(value) > 10_000_000:  # 10MB limit per doc
                    issues.append(f"Text too large: {len(value)} chars")
                    value = value[:10_000_000]
                sanitized[field] = value
            elif field == 'id':
                sanitized[field] = str(value)
            else:
                sanitized[field] = value
        
        # Validate labels if present
        if 'labels' in sanitized:
            labels = sanitized['labels']
            if not isinstance(labels, dict):
                issues.append("Labels must be a dictionary")
            else:
                # Ensure numeric values
                sanitized['labels'] = {
                    k: float(v) if isinstance(v, (int, float, str)) and str(v).replace('.','').isdigit() else 0.0
                    for k, v in labels.items()
                }
        
        return len(issues) == 0, issues, sanitized


# ============================================================================
# STREAMING & MEMORY MANAGEMENT
# ============================================================================

class StreamingJSONReader:
    """Memory-efficient JSON streaming for large datasets"""
    
    def __init__(self, file_path: Union[str, Path], chunk_size: int = 8192):
        self.file_path = Path(file_path)
        self.chunk_size = chunk_size
        self._validate_file()
    
    def _validate_file(self) -> None:
        if not self.file_path.exists():
            raise FileNotFoundError(f"Dataset file not found: {self.file_path}")
        
        # Security: Check file size
        size_mb = self.file_path.stat().st_size / (1024 * 1024)
        if size_mb > 10_000:  # 10GB safety limit
            raise ValueError(f"File too large: {size_mb:.0f}MB")
    
    def iter_documents(self) -> Iterator[Dict[str, Any]]:
        """
        Stream documents from JSON/JSONL/GZ files.
        Supports both array format [{"id":...},...] and JSONL format.
        """
        open_fn = gzip.open if self.file_path.suffix == '.gz' else open
        
        with open_fn(self.file_path, 'rt', encoding='utf-8') as f:
            # Improved detection: Only treat as JSONL if the first line is a valid complete JSON object
            try:
                # Read first non-empty line
                first_line = ""
                for line in f:
                    stripped = line.strip()
                    if stripped:
                        first_line = stripped
                        break
                
                f.seek(0)
                
                if first_line.startswith('['):
                    # Standard JSON array - use iterative parsing
                    yield from self._iter_json_array(f)
                elif first_line.startswith('{'):
                    # Could be JSONL or a single object. 
                    # Try to parse the first line as a complete object.
                    try:
                        json.loads(first_line)
                        is_jsonl = True
                        # If it's valid, check if there's a second line that's also an object
                        # (to avoid false positives with small single-object files)
                    except json.JSONDecodeError:
                        is_jsonl = False
                    
                    if is_jsonl:
                        # JSONL format
                        for line_num, line in enumerate(f, 1):
                            line = line.strip()
                            if not line:
                                continue
                            try:
                                yield json.loads(line)
                            except json.JSONDecodeError as e:
                                logger.warning(f"JSONL parse error at line {line_num}: {e}")
                    else:
                        # Standard JSON object
                        data = json.load(f)
                        if isinstance(data, dict) and 'documents' in data:
                            yield from data['documents']
                        elif isinstance(data, list):
                            yield from data
                        else:
                            yield data
                else:
                    # Unknown format, try loading fully
                    data = json.load(f)
                    if isinstance(data, dict) and 'documents' in data:
                        yield from data['documents']
                    else:
                        yield data
            except Exception as e:
                logger.error(f"Error reading dataset: {e}")
                f.seek(0)
                # Last resort effort
                try:
                    data = json.load(f)
                    if isinstance(data, dict) and 'documents' in data:
                        yield from data['documents']
                    else:
                        yield data
                except Exception as final_e:
                    logger.error(f"Final fallback failed: {final_e}")
    
    def _iter_json_array(self, f) -> Iterator[Dict[str, Any]]:
        """Iteratively parse JSON array without loading fully into memory"""
        # Simple approach: use ijson if available, fallback to chunking
        try:
            import ijson
            for doc in ijson.items(f, 'item'):
                yield doc
        except ImportError:
            # Fallback: manual streaming (simplified)
            buffer = ""
            depth = 0
            in_string = False
            escape = False
            obj_start = -1
            
            for chunk in iter(lambda: f.read(self.chunk_size), ''):
                for i, char in enumerate(chunk):
                    if escape:
                        escape = False
                        continue
                    if char == '\\':
                        escape = True
                        continue
                    if char == '"' and not in_string:
                        in_string = True
                    elif char == '"' and in_string:
                        in_string = False
                    elif in_string:
                        continue
                    elif char == '{':
                        if depth == 0:
                            obj_start = len(buffer) + i
                        depth += 1
                    elif char == '}':
                        depth -= 1
                        if depth == 0 and obj_start >= 0:
                            obj_str = buffer[obj_start:len(buffer) + i + 1]
                            try:
                                yield json.loads(obj_str)
                            except json.JSONDecodeError:
                                pass
                            obj_start = -1
                
                buffer = chunk[-100:]  # Keep overlap for split objects
    
    async def iter_documents_async(self) -> AsyncIterator[Dict[str, Any]]:
        """Async version for non-blocking I/O"""
        if not AIOFILES_AVAILABLE:
            # Fallback to sync in executor
            loop = asyncio.get_event_loop()
            sync_iter = await loop.run_in_executor(None, lambda: list(self.iter_documents()))
            for doc in sync_iter:
                yield doc
            return
        
        import aiofiles
        
        open_fn = aiofiles.open
        mode = 'rt'
        
        if self.file_path.suffix == '.gz':
            # aiofiles doesn't support gzip directly, use executor
            loop = asyncio.get_event_loop()
            for doc in await loop.run_in_executor(None, lambda: list(self.iter_documents())):
                yield doc
            return
        
        async with open_fn(self.file_path, mode, encoding='utf-8') as f:
            async for line in f:
                line = line.strip()
                if not line or line in ('[', ']'):
                    continue
                try:
                    # Remove trailing commas
                    if line.endswith(','):
                        line = line[:-1]
                    yield json.loads(line)
                except json.JSONDecodeError:
                    continue


# ============================================================================
# TEXT PROCESSING PIPELINE
# ============================================================================

class TextProcessor:
    """Optimized text processing with caching and parallelization"""
    
    # Pre-compiled patterns
    _WORD_PATTERN = re.compile(r'\b[a-zA-Z]{2,}\b')  # Min 2 chars
    _SENTENCE_PATTERN = re.compile(r'(?<!\w\.\w.)(?<![A-Z][a-z]\.)(?<=\.|\?|!)\s')
    _EMAIL_PATTERN = re.compile(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b')
    _URL_PATTERN = re.compile(r'https?://\S+|www\.\S+')
    _WHITESPACE_PATTERN = re.compile(r'\s+')
    
    _ABBREVIATIONS = {
        'dr', 'mr', 'mrs', 'ms', 'prof', 'rev', 'sen', 'rep', 'gov',
        'lt', 'col', 'gen', 'capt', 'sgt', 'adm', 'maj', 'brig',
        'phd', 'md', 'dds', 'dvm', 'jr', 'sr', 'st', 'ave', 'blvd',
        'rd', 'ln', 'u.s', 'u.k', 'e.u', 'u.n', 'e.g', 'i.e',
        'etc', 'vs', 'fig', 'no', 'vol', 'p', 'pp', 'ch', 'sec', 'para', 'et', 'al'
    }
    
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self._init_nlp()
        self._cache: Dict[str, Any] = {}
        self._cache_hits = 0
        self._cache_misses = 0
    
    def _init_nlp(self) -> None:
        """Initialize NLP components"""
        self.stemmer = None
        self.lemmatizer = None
        self.stop_words: Set[str] = set()
        
        if NLTK_AVAILABLE and self.config.get('use_nltk', True):
            try:
                self.stemmer = PorterStemmer()
                self.lemmatizer = WordNetLemmatizer()
                self.stop_words = set(stopwords.words('english'))
            except Exception as e:
                logger.warning(f"NLTK initialization failed: {e}")
    
    def _get_cache_key(self, text: str, operation: str) -> str:
        """Generate cache key for text operation"""
        return f"{operation}:{hashlib.sha256(text[:1000].encode()).hexdigest()[:16]}"
    
    def extract_words(self, text: str, use_cache: bool = True) -> List[str]:
        """Extract words with optional caching"""
        if not text:
            return []
        
        cache_key = self._get_cache_key(text, 'words')
        if use_cache and cache_key in self._cache:
            self._cache_hits += 1
            return self._cache[cache_key]
        
        self._cache_misses += 1
        
        # Normalize
        text = text.lower()
        text = self._URL_PATTERN.sub(' ', text)
        text = self._EMAIL_PATTERN.sub(' ', text)
        
        # Fast punctuation removal using translate
        translator = str.maketrans('', '', '!"#$%&\'()*+,-./:;<=>?@[\\]^_`{|}~')
        text = text.translate(translator)
        
        # Extract words
        words = [w for w in text.split() if w.isalpha() and len(w) >= 2]
        
        if use_cache and len(text) < 10000:  # Only cache small texts
            self._cache[cache_key] = words
        
        return words
    
    def split_sentences(self, text: str) -> List[str]:
        """Intelligent sentence splitting"""
        if not text:
            return []
        
        # Use NLTK if available and requested
        if NLTK_AVAILABLE and self.config.get('use_nltk_sentences', True):
            try:
                return sent_tokenize(text)
            except Exception as e:
                logger.debug(f"NLTK tokenization failed: {e}")
        
        # Optimized regex approach
        # Protect abbreviations
        text_lower = text.lower()
        for abbr in self._ABBREVIATIONS:
            pattern = rf'\b{abbr}\.'
            text = re.sub(pattern, f'{abbr}_ABBR_', text, flags=re.IGNORECASE)
        
        # Protect ellipses
        text = re.sub(r'\.{3,}', '_ELLIPSIS_', text)
        
        # Split
        sentences = self._SENTENCE_PATTERN.split(text)
        
        # Restore
        sentences = [
            s.replace('_ABBR_', '.').replace('_ELLIPSIS_', '...').strip()
            for s in sentences if s.strip()
        ]
        
        return sentences
    
    def calculate_readability(self, text: str, word_count: int, sentence_count: int) -> Optional[float]:
        """Calculate Flesch Reading Ease with validation"""
        if word_count < 10 or sentence_count == 0:
            return None
        
        # Approximate syllable counting
        text_lower = text.lower()
        syllable_count = 0
        for word in text_lower.split():
            vowels = len(re.findall(r'[aeiouy]+', word))
            # Handle silent e
            if word.endswith('e') and vowels > 1:
                vowels -= 1
            syllable_count += max(1, vowels)
        
        # Flesch Reading Ease
        try:
            score = 206.835 - 1.015 * (word_count / sentence_count) - 84.6 * (syllable_count / word_count)
            return max(0.0, min(100.0, score))
        except (ZeroDivisionError, OverflowError):
            return None
    
    def detect_language(self, text: str) -> Optional[str]:
        """Simple language detection (placeholder for langdetect)"""
        # In production, use langdetect or fasttext
        # This is a simplified heuristic
        if not text:
            return None
        
        sample = text[:1000].lower()
        
        # Common English words check
        english_words = {'the', 'be', 'to', 'of', 'and', 'a', 'in', 'that', 'have', 'i'}
        words = set(sample.split())
        english_score = len(words & english_words) / len(english_words) if words else 0
        
        if english_score > 0.3:
            return 'en'
        
        return 'unknown'
    
    def get_cache_stats(self) -> Dict[str, int]:
        """Return cache statistics"""
        total = self._cache_hits + self._cache_misses
        return {
            'hits': self._cache_hits,
            'misses': self._cache_misses,
            'hit_rate': self._cache_hits / total if total > 0 else 0,
            'size': len(self._cache)
        }


# ============================================================================
# ANALYSIS ENGINE
# ============================================================================

class AnalysisEngine:
    """Core analysis logic with parallel processing support"""
    
    def __init__(self, config: Dict[str, Any], thresholds: ThresholdConfig):
        self.config = config
        self.thresholds = thresholds
        self.text_processor = TextProcessor(config)
        self._seen_checksums: Dict[str, str] = {}  # For deduplication
        self._duplicate_count = 0
    
    def analyze_document(self, doc: Dict[str, Any]) -> Optional[DocumentMetrics]:
        """
        Analyze single document with comprehensive error handling.
        Designed to be pickleable for multiprocessing.
        """
        start_time = time.perf_counter()
        
        # Validate
        is_valid, issues, sanitized = DocumentValidator.validate(doc)
        if not is_valid:
            logger.debug(f"Invalid document {doc.get('id', 'unknown')}: {issues}")
            return None
        
        doc_id = sanitized['id']
        source = sanitized.get('source', 'unknown')
        text = sanitized['text']
        
        # Checksum for deduplication
        checksum = SecureSerializer.compute_checksum(text)
        duplicate_of = None
        if checksum in self._seen_checksums:
            duplicate_of = self._seen_checksums[checksum]
            self._duplicate_count += 1
        else:
            self._seen_checksums[checksum] = doc_id
        
        # Text analysis
        words = self.text_processor.extract_words(text, use_cache=False)
        word_count = len(words)
        
        sentences = self.text_processor.split_sentences(text)
        sentence_count = len(sentences)
        
        vocab = set(words)
        vocab_size = len(vocab)
        unique_ratio = vocab_size / word_count if word_count > 0 else 0.0
        
        # Averages
        avg_word_len = sum(len(w) for w in words) / word_count if word_count else 0
        avg_sent_len = word_count / sentence_count if sentence_count else 0
        
        # Labels
        labels = sanitized.get('labels', {})
        dominant_band = None
        band_scores = {}
        if labels:
            try:
                dominant_band = max(labels.items(), key=lambda x: x[1])[0]
                band_scores = labels
            except (ValueError, TypeError):
                pass
        
        # Quality flags
        flags = []
        if word_count == 0:
            flags.append('empty')
        elif word_count < self.thresholds.short_doc_words:
            flags.append('too_short')
        elif word_count > self.thresholds.long_doc_words:
            flags.append('too_long')
        
        if unique_ratio < 0.1 and word_count > 20:
            flags.append('low_vocabulary_diversity')
        
        if duplicate_of:
            flags.append('duplicate')
        
        # Readability
        readability = None
        if self.config.get('analysis_level', AnalysisLevel.STANDARD) in (AnalysisLevel.DEEP, AnalysisLevel.FORENSIC):
            readability = self.text_processor.calculate_readability(text, word_count, sentence_count)
        
        # Language detection
        language = None
        if self.config.get('detect_language', False):
            language = self.text_processor.detect_language(text)
        
        processing_time = (time.perf_counter() - start_time) * 1000
        
        return DocumentMetrics(
            document_id=doc_id,
            source=source,
            word_count=word_count,
            sentence_count=sentence_count,
            vocab_size=vocab_size,
            unique_ratio=unique_ratio,
            avg_word_length=avg_word_len,
            avg_sentence_length=avg_sent_len,
            dominant_band=dominant_band,
            band_scores=band_scores,
            readability_score=readability,
            checksum=checksum,
            processing_time_ms=processing_time,
            language_detected=language,
            duplicate_of=duplicate_of,
            quality_flags=flags
        )
    
    def analyze_batch(self, documents: List[Dict[str, Any]]) -> List[DocumentMetrics]:
        """Process batch of documents (for parallel processing)"""
        results = []
        for doc in documents:
            try:
                metric = self.analyze_document(doc)
                if metric:
                    results.append(metric)
            except Exception as e:
                logger.error(f"Error analyzing document {doc.get('id', 'unknown')}: {e}")
        return results


# ============================================================================
# REPORT GENERATORS
# ============================================================================

class ReportGenerator(ABC):
    """Abstract base for report generators"""
    
    @abstractmethod
    def generate(self, metrics: DatasetMetrics, document_metrics: List[DocumentMetrics]) -> str:
        pass
    
    @abstractmethod
    def get_extension(self) -> str:
        pass


class ConsoleReportGenerator(ReportGenerator):
    """Rich console output with colors"""
    
    def generate(self, metrics: DatasetMetrics, document_metrics: List[DocumentMetrics]) -> str:
        lines = []
        m_any: Any = metrics
        
        # Color codes (can be disabled)
        colors = {
            'header': '\033[95m', 'blue': '\033[94m', 'green': '\033[92m',
            'yellow': '\033[93m', 'red': '\033[91m', 'bold': '\033[1m',
            'end': '\033[0m'
        }
        
        def c(color: str, text: str) -> str:
            return f"{colors.get(color, '')}{text}{colors['end']}"
        
        # Header
        lines.append(c('header', "=" * 80))
        lines.append(c('bold', "  DATASET QUALITY ANALYSIS REPORT v2.0"))
        lines.append(c('header', "=" * 80))
        lines.append(f"Generated: {m_any.analysis_timestamp.strftime('%Y-%m-%d %H:%M:%S UTC')}")
        
        # Priority with color
        priority_colors = {'critical': 'red', 'high': 'yellow', 'medium': 'yellow', 'low': 'green'}
        lines.append(f"Priority: {c(priority_colors.get(str(m_any.priority), ''), str(m_any.priority).upper())}")
        lines.append("")
        
        # Summary box
        lines.append(c('bold', "┌─ SUMMARY"))
        lines.append(f"│ Total Documents: {m_any.total_documents:,}")
        lines.append(f"│ Total Words: {m_any.total_words:,}")
        lines.append(f"│ Total Sentences: {m_any.total_sentences:,}")
        lines.append(f"│ Overall Quality: {float(m_any.quality_scores.get('overall_quality', 0)):.2f}/1.0")
        lines.append("")
        
        # Distributions
        lines.append(c('bold', "┌─ DISTRIBUTIONS"))
        
        lines.append("│ Sources:")
        source_items = list(m_any.source_distribution.items()) # type: ignore
        sorted_sources: Any = sorted(source_items, key=lambda x: x[1], reverse=True)
        for src, cnt in sorted_sources[:5]: # type: ignore
            pct = (cnt / m_any.total_documents * 100) if m_any.total_documents else 0
            lines.append(f"│   • {src}: {cnt:,} ({pct:.1f}%)")
        
        if len(m_any.source_distribution) > 5:
            lines.append(f"│   ... and {len(m_any.source_distribution) - 5} more")
        
        lines.append("")
        
        # Anomalies
        lines.append(c('bold', "┌─ ANOMALIES"))
        anomalies = [
            ("Empty", len(m_any.empty_documents)),
            ("Short", len(m_any.short_documents)),
            ("Long", len(m_any.long_documents)),
            ("Duplicates", len(m_any.duplicates)),
        ]
        for name, count in anomalies:
            color = 'red' if count > 0 else 'green'
            lines.append(f"│ {name}: {c(color, str(count))}")
        
        lines.append("")
        
        # Recommendations
        lines.append(c('bold', "┌─ RECOMMENDATIONS"))
        recs = getattr(m_any, 'recommendations', [])
        for i, rec in enumerate(recs, 1):
            prefix = c('yellow', "⚠") if "insufficient" in rec or "critical" in rec else c('blue', "ℹ")
            lines.append(f"│ {prefix} {rec}")
        
        lines.append("")
        lines.append(c('header', "=" * 80))
        
        return "\n".join(lines)
    
    def get_extension(self) -> str:
        return "txt"


class JSONReportGenerator(ReportGenerator):
    """JSON/JSONL output"""
    
    def __init__(self, compact: bool = False):
        self.compact = compact
    
    def generate(self, metrics: DatasetMetrics, document_metrics: List[DocumentMetrics]) -> str:
        data = {
            'metadata': {
                'version': metrics.analyzer_version,
                'timestamp': metrics.analysis_timestamp.isoformat(),
                'priority': metrics.priority
            },
            'summary': {
                'total_documents': metrics.total_documents,
                'quality_score': metrics.quality_scores.get('overall_quality', 0)
            },
            'metrics': {
                'dataset': {
                    'total_words': metrics.total_words,
                    'total_sentences': metrics.total_sentences,
                    'source_distribution': metrics.source_distribution,
                    'word_count_stats': metrics.word_count_stats,
                },
                'anomalies': {
                    'empty_count': len(metrics.empty_documents),
                    'short_count': len(metrics.short_documents),
                    'long_count': len(metrics.long_documents),
                    'duplicate_count': len(metrics.duplicates)
                }
            },
            'recommendations': metrics.recommendations
        }
        
        if ORJSON_AVAILABLE:
            option = orjson.OPT_INDENT_2 if not self.compact else 0
            return orjson.dumps(data, option=option).decode()
        else:
            indent = None if self.compact else 2
            return json.dumps(data, indent=indent, default=str)
    
    def get_extension(self) -> str:
        return "json"


class HTMLReportGenerator(ReportGenerator):
    """Interactive HTML report with charts"""
    
    def generate(self, metrics: DatasetMetrics, document_metrics: List[DocumentMetrics]) -> str:
        # Generate interactive HTML with embedded Chart.js
        m = metrics
        
        # Prepare chart data
        source_labels: list[str] = list(m.source_distribution.keys())[:10] # type: ignore
        source_data: List[int] = [int(m.source_distribution[k]) for k in source_labels]
        
        html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Dataset Quality Report</title>
    <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
    <style>
        :root {{
            --bg-primary: #0f172a;
            --bg-secondary: #1e293b;
            --text-primary: #f8fafc;
            --text-secondary: #94a3b8;
            --accent: #3b82f6;
            --danger: #ef4444;
            --warning: #f59e0b;
            --success: #10b981;
        }}
        
        * {{
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }}
        
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            background: var(--bg-primary);
            color: var(--text-primary);
            line-height: 1.6;
        }}
        
        .container {{
            max-width: 1200px;
            margin: 0 auto;
            padding: 2rem;
        }}
        
        .header {{
            background: linear-gradient(135deg, var(--bg-secondary) 0%, var(--bg-primary) 100%);
            border: 1px solid rgba(255,255,255,0.1);
            border-radius: 12px;
            padding: 2rem;
            margin-bottom: 2rem;
            position: relative;
            overflow: hidden;
        }}
        
        .header::before {{
            content: '';
            position: absolute;
            top: 0;
            left: 0;
            right: 0;
            height: 4px;
            background: linear-gradient(90deg, var(--accent), var(--success));
        }}
        
        .priority-badge {{
            display: inline-block;
            padding: 0.25rem 0.75rem;
            border-radius: 9999px;
            font-size: 0.875rem;
            font-weight: 600;
            text-transform: uppercase;
            margin-top: 0.5rem;
        }}
        
        .priority-critical {{ background: var(--danger); color: white; }}
        .priority-high {{ background: var(--warning); color: black; }}
        .priority-medium {{ background: #fbbf24; color: black; }}
        .priority-low {{ background: var(--success); color: white; }}
        
        .grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
            gap: 1.5rem;
            margin-bottom: 2rem;
        }}
        
        .card {{
            background: var(--bg-secondary);
            border: 1px solid rgba(255,255,255,0.05);
            border-radius: 8px;
            padding: 1.5rem;
            transition: transform 0.2s;
        }}
        
        .card:hover {{
            transform: translateY(-2px);
            border-color: rgba(255,255,255,0.1);
        }}
        
        .metric-value {{
            font-size: 2rem;
            font-weight: 700;
            color: var(--accent);
            margin: 0.5rem 0;
        }}
        
        .metric-label {{
            color: var(--text-secondary);
            font-size: 0.875rem;
            text-transform: uppercase;
            letter-spacing: 0.05em;
        }}
        
        .chart-container {{
            background: var(--bg-secondary);
            border-radius: 8px;
            padding: 1.5rem;
            margin-bottom: 1.5rem;
            height: 400px;
            position: relative;
        }}
        
        .recommendations {{
            background: var(--bg-secondary);
            border-radius: 8px;
            padding: 1.5rem;
        }}
        
        .recommendation {{
            padding: 1rem;
            margin-bottom: 0.5rem;
            background: rgba(59, 130, 246, 0.1);
            border-left: 4px solid var(--accent);
            border-radius: 0 4px 4px 0;
        }}
        
        .recommendation.warning {{
            background: rgba(245, 158, 11, 0.1);
            border-left-color: var(--warning);
        }}
        
        .recommendation.critical {{
            background: rgba(239, 68, 68, 0.1);
            border-left-color: var(--danger);
        }}
        
        @media (max-width: 768px) {{
            .container {{ padding: 1rem; }}
            .grid {{ grid-template-columns: 1fr; }}
        }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>Dataset Quality Analysis Report</h1>
            <p style="color: var(--text-secondary); margin-top: 0.5rem;">
                Generated: {m.analysis_timestamp.strftime('%Y-%m-%d %H:%M:%S UTC')}
            </p>
            <span class="priority-badge priority-{m.priority}">{m.priority.upper()} PRIORITY</span>
        </div>
        
        <div class="grid">
            <div class="card">
                <div class="metric-label">Total Documents</div>
                <div class="metric-value">{m.total_documents:,}</div>
            </div>
            <div class="card">
                <div class="metric-label">Total Words</div>
                <div class="metric-value">{m.total_words:,}</div>
            </div>
            <div class="card">
                <div class="metric-label">Quality Score</div>
                <div class="metric-value">{m.quality_scores.get('overall_quality', 0):.2f}</div>
            </div>
            <div class="card">
                <div class="metric-label">Unique Sources</div>
                <div class="metric-value">{len(m.source_distribution)}</div>
            </div>
        </div>
        
        <div class="grid">
            <div class="chart-container">
                <canvas id="sourceChart"></canvas>
            </div>
            <div class="chart-container">
                <canvas id="lengthChart"></canvas>
            </div>
        </div>
        
        <div class="recommendations">
            <h2 style="margin-bottom: 1rem;">Recommendations</h2>
            {"".join(f'<div class="recommendation {"critical" if "critical" in r.lower() or "empty" in r.lower() else "warning" if "insufficient" in r.lower() else ""}">{r}</div>' for r in m.recommendations)}
        </div>
    </div>
    
    <script>
        // Source Distribution Chart
        new Chart(document.getElementById('sourceChart'), {{
            type: 'doughnut',
            data: {{
                labels: {json.dumps(source_labels)},
                datasets: [{{
                    data: {json.dumps(source_data)},
                    backgroundColor: [
                        '#3b82f6', '#10b981', '#f59e0b', '#ef4444', 
                        '#8b5cf6', '#ec4899', '#06b6d4', '#84cc16'
                    ]
                }}]
            }},
            options: {{
                responsive: true,
                maintainAspectRatio: false,
                plugins: {{
                    title: {{
                        display: true,
                        text: 'Source Distribution',
                        color: '#f8fafc'
                    }},
                    legend: {{
                        position: 'right',
                        labels: {{ color: '#94a3b8' }}
                    }}
                }}
            }}
        }});
        
        // Document Length Distribution
        new Chart(document.getElementById('lengthChart'), {{
            type: 'bar',
            data: {{
                labels: {json.dumps(list(m.word_count_distribution.keys()))},
                datasets: [{{
                    label: 'Documents',
                    data: {json.dumps(list(m.word_count_distribution.values()))},
                    backgroundColor: '#3b82f6'
                }}]
            }},
            options: {{
                responsive: true,
                maintainAspectRatio: false,
                plugins: {{
                    title: {{
                        display: true,
                        text: 'Document Length Distribution',
                        color: '#f8fafc'
                    }},
                    legend: {{ display: false }}
                }},
                scales: {{
                    y: {{
                        beginAtZero: true,
                        ticks: {{ color: '#94a3b8' }},
                        grid: {{ color: 'rgba(255,255,255,0.05)' }}
                    }},
                    x: {{
                        ticks: {{ color: '#94a3b8' }},
                        grid: {{ display: false }}
                    }}
                }}
            }}
        }});
    </script>
</body>
</html>"""
        return html
    
    def get_extension(self) -> str:
        return "html"


class JUnitReportGenerator(ReportGenerator):
    """JUnit XML for CI/CD integration"""
    
    def generate(self, metrics: DatasetMetrics, document_metrics: List[DocumentMetrics]) -> str:
        total = metrics.total_documents
        failures = len(metrics.empty_documents) + len(metrics.short_documents)
        
        xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<testsuites>
    <testsuite name="DatasetQuality" tests="{total}" failures="{failures}" timestamp="{metrics.analysis_timestamp.isoformat()}">
        <testcase name="overall_quality" classname="DatasetAnalyzer">
            <failure message="Quality score below threshold" type="QualityError">
                Overall quality score: {metrics.quality_scores.get('overall_quality', 0):.2f}
                Priority: {metrics.priority}
            </failure>
        </testcase>
        {"".join(f'<testcase name="document_{doc["id"]}" classname="Anomaly"><failure message="{doc.get("quality_flags", ["unknown"])[0]}" /></testcase>' for doc in metrics.empty_documents[:10])}
    </testsuite>
</testsuites>"""
        return xml
    
    def get_extension(self) -> str:
        return "xml"


# ============================================================================
# MAIN ANALYZER CLASS
# ============================================================================

class DatasetAnalyzer:
    """
    Production-grade dataset quality analyzer with streaming, async, 
    parallel processing, and comprehensive reporting.
    """
    
    def __init__(
        self,
        config: Optional[Dict[str, Any]] = None,
        thresholds: Optional[ThresholdConfig] = None
    ):
        self.config = config or {}
        self.thresholds = thresholds or ThresholdConfig()
        self.metrics: Optional[DatasetMetrics] = None
        self.document_metrics: List[DocumentMetrics] = []
        self._progress_callbacks: List[Callable[[int, int], None]] = []
        
        # Performance tracking
        self._timing: Dict[str, float] = defaultdict(float)
        self._processed_count = 0
        
        logger.info(f"DatasetAnalyzer initialized (workers={self.thresholds.max_workers})")
    
    def on_progress(self, callback: Callable[[int, int], None]) -> None:
        """Register progress callback (current, total)"""
        self._progress_callbacks.append(callback)
    
    def _notify_progress(self, current: int, total: int) -> None:
        for cb in self._progress_callbacks:
            try:
                cb(current, total)
            except Exception as e:
                logger.error(f"Progress callback error: {e}")
    
    @contextmanager
    def _timer(self, operation: str):
        start = time.perf_counter()
        try:
            yield
        finally:
            dt: Dict[str, float] = self._timing  # type: ignore
            dt[operation] = float(dt.get(operation, 0.0) + (time.perf_counter() - start))
    
    def analyze(
        self,
        file_path: Union[str, Path],
        max_docs: Optional[int] = None,
        use_parallel: bool = True
    ) -> DatasetMetrics:
        """
        Analyze dataset with automatic streaming for large files.
        
        Args:
            file_path: Path to dataset file
            max_docs: Maximum documents to analyze
            use_parallel: Use multiprocessing for CPU-bound tasks
        """
        file_path = Path(file_path)
        logger.info(f"Starting analysis of {file_path}")
        
        # Reset state
        self.document_metrics = []
        self.metrics = None
        self._timing.clear()
        self._processed_count = 0
        
        # Determine if streaming needed
        file_size_mb = file_path.stat().st_size / (1024 * 1024)
        use_streaming = file_size_mb > self.thresholds.use_streaming_threshold_mb
        
        if use_streaming:
            logger.info(f"Using streaming mode for {file_size_mb:.1f}MB file")
            metrics_result = self._analyze_streaming(file_path, max_docs, use_parallel)
            return metrics_result
        else:
            return self._analyze_batch(file_path, max_docs, use_parallel)
    
    def _analyze_batch(
        self,
        file_path: Path,
        max_docs: Optional[int],
        use_parallel: bool
    ) -> DatasetMetrics:
        """In-memory batch processing for smaller files"""
        
        with self._timer("load"):
            reader = StreamingJSONReader(file_path)
            documents = list(reader.iter_documents())
        
        if max_docs:
            documents = documents[:max_docs]
        
        total = len(documents)
        logger.info(f"Loaded {total} documents")
        
        # Process
        if use_parallel and total > 1000 and self.thresholds.max_workers > 1:
            self.document_metrics = self._process_parallel(documents)
        else:
            self.document_metrics = self._process_sequential(documents)
        
        return self._compute_metrics()
    
    def _analyze_streaming(
        self,
        file_path: Path,
        max_docs: Optional[int],
        use_parallel: bool
    ) -> DatasetMetrics:
        """Streaming processing for large files"""
        
        reader = StreamingJSONReader(file_path)
        engine = AnalysisEngine(self.config, self.thresholds)
        
        batch: List[Dict[str, Any]] = []
        batch_size = self.thresholds.chunk_size
        
        for i, doc in enumerate(reader.iter_documents()):
            if max_docs is not None and i >= int(max_docs):
                break
            
            batch.append(doc)
            
            if len(batch) >= batch_size:
                # Process batch
                if use_parallel and self.thresholds.max_workers > 1:
                    metrics = self._process_parallel_batch(batch, engine)
                else:
                    metrics = [engine.analyze_document(d) for d in batch]
                
                metrics_list: List[DocumentMetrics] = [m for m in metrics if m]
                self.document_metrics.extend(metrics_list)
                self._processed_count += len(batch)
                self._notify_progress(self._processed_count, i + 1)
                
                # Clear batch and engine state to manage memory
                batch = []
                
                if i % 10000 == 0:
                    logger.info(f"Processed {i} documents...")
        
        # Process remaining
        if batch:
            metrics = [engine.analyze_document(d) for d in batch]
            self.document_metrics.extend([m for m in metrics if m])
        
        return self._compute_metrics()
    
    def _process_parallel(self, documents: List[Dict[str, Any]]) -> List[DocumentMetrics]:
        """Process documents in parallel using process pool"""
        chunk_size = max(1, len(documents) // self.thresholds.max_workers)
        chunks = [
            documents[i:i + chunk_size] 
            for i in range(0, len(documents), chunk_size)
        ]
        
        results = []
        with ProcessPoolExecutor(max_workers=self.thresholds.max_workers) as executor:
            futures = [
                executor.submit(self._process_chunk, chunk, self.config, self.thresholds)
                for chunk in chunks
            ]
            
            for future in futures:
                try:
                    results.extend(future.result())
                except Exception as e:
                    logger.error(f"Chunk processing failed: {e}")
        
        return results
    
    @staticmethod
    def _process_chunk(
        documents: List[Dict[str, Any]],
        config: Dict[str, Any],
        thresholds: ThresholdConfig
    ) -> List[DocumentMetrics]:
        """Static method for pickle compatibility in multiprocessing"""
        engine = AnalysisEngine(config, thresholds)
        return engine.analyze_batch(documents)
    
    def _process_parallel_batch(
        self,
        batch: List[Dict[str, Any]],
        engine: AnalysisEngine
    ) -> List[DocumentMetrics]:
        """Process a single batch in parallel (thread-based for shared memory)"""
        with ThreadPoolExecutor(max_workers=4) as executor:
            futures = [executor.submit(engine.analyze_document, doc) for doc in batch]
            results = []
            for future in futures:
                try:
                    result = future.result()
                    if result:
                        results.append(result)
                except Exception as e:
                    logger.error(f"Document analysis failed: {e}")
        return results
    
    def _process_sequential(
        self,
        documents: List[Dict[str, Any]]
    ) -> List[DocumentMetrics]:
        """Sequential processing with progress tracking"""
        engine = AnalysisEngine(self.config, self.thresholds)
        results = []
        
        for i, doc in enumerate(documents):
            metric = engine.analyze_document(doc)
            if metric:
                results.append(metric)
            
            if (i + 1) % 1000 == 0:
                self._notify_progress(i + 1, len(documents))
        
        return results
    
    def _compute_metrics(self) -> DatasetMetrics:
        """Compute aggregate metrics from document metrics"""
        if not self.document_metrics:
            return self._create_empty_metrics()
        
        m = self.document_metrics
        
        # Extract values
        word_counts = [d.word_count for d in m]
        sent_counts = [d.sentence_count for d in m]
        vocab_sizes = [d.vocab_size for d in m]
        unique_ratios = [d.unique_ratio for d in m]
        
        # Distributions
        source_dist = Counter(d.source for d in m)
        band_dist = Counter(d.dominant_band for d in m if d.dominant_band)
        
        # Word count categories
        wc_dist: Dict[str, int] = {}
        for wc in word_counts:
            if wc == 0:
                wc_dist['empty'] = wc_dist.get('empty', 0) + 1
            elif wc < 100:
                wc_dist['very_short'] = wc_dist.get('very_short', 0) + 1
            elif wc < 500:
                wc_dist['short'] = wc_dist.get('short', 0) + 1
            elif wc < 2000:
                wc_dist['medium'] = wc_dist.get('medium', 0) + 1
            elif wc < 10000:
                wc_dist['long'] = wc_dist.get('long', 0) + 1
            else:
                wc_dist['very_long'] = wc_dist.get('very_long', 0) + 1
        
        # Anomalies
        short_docs = [
            {'id': d.document_id, 'source': d.source, 'word_count': d.word_count}
            for d in m if d.word_count < self.thresholds.short_doc_words and d.word_count > 0
        ]
        long_docs = [
            {'id': d.document_id, 'source': d.source, 'word_count': d.word_count}
            for d in m if d.word_count > self.thresholds.long_doc_words
        ]
        empty_docs = [
            {'id': d.document_id, 'source': d.source}
            for d in m if d.word_count == 0
        ]
        low_vocab_docs = [
            {'id': d.document_id, 'source': d.source, 'ratio': d.unique_ratio}
            for d in m if d.unique_ratio < 0.1 and d.word_count > 20
        ]
        duplicates = [
            {'id': d.document_id, 'duplicate_of': d.duplicate_of}
            for d in m if d.duplicate_of
        ]
        
        # Statistics
        def calc_stats(values: List[Any]) -> Dict[str, float]:
            if not values:
                return {'mean': 0.0, 'median': 0.0, 'std': 0.0, 'min': 0.0, 'max': 0.0, 'count': 0}
            
            nums = [float(v) for v in values]
            if NUMPY_AVAILABLE and len(nums) > 10:
                arr = np.array(nums)
                return {
                    'mean': float(np.mean(arr)),
                    'median': float(np.median(arr)),
                    'std': float(np.std(arr)),
                    'min': float(np.min(arr)),
                    'max': float(np.max(arr)),
                    'count': len(nums)
                }
            else:
                import statistics
                return {
                    'mean': statistics.mean(nums),
                    'median': statistics.median(nums),
                    'std': statistics.stdev(nums) if len(nums) > 1 else 0.0,
                    'min': min(nums),
                    'max': max(nums),
                    'count': len(nums)
                }
        
        # Quality scores
        quality_scores = self._calculate_quality_scores(m, source_dist)
        
        # Recommendations
        recommendations = self._generate_recommendations(
            len(m), short_docs, long_docs, empty_docs, duplicates, band_dist, quality_scores
        )
        
        # Priority
        priority = self._determine_priority(empty_docs, duplicates, quality_scores, short_docs, len(m))
        
        self.metrics = DatasetMetrics(
            total_documents=len(m),
            total_words=sum(word_counts),
            total_sentences=sum(sent_counts),
            total_unique_words=sum(vocab_sizes),
            source_distribution=dict(source_dist),
            band_distribution=dict(band_dist),
            word_count_distribution=dict(wc_dist),
            word_count_stats=calc_stats(word_counts),
            sentence_count_stats=calc_stats(sent_counts),
            vocab_stats=calc_stats([float(v) for v in vocab_sizes]),
            ttr_stats=calc_stats(unique_ratios),
            short_documents=[short_docs[i] for i in range(min(100, len(short_docs)))],
            long_documents=[long_docs[i] for i in range(min(100, len(long_docs)))],
            empty_documents=[empty_docs[i] for i in range(min(100, len(empty_docs)))],
            low_vocab_documents=[low_vocab_docs[i] for i in range(min(100, len(low_vocab_docs)))],
            duplicates=[duplicates[i] for i in range(min(100, len(duplicates)))],
            quality_scores=quality_scores,
            processing_summary={
                'total_time_sec': self._timing.get('total', 0),
                'documents_per_sec': len(m) / self._timing.get('total', 1),
                'parallel_used': self.thresholds.max_workers > 1
            },
            recommendations=recommendations,
            priority=priority
        )
        
        return self.metrics
    
    def _calculate_quality_scores(
        self,
        metrics: List[DocumentMetrics],
        source_dist: Counter
    ) -> Dict[str, float]:
        """Calculate comprehensive quality scores"""
        total = len(metrics)
        if total == 0:
            return {}
        
        scores = {}
        
        # Completeness
        valid = sum(1 for m in metrics if m.word_count > 0)
        scores['completeness'] = valid / total
        
        # Source balance (entropy-based)
        if source_dist:
            probs = [c / total for c in source_dist.values()]
            entropy = -sum(p * (p > 0 and __import__('math').log(p) or 0) for p in probs)
            max_entropy = __import__('math').log(len(source_dist))
            scores['source_balance'] = entropy / max_entropy if max_entropy > 0 else 1.0
        
        # Vocabulary richness
        scores['vocabulary_richness'] = sum(m.unique_ratio for m in metrics) / total
        
        # Length consistency (inverse CV)
        word_counts = [m.word_count for m in metrics]
        if word_counts:
            mean_wc = sum(word_counts) / len(word_counts)
            if mean_wc > 0:
                variance = sum((x - mean_wc) ** 2 for x in word_counts) / len(word_counts)
                cv = (variance ** 0.5) / mean_wc
                scores['length_consistency'] = 1.0 / (1.0 + cv)
        
        # Duplicate ratio (penalty)
        dup_count = sum(1 for m in metrics if m.duplicate_of)
        scores['uniqueness'] = 1.0 - (dup_count / total)
        
        # Overall weighted
        weights = {
            'completeness': 0.25,
            'vocabulary_richness': 0.20,
            'length_consistency': 0.20,
            'source_balance': 0.20,
            'uniqueness': 0.15
        }
        scores['overall_quality'] = sum(
            scores.get(k, 0) * w for k, w in weights.items()
        )
        
        return scores
    
    def _generate_recommendations(
        self,
        total: int,
        short_docs: List[Dict],
        long_docs: List[Dict],
        empty_docs: List[Dict],
        duplicates: List[Dict],
        band_dist: Counter,
        scores: Dict[str, float]
    ) -> List[str]:
        """Generate actionable recommendations"""
        recs = []
        
        # Critical issues
        if empty_docs:
            recs.append(f"CRITICAL: Found {len(empty_docs)} empty documents requiring immediate removal")
        
        if duplicates:
            dup_rate = len(duplicates) / total
            if dup_rate > 0.1:
                recs.append(f"CRITICAL: High duplication rate ({dup_rate:.1%}). Implement deduplication pipeline.")
        
        # Size issues
        if total < self.thresholds.min_docs_for_training:
            recs.append(f"Insufficient dataset size: {total:,} docs (recommended: {self.thresholds.min_docs_for_training:,})")
        
        if len(short_docs) / total > self.thresholds.short_doc_percent_threshold:
            recs.append(f"High proportion of short documents: {len(short_docs)/total:.1%}")
        
        if long_docs:
            recs.append(f"Found {len(long_docs)} oversized documents. Consider chunking strategy.")
        
        # Quality scores
        if scores.get('overall_quality', 0) < 0.5:
            recs.append(f"Low overall quality score ({scores['overall_quality']:.2f}). Review data collection pipeline.")
        
        if scores.get('uniqueness', 1.0) < 0.9:
            recs.append("Significant duplication detected. Review data sources for overlaps.")
        
        # Balance
        if band_dist:
            total_labeled = sum(band_dist.values())
            if total_labeled > 0:
                for band, target in self.thresholds.band_targets.items():
                    actual = band_dist.get(band, 0) / total_labeled # type: ignore
                    if actual < target * 0.5:
                        recs.append(f"Underrepresented category '{band}': {actual:.1%} vs target {target:.0%}")
        
        if not recs:
            recs.append(f"Dataset quality is good (score: {scores.get('overall_quality', 0):.2f}/1.0)")
        
        return recs
    
    def _determine_priority(
        self,
        empty_docs: List[Dict],
        duplicates: List[Dict],
        scores: Dict[str, float],
        short_docs: List[Dict],
        total: int
    ) -> Literal["critical", "high", "medium", "low"]:
        """Determine analysis priority level"""
        if empty_docs or len(duplicates) > total * 0.2 or scores.get('overall_quality', 1) < 0.3:
            return "critical"
        if scores.get('overall_quality', 1) < 0.6 or len(short_docs) > total * 0.2:
            return "high"
        if scores.get('overall_quality', 1) < 0.8:
            return "medium"
        return "low"
    
    def _create_empty_metrics(self) -> DatasetMetrics:
        """Create empty metrics structure"""
        return DatasetMetrics(
            total_documents=0,
            total_words=0,
            total_sentences=0,
            total_unique_words=0,
            source_distribution={},
            band_distribution={},
            word_count_distribution={},
            word_count_stats={},
            sentence_count_stats={},
            vocab_stats={},
            ttr_stats={},
            short_documents=[],
            long_documents=[],
            empty_documents=[],
            low_vocab_documents=[],
            duplicates=[],
            quality_scores={},
            processing_summary={},
            recommendations=["No documents analyzed"],
            priority="critical"
        )
    
    def generate_report(
        self,
        output_format: OutputFormat = OutputFormat.CONSOLE,
        output_path: Optional[Path] = None
    ) -> str:
        """Generate report using appropriate generator"""
        if self.metrics is None:
            raise ValueError("No analysis results. Run analyze() first.")
        
        generators = {
            OutputFormat.CONSOLE: ConsoleReportGenerator(),
            OutputFormat.JSON: JSONReportGenerator(),
            OutputFormat.HTML: HTMLReportGenerator(),
            OutputFormat.MARKDOWN: ConsoleReportGenerator(),  # Simplified
            OutputFormat.JUNIT: JUnitReportGenerator(),
        }
        
        generator = generators.get(output_format, ConsoleReportGenerator())
        report = generator.generate(self.metrics, self.document_metrics)
        
        if output_path:
            output_path = Path(output_path)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            
            # Use secure atomic write
            SecureSerializer.safe_json_dump(
                json.loads(report) if output_format == OutputFormat.JSON else report,
                output_path
            )
            logger.info(f"Report saved: {output_path}")
        
        return report
    
    def export_document_metrics(self, output_path: Path) -> None:
        """Export individual document metrics for detailed analysis"""
        if not self.document_metrics:
            raise ValueError("No metrics to export")
        
        data = [m.to_dict() for m in self.document_metrics]
        
        if output_path.suffix == '.jsonl':
            with open(output_path, 'w') as f:
                for item in data:
                    f.write(json.dumps(item) + '\n')
        else:
            SecureSerializer.safe_json_dump(data, output_path)
        
        logger.info(f"Exported {len(data)} document metrics to {output_path}")
    
    def get_summary(self) -> Dict[str, Any]:
        """Get quick summary without full report generation"""
        if not self.metrics:
            return {"status": "not_analyzed"}
        
        return {
            "total_documents": self.metrics.total_documents,
            "quality_score": self.metrics.quality_scores.get('overall_quality', 0),
            "priority": self.metrics.priority,
            "issues_found": len(self.metrics.empty_documents) + len(self.metrics.duplicates),
            "recommendations_count": len(self.metrics.recommendations)
        }


# ============================================================================
# CLI INTERFACE
# ============================================================================

def main():
    """CLI entry point"""
    import argparse
    
    parser = argparse.ArgumentParser(description="Dataset Quality Analyzer")
    parser.add_argument("input", help="Input dataset file")
    parser.add_argument("-o", "--output", help="Output directory", default="reports")
    parser.add_argument("-f", "--format", choices=[f.value for f in OutputFormat], 
                       default="console", help="Output format")
    parser.add_argument("-m", "--max-docs", type=int, help="Maximum documents to analyze")
    parser.add_argument("-j", "--jobs", type=int, default=os.cpu_count(), help="Parallel workers")
    parser.add_argument("--streaming", action="store_true", help="Force streaming mode")
    parser.add_argument("--no-parallel", action="store_true", help="Disable parallel processing")
    
    args = parser.parse_args()
    
    # Configuration
    config = {
        'use_nltk': True,
        'detect_language': False,
        'analysis_level': AnalysisLevel.STANDARD
    }
    
    thresholds = ThresholdConfig(max_workers=args.jobs)
    
    if args.streaming:
        thresholds = ThresholdConfig(
            max_workers=args.jobs,
            use_streaming_threshold_mb=0  # Force streaming
        )
    
    # Analyze
    analyzer = DatasetAnalyzer(config, thresholds)
    
    # Progress bar
    def progress(current, total):
        if total > 0:
            pct = (current / total) * 100
            print(f"\rProgress: {pct:.1f}% ({current:,}/{total:,})", end='', flush=True)
    
    analyzer.on_progress(progress)
    
    try:
        start = time.time()
        metrics = analyzer.analyze(
            args.input,
            max_docs=int(args.max_docs) if args.max_docs is not None else None, # type: ignore
            use_parallel=not args.no_parallel
        )
        elapsed = time.time() - start
        
        print(f"\n\nAnalysis complete in {elapsed:.2f}s")
        print(f"Priority: {metrics.priority.upper()}")
        print(f"Quality Score: {metrics.quality_scores.get('overall_quality', 0):.2f}/1.0")
        
        # Generate reports
        output_dir = Path(args.output)
        output_dir.mkdir(exist_ok=True)
        
        # Console output
        if args.format == "console":
            report = analyzer.generate_report(OutputFormat.CONSOLE)
            print("\n" + report)
        else:
            # File output
            format_enum = OutputFormat(args.format)
            ext = {
                OutputFormat.JSON: "json",
                OutputFormat.HTML: "html",
                OutputFormat.MARKDOWN: "md",
                OutputFormat.JUNIT: "xml"
            }.get(format_enum, "txt")
            
            output_path = output_dir / f"report.{ext}"
            analyzer.generate_report(format_enum, output_path)
            print(f"Report saved to: {output_path}")
        
        # Always save JSON summary
        summary_path = output_dir / "summary.json"
        SecureSerializer.safe_json_dump(analyzer.get_summary(), summary_path)
        
        # Export detailed metrics if high priority
        if metrics.priority in ("critical", "high"):
            details_path = output_dir / "document_metrics.jsonl"
            analyzer.export_document_metrics(details_path)
            print(f"Detailed metrics exported to: {details_path}")
        
        # Exit code for CI/CD
        if metrics.priority == "critical":
            sys.exit(2)
        elif metrics.priority == "high":
            sys.exit(1)
        sys.exit(0)
        
    except Exception as e:
        logger.error(f"Analysis failed: {e}", exc_info=True)
        sys.exit(3)


if __name__ == "__main__":
    main()