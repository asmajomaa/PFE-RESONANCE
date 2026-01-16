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
        """Estimate difficulty based on text and labels."""
        # Base difficulty from labels
        base_weights = {
            EducationalBand.FUNDAMENTAL: 2.0,
            EducationalBand.PROCEDURAL: 4.0,
            EducationalBand.ANALYTICAL: 7.0,
            EducationalBand.APPLICATIVE: 6.0,
            EducationalBand.CREATIVE: 9.0
        }
        
        base_score = (
            labels.fundamental * base_weights[EducationalBand.FUNDAMENTAL] +
            labels.procedural * base_weights[EducationalBand.PROCEDURAL] +
            labels.analytical * base_weights[EducationalBand.ANALYTICAL] +
            labels.applicative * base_weights[EducationalBand.APPLICATIVE] +
            labels.creative * base_weights[EducationalBand.CREATIVE]
        )
        
        # Adjust based on text complexity
        words = text.split()
        sentences = re.split(r'[.!?]+', text)
        sentences = [s.strip() for s in sentences if s.strip()]
        
        avg_sentence_len = len(words) / len(sentences) if sentences else 0
        avg_word_len = sum(len(w) for w in words) / len(words) if words else 0
        
        # Complexity adjustments
        if avg_sentence_len > 25:
            base_score += 1.5
        elif avg_sentence_len < 10:
            base_score -= 0.5
        
        if avg_word_len > 7:
            base_score += 0.5
        
        # Academic vocabulary check
        academic_words = {
            'analyze', 'approach', 'area', 'assess', 'assume', 'authority',
            'available', 'benefit', 'concept', 'consist', 'constitute',
            'context', 'contract', 'create', 'data', 'define', 'derive',
            'distribute', 'economy', 'environment', 'establish', 'estimate',
            'evidence', 'export', 'factor', 'finance', 'formula', 'function',
            'identify', 'income', 'indicate', 'individual', 'interpret',
            'involve', 'issue', 'labour', 'legal', 'legislate', 'major',
            'method', 'occur', 'percent', 'period', 'policy', 'principle',
            'proceed', 'process', 'require', 'research', 'respond', 'role',
            'section', 'sector', 'significant', 'similar', 'source', 'specific',
            'structure', 'theory', 'vary'
        }
        
        academic_count = sum(1 for w in words if w.lower() in academic_words)
        academic_ratio = academic_count / len(words) if words else 0
        
        if academic_ratio > 0.1:
            base_score += 1.0
        
        # Clamp to 1-10 range
        return max(1.0, min(10.0, base_score))


class DatasetConfig(BaseSettings):
    """Configuration for dataset downloading."""
    
    # General settings
    output_path: str = Field("public_dataset.json", description="Output JSON file path")
    max_documents: int = Field(500, ge=1, le=10000, description="Maximum total documents")
    shuffle_documents: bool = Field(True, description="Shuffle documents before saving")
    
    # Source configurations
    enable_arxiv: bool = Field(True, description="Enable arXiv downloads")
    enable_wikipedia: bool = Field(True, description="Enable Wikipedia downloads")
    enable_wikibooks: bool = Field(True, description="Enable Wikibooks downloads")
    enable_simple_wikipedia: bool = Field(True, description="Enable Simple Wikipedia downloads")
    enable_gutenberg: bool = Field(False, description="Enable Project Gutenberg downloads")
    enable_stackexchange: bool = Field(True, description="Enable Stack Exchange downloads")
    enable_synthetic: bool = Field(True, description="Enable synthetic examples")
    
    # Source-specific limits
    arxiv_max: int = Field(150, ge=1, le=1000, description="Maximum arXiv papers")
    wikipedia_max: int = Field(100, ge=1, le=1000, description="Maximum Wikipedia articles")
    wikibooks_max: int = Field(100, ge=1, le=1000, description="Maximum Wikibooks chapters")
    simple_wikipedia_max: int = Field(50, ge=1, le=1000, description="Maximum Simple Wikipedia articles")
    gutenberg_max: int = Field(50, ge=1, le=1000, description="Maximum Project Gutenberg texts")
    stackexchange_max: int = Field(100, ge=1, le=1000, description="Maximum Stack Exchange posts")
    synthetic_max: int = Field(100, ge=1, le=1000, description="Maximum synthetic examples")
    
    # Download settings
    max_concurrent: int = Field(2, ge=1, le=20, description="Maximum concurrent downloads")
    request_timeout: int = Field(30, ge=5, description="Request timeout in seconds")
    retry_attempts: int = Field(3, ge=0, description="Number of retry attempts")
    rate_limit_delay: float = Field(2.0, ge=0.0, description="Delay between requests")
    
    # Content filtering
    min_text_length: int = Field(100, ge=10, description="Minimum text length in characters")
    max_text_length: int = Field(10000, ge=100, description="Maximum text length in characters")
    filter_languages: List[str] = Field(default_factory=lambda: ["en"], description="Allowed languages")
    exclude_categories: List[str] = Field(default_factory=list, description="Categories to exclude")
    
    # Logging
    log_level: str = Field("INFO", pattern="^(DEBUG|INFO|WARNING|ERROR|CRITICAL)$")
    log_file: Optional[str] = Field(None, description="Log file path")
    
    model_config = ConfigDict(
        env_prefix="DATASET_DOWNLOADER_",
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False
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

class DataSource(ABC):
    """Abstract base class for data sources."""
    
    def __init__(self, config: DatasetConfig, session: Optional[aiohttp.ClientSession] = None):
        self.config = config
        self.session = session
        self.name = self.__class__.__name__.replace('Source', '').lower()
        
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
        
        for attempt in range(self.config.retry_attempts + 1):
            try:
                async with self.session.get(url, params=params, timeout=self.config.request_timeout) as response:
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
                    logger.error(f"Failed to fetch {url} after {self.config.retry_attempts} attempts: {e}")
                    raise
                
                delay = (2 ** attempt) * 0.5  # Exponential backoff
                logger.warning(f"Attempt {attempt + 1} failed for {url}, retrying in {delay:.1f}s: {e}")
                await asyncio.sleep(delay)
        
        return {}
    
    def _clean_text(self, text: str) -> str:
        """Clean text content."""
        if not text:
            return ""
        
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
            return ""
        
        # Truncate if too long
        if len(text) > self.config.max_text_length:
            text = text[:self.config.max_text_length] + "..."
        
        return text
    
    def _generate_document_id(self, source_id: str, index: int) -> str:
        """Generate a unique document ID."""
        timestamp = datetime.now().strftime("%Y%m%d")
        return f"{self.name}_{timestamp}_{index:04d}_{hash(source_id) % 10000:04d}"


# ============================================================================
# arXiv Data Source
# ============================================================================

class ArxivSource(DataSource):
    """arXiv.org data source for academic papers."""
    
    def __init__(self, config: DatasetConfig, session: Optional[aiohttp.ClientSession] = None):
        super().__init__(config, session)
        self.base_url = "http://export.arxiv.org/api/query"
        
        # Categories with their educational characteristics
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
        """Fetch papers from a specific category."""
        params = {
            'search_query': f'cat:{category}',
            'start': 0,
            'max_results': limit,
            'sortBy': 'lastUpdatedDate',
            'sortOrder': 'descending'
        }
        
        try:
            data = await self._make_request(self.base_url, params)
            if 'feed' not in data or 'entry' not in data['feed']:
                return []
            
            entries = data['feed']['entry']
            if not isinstance(entries, list):
                entries = [entries]
            
            documents = []
            for entry in entries[:limit]:
                try:
                    doc = await self._parse_arxiv_entry(entry, category)
                    if doc:
                        documents.append(doc)
                except Exception as e:
                    logger.debug(f"Error parsing arXiv entry: {e}")
                    continue
            
            await asyncio.sleep(self.config.rate_limit_delay)
            return documents
            
        except Exception as e:
            logger.error(f"Error fetching arXiv category {category}: {e}")
            return []
    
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
        """Fetch Wikipedia article extracts."""
        logger.info(f"Fetching up to {limit} Wikipedia articles...")
        
        documents = []
        topics = list(self.topics.keys())[:limit]
        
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
                images=images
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
        """Fetch Wikibooks content."""
        logger.info(f"Fetching up to {limit} Wikibooks pages...")
        
        documents = []
        
        # For each subject, try to get a page
        for subject in self.subjects[:min(limit, len(self.subjects))]:
            try:
                doc = await self._fetch_subject_page(subject)
                if doc:
                    documents.append(doc)
                    await asyncio.sleep(self.config.rate_limit_delay)
                    
                    if len(documents) >= limit:
                        break
            except Exception as e:
                logger.error(f"Error fetching Wikibooks subject {subject}: {e}")
                continue
        
        return documents[:limit]
    
    async def _fetch_subject_page(self, subject: str) -> Optional[DownloadedDocument]:
        """Fetch a Wikibooks page for a subject."""
        try:
            # Try to get the main page for the subject
            params = {
                'action': 'query',
                'format': 'json',
                'prop': 'extracts|pageimages',
                'exintro': 1,
                'explaintext': 1,
                'redirects': 1,
                'titles': subject,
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
                images=images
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
        """Fetch Project Gutenberg texts."""
        logger.info(f"Fetching up to {limit} Project Gutenberg texts...")
        
        documents = []
        
        for text_info in self.texts[:limit]:
            try:
                doc = await self._fetch_gutenberg_text(text_info)
                if doc:
                    documents.append(doc)
                    await asyncio.sleep(self.config.rate_limit_delay * 2)  # Longer delay for Gutenberg
            except Exception as e:
                logger.error(f"Error fetching Gutenberg text {text_info['title']}: {e}")
                continue
        
        return documents[:limit]
    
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
# Stack Exchange Data Source
# ============================================================================

class StackExchangeSource(DataSource):
    """Stack Exchange data source for Q&A educational content."""
    
    def __init__(self, config: DatasetConfig, session: Optional[aiohttp.ClientSession] = None):
        super().__init__(config, session)
        self.base_url = "https://api.stackexchange.com/2.3"
        self.site = "stackoverflow"
        self.key = "U4DMV*8nvpm3EOpvf69Rxw(("  # Stack Exchange API key (public)
        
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
        
        for site_info in self.sites[:min(limit, len(self.sites))]:
            try:
                site_docs = await self._fetch_site_questions(site_info, posts_per_site)
                documents.extend(site_docs)
                await asyncio.sleep(self.config.rate_limit_delay)
                
                if len(documents) >= limit:
                    break
            except Exception as e:
                logger.error(f"Error fetching Stack Exchange site {site_info['name']}: {e}")
                continue
        
        return documents[:limit]
    
    async def _fetch_site_questions(self, site_info: Dict, limit: int) -> List[DownloadedDocument]:
        """Fetch questions from a Stack Exchange site."""
        try:
            params = {
                'site': site_info['site'],
                'tagged': site_info['tag'],
                'pagesize': min(limit, 10),
                'order': 'desc',
                'sort': 'votes',
                'filter': 'withbody',
                'key': self.key
            }
            
            url = f"{self.base_url}/questions"
            data = await self._make_request(url, params)
            
            if not data or 'items' not in data:
                return []
            
            documents = []
            for item in data['items'][:limit]:
                try:
                    doc = await self._parse_stackexchange_item(item, site_info)
                    if doc:
                        documents.append(doc)
                except Exception as e:
                    logger.debug(f"Error parsing Stack Exchange item: {e}")
                    continue
            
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
            
            # Extract images from body before cleaning HTML
            images = re.findall(r'<img [^>]*src="([^"]+)"', body)
            
            # Clean HTML from body
            body = re.sub(r'<[^>]+>', ' ', body)
            
            text = f"{title}. {body}"
            cleaned_text = self._clean_text(text)
            
            if not cleaned_text or len(cleaned_text) < self.config.min_text_length:
                return None
            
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
    
    def _generate_examples(self) -> List[Dict]:
        """Generate synthetic educational examples."""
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
            {
                "text": "Newton's First Law of Motion, also known as the law of inertia, states that "
                       "an object at rest stays at rest and an object in motion stays in motion with "
                       "the same speed and in the same direction unless acted upon by an unbalanced force. "
                       "This fundamental principle forms the basis of classical mechanics and describes "
                       "the natural tendency of objects to resist changes in their state of motion.",
                "labels": DocumentLabels(fundamental=0.85, procedural=0.05, analytical=0.08, applicative=0.02, creative=0.0),
                "difficulty": 3.0,
                "tags": ["physics", "mechanics", "fundamentals"],
                "title": "Newton's First Law"
            },
            
            # Procedural examples
            {
                "text": "To sort an array using bubble sort algorithm: 1. Start at the beginning of the array. "
                       "2. Compare the first two elements. If the first is greater than the second, swap them. "
                       "3. Move to the next pair of adjacent elements and repeat step 2. 4. Continue through "
                       "the entire array. 5. Repeat the entire process from step 1 until no swaps are needed. "
                       "This completes one pass. The algorithm gets its name because smaller elements 'bubble' "
                       "to the top of the array with each pass.",
                "labels": DocumentLabels(fundamental=0.1, procedural=0.8, analytical=0.05, applicative=0.05, creative=0.0),
                "difficulty": 5.0,
                "tags": ["algorithms", "sorting", "programming"],
                "title": "Bubble Sort Algorithm"
            },
            {
                "text": "Procedure for using a pipette in laboratory work: First, select the appropriate pipette "
                       "for your volume range. Second, set the volume using the adjustment knob. Third, attach a "
                       "clean tip to the pipette. Fourth, press the plunger to the first stop and immerse the tip "
                       "in the liquid. Fifth, slowly release the plunger to draw up the liquid. Sixth, place the "
                       "tip at the desired delivery location. Seventh, press the plunger to the first stop, pause, "
                       "then press to the second stop to fully expel the liquid. Eighth, release the plunger and "
                       "eject the tip.",
                "labels": DocumentLabels(fundamental=0.05, procedural=0.85, analytical=0.05, applicative=0.05, creative=0.0),
                "difficulty": 4.0,
                "tags": ["laboratory", "techniques", "procedures"],
                "title": "Pipette Usage Procedure"
            },
            
            # Analytical examples
            {
                "text": "Proof of the Pythagorean Theorem: Consider a right triangle with sides a and b and "
                       "hypotenuse c. Construct a square with side length (a+b). Inside this square, arrange "
                       "four copies of the triangle to form a smaller square with side c. The area of the large "
                       "square is (a+b)² = a² + 2ab + b². The area can also be expressed as the sum of the four "
                       "triangles plus the inner square: 4*(ab/2) + c² = 2ab + c². Equating both expressions: "
                       "a² + 2ab + b² = 2ab + c², which simplifies to a² + b² = c². QED.",
                "labels": DocumentLabels(fundamental=0.05, procedural=0.1, analytical=0.8, applicative=0.05, creative=0.0),
                "difficulty": 7.5,
                "tags": ["mathematics", "geometry", "proofs"],
                "title": "Pythagorean Theorem Proof"
            },
            {
                "text": "Mathematical induction proof that the sum of the first n odd numbers equals n². "
                       "Base case: For n=1, the sum is 1, and 1²=1, so the statement holds. Inductive step: "
                       "Assume the statement is true for n=k, meaning 1+3+5+...+(2k-1)=k². Now consider n=k+1. "
                       "The sum becomes [1+3+5+...+(2k-1)] + (2(k+1)-1) = k² + (2k+1) = (k+1)². Therefore, "
                       "the statement holds for n=k+1. By mathematical induction, the statement is true for "
                       "all natural numbers n.",
                "labels": DocumentLabels(fundamental=0.0, procedural=0.15, analytical=0.75, applicative=0.05, creative=0.05),
                "difficulty": 8.0,
                "tags": ["mathematics", "induction", "proofs"],
                "title": "Induction Proof of Odd Numbers Sum"
            },
            
            # Applicative examples
            {
                "text": "Real-world application of machine learning: Self-driving cars use convolutional neural "
                       "networks to process camera images and identify objects. For example, Tesla's Autopilot "
                       "system analyzes video from eight surrounding cameras to detect lane markings, traffic "
                       "signs, pedestrians, and other vehicles. The neural network was trained on millions of "
                       "labeled images to recognize patterns. This technology enables the car to make driving "
                       "decisions in real-time, such as changing lanes or braking for obstacles.",
                "labels": DocumentLabels(fundamental=0.05, procedural=0.1, analytical=0.1, applicative=0.7, creative=0.05),
                "difficulty": 6.5,
                "tags": ["machine-learning", "applications", "self-driving-cars"],
                "title": "Machine Learning in Self-Driving Cars"
            },
            {
                "text": "Case study: How Amazon uses recommendation algorithms to increase sales. Amazon's "
                       "collaborative filtering system analyzes purchase history across millions of users. "
                       "When User A buys items X and Y, and User B buys items X and Z, the system recommends "
                       "item Z to User A and item Y to User B. This algorithm, combined with content-based "
                       "filtering (analyzing product attributes), accounts for 35% of Amazon's total sales. "
                       "The system improves over time through A/B testing and user feedback loops.",
                "labels": DocumentLabels(fundamental=0.0, procedural=0.15, analytical=0.1, applicative=0.7, creative=0.05),
                "difficulty": 5.5,
                "tags": ["algorithms", "e-commerce", "recommendation-systems"],
                "title": "Amazon Recommendation Algorithm Case Study"
            },
            
            # Creative examples
            {
                "text": "Design challenge: Create an energy-efficient routing algorithm for IoT devices with "
                       "limited battery life. Consider these constraints: 1) Devices have heterogeneous energy "
                       "capacities, 2) Network topology changes dynamically, 3) Data transmission consumes "
                       "varying energy based on distance. Proposed approach: Use reinforcement learning where "
                       "each device learns optimal routing paths that maximize network lifetime. The reward "
                       "function balances energy consumption with successful data delivery. What other factors "
                       "should be considered? How can we test this algorithm in simulation before deployment?",
                "labels": DocumentLabels(fundamental=0.0, procedural=0.15, analytical=0.2, applicative=0.1, creative=0.55),
                "difficulty": 9.0,
                "tags": ["algorithms", "iot", "optimization", "design"],
                "title": "Energy-Efficient IoT Routing Design"
            },
            {
                "text": "Problem-solving exercise: A hospital needs to schedule surgeries with these constraints: "
                       "1) Each surgeon has specific time windows, 2) Operating rooms have different equipment, "
                       "3) Emergency surgeries must be accommodated immediately, 4) Patient recovery times vary. "
                       "How would you design a scheduling system? Consider using: A) Priority queues for emergencies, "
                       "B) Constraint satisfaction for regular surgeries, C) Machine learning to predict surgery "
                       "durations, D) Real-time adjustment algorithms. What metrics would you optimize (waiting time, "
                       "resource utilization, fairness)? Propose a multi-objective optimization approach.",
                "labels": DocumentLabels(fundamental=0.0, procedural=0.2, analytical=0.15, applicative=0.15, creative=0.5),
                "difficulty": 8.5,
                "tags": ["optimization", "scheduling", "healthcare", "problem-solving"],
                "title": "Hospital Surgery Scheduling Problem"
            }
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
        
    async def __aenter__(self):
        """Async context manager entry."""
        self.session = aiohttp.ClientSession()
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
        
        return all_documents
    
    async def _download_source(self, source_name: str, source: DataSource, limit: int) -> List[DownloadedDocument]:
        """Download documents from a single source."""
        try:
            logger.info(f"Downloading from {source_name} (limit: {limit})...")
            documents = await source.fetch_documents(limit)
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
        
        for doc in documents:
            source_counts[doc.source] = source_counts.get(doc.source, 0) + 1
            band_counts[doc.labels.get_primary_band().value] += 1
            difficulties.append(doc.difficulty)
            text_lengths.append(len(doc.text))
        
        # Calculate averages
        avg_difficulty = sum(difficulties) / len(difficulties)
        avg_text_length = sum(text_lengths) / len(text_lengths)
        
        # Band percentages
        band_percentages = {band: (count / len(documents)) * 100 for band, count in band_counts.items()}
        
        return {
            "total_documents": len(documents),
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
    parser.add_argument('--arxiv', type=int, default=50,
                       help='Number of arXiv papers')
    parser.add_argument('--wikipedia', type=int, default=30,
                       help='Number of Wikipedia articles')
    parser.add_argument('--simple-wikipedia', type=int, default=20,
                       help='Number of Simple Wikipedia articles')
    parser.add_argument('--wikibooks', type=int, default=20,
                       help='Number of Wikibooks chapters')
    parser.add_argument('--gutenberg', type=int, default=10,
                       help='Number of Project Gutenberg texts')
    parser.add_argument('--stackexchange', type=int, default=20,
                       help='Number of Stack Exchange posts')
    parser.add_argument('--synthetic', type=int, default=10,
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
    parser.add_argument('--max-length', type=int, default=10000,
                       help='Maximum text length in characters')
    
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