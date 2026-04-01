"""
Enhanced Dataset Preparation Tool for Educational Frequency Analyzer Training
Version 2.0 - With Pydantic Validation and Advanced Features
"""

import json
import os
import re
import argparse
import sys
import logging
from pathlib import Path
from typing import Dict, List, Optional, Union, Tuple, Any
from datetime import datetime
from enum import Enum
from collections import Counter
import hashlib
# textract removed for Windows compatibility
from docx import Document
import PyPDF2
import numpy as np

# Pydantic imports
from pydantic import (
    BaseModel, 
    Field, 
    validator, 
    conlist, 
    confloat, 
    ValidationError,
    root_validator,
    ConfigDict,
    validate_call
)
from pydantic_settings import BaseSettings
from tqdm import tqdm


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
    fundamental: confloat(ge=0.0, le=1.0) = Field(
        default=0.0,
        description="Weight for fundamental/definitional content"
    )
    procedural: confloat(ge=0.0, le=1.0) = Field(
        default=0.0,
        description="Weight for procedural/step-by-step content"
    )
    analytical: confloat(ge=0.0, le=1.0) = Field(
        default=0.0,
        description="Weight for analytical/proof-based content"
    )
    applicative: confloat(ge=0.0, le=1.0) = Field(
        default=0.0,
        description="Weight for applicative/real-world content"
    )
    creative: confloat(ge=0.0, le=1.0) = Field(
        default=0.0,
        description="Weight for creative/problem-solving content"
    )
    
    model_config = ConfigDict(
        json_encoders={
            np.float32: lambda v: float(v),
            np.float64: lambda v: float(v)
        }
    )
    
    @validator('*', pre=True)
    def round_values(cls, v):
        """Round float values to 3 decimal places."""
        if isinstance(v, float):
            return round(v, 3)
        return v
    
    @root_validator(skip_on_failure=True)
    def validate_label_sum(cls, values):
        """Ensure all labels sum to approximately 1.0."""
        bands = ['fundamental', 'procedural', 'analytical', 'applicative', 'creative']
        total = sum(values.get(band, 0) for band in bands)
        
        if not 0.999 <= total <= 1.001:
            raise ValueError(f"Label weights must sum to 1.0, got {total:.3f}")
        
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
    
    def get_confidence(self) -> float:
        """Calculate confidence score based on label distribution."""
        values = [self.fundamental, self.procedural, self.analytical, 
                 self.applicative, self.creative]
        # Entropy-based confidence: more uniform distribution = lower confidence
        entropy = -sum(p * np.log(p + 1e-10) for p in values)
        max_entropy = np.log(len(values))
        confidence = 1.0 - (entropy / max_entropy)
        return round(confidence, 3)
    
    @classmethod
    def from_keyword_analysis(cls, text: str, keyword_weights: Dict[str, float]) -> 'DocumentLabels':
        """Create labels from keyword analysis."""
        text_lower = text.lower()
        scores = {band: 0.0 for band in EducationalBand}
        
        # Count keyword occurrences
        for keyword, weight in keyword_weights.items():
            for band in EducationalBand:
                if band.value in keyword:
                    count = len(re.findall(r'\b' + re.escape(keyword.split(':')[1]) + r'\b', 
                                           text_lower, re.IGNORECASE))
                    scores[band.value] += count * weight
        
        # Normalize scores
        total = sum(scores.values())
        if total > 0:
            scores = {k: v/total for k, v in scores.items()}
        else:
            # Default to fundamental if no keywords found
            scores = {band.value: 1.0 if band == EducationalBand.FUNDAMENTAL else 0.0 
                     for band in EducationalBand}
        
        return cls(**scores)


class DocumentMetadata(BaseModel):
    """Metadata for educational documents."""
    source_file: str = Field(..., description="Original source file")
    file_size: int = Field(..., description="File size in bytes")
    num_chars: int = Field(..., description="Number of characters")
    num_words: int = Field(..., description="Number of words")
    num_sentences: int = Field(..., description="Number of sentences")
    avg_sentence_length: float = Field(..., description="Average words per sentence")
    vocabulary_richness: Optional[float] = Field(None, description="Type-token ratio")
    reading_level: Optional[float] = Field(None, description="Estimated reading level")
    processed_at: datetime = Field(default_factory=datetime.now)
    
    @classmethod
    def from_text(cls, text: str, source_file: str) -> 'DocumentMetadata':
        """Create metadata from text analysis."""
        words = text.split()
        sentences = re.split(r'[.!?]+', text)
        sentences = [s.strip() for s in sentences if s.strip()]
        
        # Calculate vocabulary richness (type-token ratio)
        word_count = len(words)
        unique_words = len(set(w.lower() for w in words))
        ttr = unique_words / word_count if word_count > 0 else 0
        
        # Average sentence length
        avg_len = len(words) / len(sentences) if sentences else 0
        
        return cls(
            source_file=source_file,
            file_size=len(text.encode('utf-8')),
            num_chars=len(text),
            num_words=word_count,
            num_sentences=len(sentences),
            avg_sentence_length=round(avg_len, 2),
            vocabulary_richness=round(ttr, 3)
        )


class EducationalDocument(BaseModel):
    """Pydantic model for an educational document."""
    id: str = Field(..., description="Unique document identifier")
    text: str = Field(..., min_length=50, description="Document text content")
    labels: DocumentLabels = Field(..., description="Educational band labels")
    difficulty: confloat(ge=1.0, le=10.0) = Field(..., description="Difficulty rating (1-10)")
    metadata: DocumentMetadata = Field(..., description="Document metadata")
    confidence: Optional[confloat(ge=0.0, le=1.0)] = Field(
        None,
        description="Confidence score for labeling"
    )
    tags: List[str] = Field(default_factory=list, description="Content tags")
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: Optional[datetime] = Field(None)
    
    model_config = ConfigDict(
        validate_assignment=True,
        json_encoders={
            datetime: lambda v: v.isoformat()
        }
    )
    
    @validator('id')
    def validate_id_format(cls, v):
        """Validate document ID format."""
        if not re.match(r'^[a-zA-Z0-9_-]{3,50}$', v):
            raise ValueError('ID must be 3-50 alphanumeric characters, underscores, or dashes')
        return v
    
    @validator('text')
    def clean_and_normalize_text(cls, v):
        """Clean and normalize text content."""
        # Remove excessive whitespace and newlines
        v = re.sub(r'\s+', ' ', v)
        v = v.strip()
        
        # Remove non-printable characters except common punctuation
        v = re.sub(r'[^\x20-\x7E\u00A0-\u024F\u0400-\u04FF\s.,!?;:\-\'"()\[\]{}]', '', v)
        
        # Ensure proper encoding
        v = v.encode('utf-8', 'ignore').decode('utf-8')
        
        return v
    
    @validator('confidence', always=True)
    def set_confidence_from_labels(cls, v, values):
        """Set confidence score from label distribution if not provided."""
        if v is None:
            labels = values.get('labels')
            if labels:
                return labels.get_confidence()
        return v
    
    @validator('updated_at', always=True)
    def set_updated_at(cls, v, values):
        """Set updated_at timestamp on creation."""
        return values.get('created_at')
    
    def generate_content_hash(self) -> str:
        """Generate content hash for deduplication."""
        content = f"{self.text[:1000]}{self.metadata.source_file}"
        return hashlib.sha256(content.encode()).hexdigest()[:16]
    
    def get_summary(self) -> Dict[str, Any]:
        """Get a summary of the document."""
        return {
            'id': self.id,
            'primary_band': self.labels.get_primary_band().value,
            'difficulty': self.difficulty,
            'confidence': self.confidence,
            'source': self.metadata.source_file,
            'text_preview': self.text[:150] + '...' if len(self.text) > 150 else self.text
        }
    
    def extract_key_phrases(self, max_phrases: int = 10) -> List[str]:
        """Extract key phrases from the document."""
        # Simple implementation - can be enhanced with NLP
        sentences = re.split(r'[.!?]+', self.text)
        phrases = []
        
        for sentence in sentences[:20]:  # Limit to first 20 sentences
            sentence = sentence.strip()
            if len(sentence.split()) >= 5 and len(sentence.split()) <= 15:
                phrases.append(sentence)
        
        return phrases[:max_phrases]


class TrainingDataset(BaseModel):
    """Pydantic model for the complete training dataset."""
    version: str = Field("2.0.0", description="Dataset version")
    description: Optional[str] = Field(None, description="Dataset description")
    documents: List[EducationalDocument] = Field(
        default_factory=list,
        description="List of educational documents",
        min_items=1
    )
    statistics: Dict[str, Any] = Field(
        default_factory=dict,
        description="Dataset statistics"
    )
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: Optional[datetime] = Field(None)
    
    model_config = ConfigDict(
        json_encoders={
            datetime: lambda v: v.isoformat()
        }
    )
    
    @validator('documents')
    def validate_unique_document_ids(cls, v):
        """Ensure all document IDs are unique."""
        ids = [doc.id for doc in v]
        if len(ids) != len(set(ids)):
            duplicate_ids = [id for id in set(ids) if ids.count(id) > 1]
            raise ValueError(f"Duplicate document IDs found: {duplicate_ids}")
        return v
    
    @validator('updated_at', always=True)
    def set_updated_at(cls, v, values):
        """Set updated_at timestamp on creation."""
        return values.get('created_at')
    
    def update_statistics(self) -> None:
        """Calculate and update dataset statistics."""
        if not self.documents:
            self.statistics = {}
            return
        
        # Collect metrics
        difficulties = [doc.difficulty for doc in self.documents]
        confidences = [doc.confidence or 0.0 for doc in self.documents]
        
        # Label matrix
        label_matrix = np.array([
            [doc.labels.fundamental, doc.labels.procedural, 
             doc.labels.analytical, doc.labels.applicative, 
             doc.labels.creative]
            for doc in self.documents
        ])
        
        # Band distribution
        primary_bands = [doc.labels.get_primary_band().value for doc in self.documents]
        band_counts = Counter(primary_bands)
        
        # Text metrics
        text_lengths = [len(doc.text) for doc in self.documents]
        word_counts = [doc.metadata.num_words for doc in self.documents]
        
        self.statistics = {
            'total_documents': len(self.documents),
            'band_distribution': dict(band_counts),
            'difficulty': {
                'mean': float(np.mean(difficulties)),
                'median': float(np.median(difficulties)),
                'std': float(np.std(difficulties)),
                'min': float(np.min(difficulties)),
                'max': float(np.max(difficulties)),
                'histogram': np.histogram(difficulties, bins=10, range=(1, 11))[0].tolist()
            },
            'confidence': {
                'mean': float(np.mean(confidences)),
                'median': float(np.median(confidences)),
                'std': float(np.std(confidences))
            },
            'label_means': {
                'fundamental': float(np.mean(label_matrix[:, 0])),
                'procedural': float(np.mean(label_matrix[:, 1])),
                'analytical': float(np.mean(label_matrix[:, 2])),
                'applicative': float(np.mean(label_matrix[:, 3])),
                'creative': float(np.mean(label_matrix[:, 4]))
            },
            'text_metrics': {
                'total_chars': int(sum(text_lengths)),
                'total_words': int(sum(word_counts)),
                'avg_chars_per_doc': float(np.mean(text_lengths)),
                'avg_words_per_doc': float(np.mean(word_counts)),
                'avg_sentence_length': float(np.mean([doc.metadata.avg_sentence_length 
                                                    for doc in self.documents]))
            },
            'sources': {
                'total_unique': len(set(doc.metadata.source_file for doc in self.documents)),
                'most_common': Counter([doc.metadata.source_file 
                                      for doc in self.documents]).most_common(5)
            }
        }
    
    def save_to_json(self, filepath: Union[str, Path], indent: int = 2) -> None:
        """Save dataset to JSON file."""
        self.updated_at = datetime.now()
        self.update_statistics()
        
        filepath = Path(filepath)
        filepath.parent.mkdir(parents=True, exist_ok=True)
        
        with open(filepath, 'w', encoding='utf-8') as f:
            json_str = self.model_dump_json(indent=indent, exclude_none=True)
            f.write(json_str)
        
        logger.info(f"Dataset saved to {filepath} ({len(self.documents)} documents)")
    
    @classmethod
    def load_from_json(cls, filepath: Union[str, Path]) -> 'TrainingDataset':
        """Load dataset from JSON file."""
        filepath = Path(filepath)
        
        if not filepath.exists():
            raise FileNotFoundError(f"Dataset file not found: {filepath}")
        
        with open(filepath, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        dataset = cls(**data)
        logger.info(f"Dataset loaded from {filepath} ({len(dataset.documents)} documents)")
        return dataset
    
    def filter_documents(self, **filters) -> 'TrainingDataset':
        """Filter documents based on criteria."""
        filtered_docs = []
        
        for doc in self.documents:
            include = True
            
            for key, value in filters.items():
                if key == 'min_difficulty' and doc.difficulty < value:
                    include = False
                elif key == 'max_difficulty' and doc.difficulty > value:
                    include = False
                elif key == 'min_confidence' and (doc.confidence or 0) < value:
                    include = False
                elif key == 'primary_band' and doc.labels.get_primary_band().value != value:
                    include = False
                elif key == 'source_pattern' and value not in doc.metadata.source_file:
                    include = False
                elif key == 'min_words' and doc.metadata.num_words < value:
                    include = False
                elif key == 'max_words' and doc.metadata.num_words > value:
                    include = False
                elif key == 'tags' and not any(tag in doc.tags for tag in value):
                    include = False
            
            if include:
                filtered_docs.append(doc)
        
        return TrainingDataset(
            version=self.version,
            description=f"Filtered subset of {self.description or 'dataset'}",
            documents=filtered_docs
        )
    
    def split_train_test(self, test_size: float = 0.2, random_seed: int = 42) -> Tuple['TrainingDataset', 'TrainingDataset']:
        """Split dataset into training and test sets."""
        if not 0 < test_size < 1:
            raise ValueError("test_size must be between 0 and 1")
        
        np.random.seed(random_seed)
        indices = np.arange(len(self.documents))
        np.random.shuffle(indices)
        
        split_idx = int(len(indices) * (1 - test_size))
        train_indices = indices[:split_idx]
        test_indices = indices[split_idx:]
        
        train_docs = [self.documents[i] for i in train_indices]
        test_docs = [self.documents[i] for i in test_indices]
        
        train_dataset = TrainingDataset(
            version=self.version,
            description=f"Training split of {self.description or 'dataset'}",
            documents=train_docs
        )
        
        test_dataset = TrainingDataset(
            version=self.version,
            description=f"Test split of {self.description or 'dataset'}",
            documents=test_docs
        )
        
        return train_dataset, test_dataset
    
    def add_document(self, document: EducationalDocument) -> None:
        """Add a document to the dataset."""
        self.documents.append(document)
        self.updated_at = datetime.now()
    
    def remove_duplicates(self, similarity_threshold: float = 0.9) -> int:
        """Remove duplicate documents based on content similarity."""
        # Simple implementation - can be enhanced with embeddings
        hashes = set()
        unique_docs = []
        removed_count = 0
        
        for doc in self.documents:
            content_hash = doc.generate_content_hash()
            if content_hash not in hashes:
                hashes.add(content_hash)
                unique_docs.append(doc)
            else:
                removed_count += 1
        
        self.documents = unique_docs
        self.updated_at = datetime.now()
        
        if removed_count > 0:
            logger.info(f"Removed {removed_count} duplicate documents")
        
        return removed_count
    
    def print_summary(self) -> None:
        """Print a summary of the dataset."""
        print("\n" + "="*70)
        print("DATASET SUMMARY")
        print("="*70)
        print(f"Version: {self.version}")
        print(f"Description: {self.description}")
        print(f"Total documents: {len(self.documents)}")
        print(f"Created: {self.created_at.strftime('%Y-%m-%d %H:%M:%S')}")
        
        if self.statistics:
            print("\n📊 STATISTICS")
            print("-"*40)
            
            stats = self.statistics
            print(f"Difficulty: {stats['difficulty']['mean']:.2f} ± {stats['difficulty']['std']:.2f}")
            print(f"  Range: {stats['difficulty']['min']:.1f} - {stats['difficulty']['max']:.1f}")
            
            print("\n🏷️  Band Distribution:")
            for band, count in stats['band_distribution'].items():
                percentage = (count / len(self.documents)) * 100
                print(f"  {band.capitalize():12s}: {count:4d} ({percentage:.1f}%)")
            
            print(f"\n📝 Text Metrics:")
            print(f"  Total words: {stats['text_metrics']['total_words']:,}")
            print(f"  Avg words/doc: {stats['text_metrics']['avg_words_per_doc']:.0f}")
            print(f"  Avg sentence length: {stats['text_metrics']['avg_sentence_length']:.1f}")
        
        print("="*70)


# ============================================================================
# Configuration Models
# ============================================================================

class ProcessingRules(BaseModel):
    """Configuration for processing and labeling rules."""
    fundamental_keywords: List[str] = Field(
        default_factory=lambda: [
            "fundamental:define", "fundamental:definition", "fundamental:is defined as",
            "fundamental:basic", "fundamental:introduction", "fundamental:overview",
            "fundamental:what is", "fundamental:means", "fundamental:refers to"
        ],
        description="Keywords for fundamental band"
    )
    
    procedural_keywords: List[str] = Field(
        default_factory=lambda: [
            "procedural:step", "procedural:procedure", "procedural:algorithm",
            "procedural:method", "procedural:first", "procedural:second",
            "procedural:then", "procedural:next", "procedural:finally",
            "procedural:following steps", "procedural:workflow"
        ],
        description="Keywords for procedural band"
    )
    
    analytical_keywords: List[str] = Field(
        default_factory=lambda: [
            "analytical:proof", "analytical:theorem", "analytical:lemma",
            "analytical:corollary", "analytical:therefore", "analytical:hence",
            "analytical:thus", "analytical:it follows that", "analytical:demonstrate",
            "analytical:show that", "analytical:derivation", "analytical:analysis"
        ],
        description="Keywords for analytical band"
    )
    
    applicative_keywords: List[str] = Field(
        default_factory=lambda: [
            "applicative:example", "applicative:for example", "applicative:for instance",
            "applicative:case study", "applicative:real-world", "applicative:practical",
            "applicative:application", "applicative:applied", "applicative:used in",
            "applicative:scenario", "applicative:use case"
        ],
        description="Keywords for applicative band"
    )
    
    creative_keywords: List[str] = Field(
        default_factory=lambda: [
            "creative:how to", "creative:design", "creative:develop",
            "creative:create", "creative:solve", "creative:problem",
            "creative:challenge", "creative:what if", "creative:consider",
            "creative:imagine", "creative:brainstorm", "creative:innovative"
        ],
        description="Keywords for creative band"
    )
    
    keyword_weights: Dict[str, float] = Field(
        default_factory=lambda: {kw: 0.2 for kw in [
            "fundamental:define", "fundamental:definition",
            "procedural:algorithm", "procedural:procedure",
            "analytical:proof", "analytical:theorem",
            "applicative:example", "applicative:case study",
            "creative:design", "creative:solve"
        ]},
        description="Weights for specific keywords"
    )
    
    difficulty_weights: Dict[str, float] = Field(
        default={
            EducationalBand.FUNDAMENTAL: 2.0,
            EducationalBand.PROCEDURAL: 4.0,
            EducationalBand.ANALYTICAL: 7.0,
            EducationalBand.APPLICATIVE: 6.0,
            EducationalBand.CREATIVE: 9.0
        },
        description="Base difficulty weights for each band"
    )
    
    readability_weight: float = Field(0.3, description="Weight for readability in difficulty")
    vocabulary_weight: float = Field(0.2, description="Weight for vocabulary complexity")
    structure_weight: float = Field(0.25, description="Weight for text structure complexity")
    
    min_text_length: int = Field(100, description="Minimum text length in characters")
    max_text_length: int = Field(10000, description="Maximum text length in characters")
    
    confidence_threshold: float = Field(
        0.7, 
        ge=0.0, 
        le=1.0,
        description="Threshold for auto-labeling confidence"
    )
    
    model_config = ConfigDict(
        json_encoders={
            EducationalBand: lambda v: v.value
        }
    )
    
    def get_all_keywords(self) -> Dict[str, List[str]]:
        """Get all keywords organized by band."""
        return {
            'fundamental': [k.split(':')[1] for k in self.fundamental_keywords],
            'procedural': [k.split(':')[1] for k in self.procedural_keywords],
            'analytical': [k.split(':')[1] for k in self.analytical_keywords],
            'applicative': [k.split(':')[1] for k in self.applicative_keywords],
            'creative': [k.split(':')[1] for k in self.creative_keywords]
        }
    
    def get_keyword_weights_map(self) -> Dict[str, float]:
        """Get mapping of full keyword identifiers to weights."""
        return self.keyword_weights
    
    @classmethod
    def from_json_file(cls, filepath: Union[str, Path]) -> 'ProcessingRules':
        """Load rules from JSON file."""
        filepath = Path(filepath)
        
        if not filepath.exists():
            raise FileNotFoundError(f"Rules file not found: {filepath}")
        
        with open(filepath, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        return cls(**data)
    
    def save_to_json(self, filepath: Union[str, Path]) -> None:
        """Save rules to JSON file."""
        filepath = Path(filepath)
        filepath.parent.mkdir(parents=True, exist_ok=True)
        
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(self.model_dump(), f, indent=2, ensure_ascii=False)


class DatasetConfig(BaseSettings):
    """Application configuration with environment variable support."""
    # Paths
    input_dir: Optional[str] = Field(None, description="Input directory path")
    output_file: str = Field("training_data.json", description="Output dataset file")
    rules_file: Optional[str] = Field(None, description="Processing rules file")
    log_file: Optional[str] = Field(None, description="Log file path")
    
    # Processing modes
    mode: str = Field("auto", pattern="^(auto|manual|sample|validate|stats|filter)$")
    file_pattern: str = Field("**/*.txt", description="Glob pattern for files")
    recursive: bool = Field(True, description="Search files recursively")
    
    # Labeling settings
    auto_label: bool = Field(True, description="Use auto-labeling")
    confidence_threshold: float = Field(0.7, ge=0.0, le=1.0)
    require_manual_review: bool = Field(False, description="Require manual review for low confidence")
    
    # Difficulty estimation
    use_advanced_metrics: bool = Field(True, description="Use advanced difficulty metrics")
    
    # Validation
    validate_on_save: bool = Field(True, description="Validate dataset before saving")
    remove_duplicates: bool = Field(True, description="Remove duplicate documents")
    
    # Augmentation
    enable_augmentation: bool = Field(False, description="Enable data augmentation")
    augmentation_factor: float = Field(0.3, ge=0.0, le=1.0, description="Augmentation factor")
    
    # Logging
    log_level: str = Field("INFO", pattern="^(DEBUG|INFO|WARNING|ERROR|CRITICAL)$")
    
    model_config = ConfigDict(
        env_prefix="DATASET_",
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False
    )
    
    @validator('input_dir')
    def validate_input_dir(cls, v, values):
        """Validate input directory for non-sample modes."""
        mode = values.get('mode', 'sample')
        if mode != 'sample' and not v:
            raise ValueError("input_dir is required for non-sample modes")
        if v and not Path(v).exists():
            raise ValueError(f"Input directory does not exist: {v}")
        return v
    
    @validator('output_file')
    def ensure_json_extension(cls, v):
        """Ensure output file has .json extension."""
        if not v.endswith('.json'):
            v += '.json'
        return v


# ============================================================================
# File Processing Utilities
# ============================================================================

class FileProcessor:
    """Handles reading files in various formats."""
    
    @staticmethod
    def read_file(filepath: Path) -> str:
        """Read text from various file formats."""
        ext = filepath.suffix.lower()
        
        try:
            if ext == '.txt':
                with open(filepath, 'r', encoding='utf-8') as f:
                    return f.read()
            
            elif ext == '.pdf':
                with open(filepath, 'rb') as f:
                    reader = PyPDF2.PdfReader(f)
                    text = ""
                    for page in reader.pages:
                        text += page.extract_text()
                    return text
            
            elif ext == '.docx':
                doc = Document(filepath)
                return '\n'.join([para.text for para in doc.paragraphs])
            
            elif ext == '.md':
                with open(filepath, 'r', encoding='utf-8') as f:
                    # Remove markdown formatting
                    text = f.read()
                    text = re.sub(r'#+\s*', '', text)  # Headers
                    text = re.sub(r'\*\*(.*?)\*\*', r'\1', text)  # Bold
                    text = re.sub(r'\*(.*?)\*', r'\1', text)  # Italic
                    text = re.sub(r'\[.*?\]\((.*?)\)', r'\1', text)  # Links
                    return text
            
            else:
                # Last resort: read as binary then decode
                try:
                    with open(filepath, 'rb') as f:
                        return f.read().decode('utf-8', errors='ignore')
                except Exception as e:
                    logger.error(f"Error reading file {filepath} as binary fallback: {e}")
                    return ""
        
        except Exception as e:
            logger.error(f"Error reading file {filepath}: {e}")
            return ""

    @staticmethod
    def find_files(input_dir: str, pattern: str = "**/*.txt", recursive: bool = True) -> List[Path]:
        """Find files matching pattern in directory."""
        input_path = Path(input_dir)
        
        if recursive:
            files = list(input_path.glob(pattern))
        else:
            # Non-recursive search
            files = list(input_path.glob(pattern.split('/')[-1]))
        
        # Filter out directories
        files = [f for f in files if f.is_file()]
        
        # Sort files for consistent processing
        files.sort()
        
        return files


# ============================================================================
# Auto-Labeling Engine
# ============================================================================

class AutoLabeler:
    """Enhanced auto-labeling engine with multiple analysis techniques."""
    
    def __init__(self, rules: ProcessingRules):
        self.rules = rules
        self.keyword_weights = rules.get_keyword_weights_map()
        
    @validate_call
    def analyze_text(self, text: str) -> Dict[str, float]:
        """Analyze text using multiple techniques."""
        text_lower = text.lower()
        
        # Technique 1: Keyword-based scoring
        keyword_scores = self._keyword_analysis(text_lower)
        
        # Technique 2: Pattern matching
        pattern_scores = self._pattern_analysis(text)
        
        # Technique 3: Structural analysis
        structure_scores = self._structural_analysis(text)
        
        # Combine scores with weights
        combined = {}
        bands = [b.value for b in EducationalBand]
        
        for band in bands:
            combined[band] = (
                keyword_scores.get(band, 0) * 0.5 +
                pattern_scores.get(band, 0) * 0.3 +
                structure_scores.get(band, 0) * 0.2
            )
        
        return combined
    
    def _keyword_analysis(self, text_lower: str) -> Dict[str, float]:
        """Perform keyword-based analysis."""
        scores = {band.value: 0.0 for band in EducationalBand}
        
        # Get all keywords by band
        all_keywords = self.rules.get_all_keywords()
        
        for band, keywords in all_keywords.items():
            for keyword in keywords:
                # Whole word matching
                pattern = r'\b' + re.escape(keyword) + r'\b'
                matches = len(re.findall(pattern, text_lower, re.IGNORECASE))
                
                # Apply keyword-specific weight if available
                key = f"{band}:{keyword}"
                weight = self.keyword_weights.get(key, 0.2)
                
                scores[band] += matches * weight
        
        return scores
    
    def _pattern_analysis(self, text: str) -> Dict[str, float]:
        """Analyze text using regex patterns."""
        scores = {band.value: 0.0 for band in EducationalBand}
        
        patterns = {
            EducationalBand.FUNDAMENTAL: [
                r'(?:is|are)\s+(?:defined as|called|known as)',
                r'(?:definition|concept)\s+of',
                r'what (?:is|are)',
                r'in\s+other\s+words',
                r'that\s+is',
            ],
            EducationalBand.PROCEDURAL: [
                r'step\s+\d+',
                r'(?:first|second|third|fourth|fifth)\s*(?:ly)?',
                r'(?:then|next|after that|subsequently)',
                r'follow(?:ing|s)\s+(?:steps|procedure)',
                r'algorithm\s+\d',
            ],
            EducationalBand.ANALYTICAL: [
                r'(?:proof|theorem|lemma|corollary)\s+\d',
                r'(?:therefore|hence|thus|consequently)',
                r'it\s+follows\s+that',
                r'we\s+(?:can|may)\s+conclude',
                r'(?:implies|implies that)',
            ],
            EducationalBand.APPLICATIVE: [
                r'for\s+(?:example|instance)',
                r'as\s+(?:an\s+)?example',
                r'case\s+study',
                r'real-?world',
                r'practical\s+application',
            ],
            EducationalBand.CREATIVE: [
                r'how\s+(?:to|can|might)',
                r'what\s+if',
                r'consider\s+(?:the|a|an)',
                r'imagine\s+(?:that|if)',
                r'design\s+(?:a|an)\s+',
            ]
        }
        
        for band, band_patterns in patterns.items():
            for pattern in band_patterns:
                matches = len(re.findall(pattern, text, re.IGNORECASE))
                scores[band.value] += matches * 0.3
        
        return scores
    
    def _structural_analysis(self, text: str) -> Dict[str, float]:
        """Analyze text structure."""
        scores = {band.value: 0.0 for band in EducationalBand}
        
        sentences = re.split(r'[.!?]+', text)
        sentences = [s.strip() for s in sentences if s.strip()]
        
        if not sentences:
            return scores
        
        # Analyze sentence beginnings
        for sentence in sentences[:20]:  # Limit analysis
            s_lower = sentence.lower()
            
            # Check for imperative/instructional sentences
            if re.match(r'^(?:let|consider|assume|suppose|note that)', s_lower):
                scores[EducationalBand.PROCEDURAL.value] += 0.1
                scores[EducationalBand.ANALYTICAL.value] += 0.05
            
            # Check for questions
            elif re.match(r'^(?:how|why|what|can|is|are|does|do)', s_lower):
                scores[EducationalBand.CREATIVE.value] += 0.2
            
            # Check for example sentences
            elif 'for example' in s_lower or 'for instance' in s_lower:
                scores[EducationalBand.APPLICATIVE.value] += 0.3
            
            # Check for definition sentences
            elif re.search(r'\bis\s+(?:a|an|the)\s+', s_lower):
                scores[EducationalBand.FUNDAMENTAL.value] += 0.1
        
        # Check for mathematical notation
        math_patterns = [r'\$\$.*?\$\$', r'\$.*?\$', r'\\[a-zA-Z]+\{[^}]*\}']
        math_count = sum(len(re.findall(p, text)) for p in math_patterns)
        scores[EducationalBand.ANALYTICAL.value] += math_count * 0.2
        
        return scores
    
    def estimate_difficulty(self, text: str, labels: DocumentLabels) -> float:
        """Estimate document difficulty using multiple metrics."""
        # Base difficulty from labels
        base_score = sum(
            getattr(labels, band.value) * self.rules.difficulty_weights[band]
            for band in EducationalBand
        )
        
        if not self.rules.use_advanced_metrics:
            return max(1.0, min(10.0, base_score))
        
        # Advanced metrics
        readability = self._calculate_readability(text)
        vocab_complexity = self._calculate_vocabulary_complexity(text)
        structure_complexity = self._calculate_structure_complexity(text)
        
        # Weighted combination
        final_score = (
            base_score * 0.4 +
            (10 - readability) * self.rules.readability_weight +
            vocab_complexity * self.rules.vocabulary_weight +
            structure_complexity * self.rules.structure_weight
        )
        
        # Clamp to 1-10 range
        return max(1.0, min(10.0, final_score))
    
    def _calculate_readability(self, text: str) -> float:
        """Calculate Flesch Reading Ease score (0-100, higher = easier)."""
        sentences = re.split(r'[.!?]+', text)
        sentences = [s for s in sentences if s.strip()]
        
        words = text.split()
        
        if not sentences or not words:
            return 50.0  # Default middle value
        
        # Count syllables (approximate)
        syllable_count = 0
        for word in words[:200]:  # Sample for performance
            word = word.lower()
            # Simple syllable counting
            syllable_count += len(re.findall(r'[aeiouy]+', word))
        
        # Flesch Reading Ease formula
        words_per_sentence = len(words) / len(sentences)
        syllables_per_word = syllable_count / len(words[:200])
        
        score = 206.835 - 1.015 * words_per_sentence - 84.6 * syllables_per_word
        
        # Normalize to 0-10 scale
        normalized = max(0, min(100, score)) / 10
        return normalized
    
    def _calculate_vocabulary_complexity(self, text: str) -> float:
        """Calculate vocabulary complexity (0-10)."""
        words = [w.lower() for w in text.split() if w.isalpha()]
        
        if not words:
            return 0.0
        
        # Type-token ratio
        unique_words = len(set(words))
        ttr = unique_words / len(words)
        
        # Average word length
        avg_word_length = sum(len(w) for w in words) / len(words)
        
        # Academic word list (simplified)
        academic_words = {'analyze', 'approach', 'area', 'assess', 'assume',
                         'authority', 'available', 'benefit', 'concept', 'consist',
                         'constitute', 'context', 'contract', 'create', 'data',
                         'define', 'derive', 'distribute', 'economy', 'environment'}
        
        academic_count = sum(1 for w in words if w in academic_words)
        academic_ratio = academic_count / len(words)
        
        # Combine metrics
        complexity = (
            ttr * 3.0 +          # Vocabulary diversity
            (avg_word_length - 4) * 0.5 +  # Word length
            academic_ratio * 20.0          # Academic vocabulary
        )
        
        return max(0.0, min(10.0, complexity))
    
    def _calculate_structure_complexity(self, text: str) -> float:
        """Calculate text structure complexity (0-10)."""
        sentences = re.split(r'[.!?]+', text)
        sentences = [s.strip() for s in sentences if s.strip()]
        
        if len(sentences) < 2:
            return 0.0
        
        # Sentence length variation
        sentence_lengths = [len(s.split()) for s in sentences]
        length_std = np.std(sentence_lengths) if len(sentence_lengths) > 1 else 0
        
        # Paragraph count (approximate)
        paragraphs = text.split('\n\n')
        num_paragraphs = len([p for p in paragraphs if p.strip()])
        
        # Transition words
        transitions = ['however', 'therefore', 'moreover', 'furthermore',
                      'consequently', 'nevertheless', 'similarly', 'additionally']
        
        transition_count = sum(1 for t in transitions 
                             if re.search(r'\b' + t + r'\b', text.lower()))
        
        # Combine metrics
        complexity = (
            min(length_std / 10, 3.0) +          # Sentence variation
            min(num_paragraphs / 5, 3.0) +       # Paragraph structure
            min(transition_count / 2, 4.0)       # Cohesion
        )
        
        return max(0.0, min(10.0, complexity))


# ============================================================================
# Dataset Builder
# ============================================================================

class DatasetBuilder:
    """Main class for building educational datasets."""
    
    def __init__(self, config: DatasetConfig, rules: Optional[ProcessingRules] = None):
        self.config = config
        self.rules = rules or ProcessingRules()
        self.labeler = AutoLabeler(self.rules)
        self.file_processor = FileProcessor()
        
    def build_from_directory(self) -> TrainingDataset:
        """Build dataset from directory of text files."""
        if not self.config.input_dir:
            raise ValueError("Input directory not specified")
        
        # Find files
        files = self.file_processor.find_files(
            self.config.input_dir,
            self.config.file_pattern,
            self.config.recursive
        )
        
        if not files:
            raise FileNotFoundError(f"No files found matching pattern '{self.config.file_pattern}' "
                                  f"in directory '{self.config.input_dir}'")
        
        logger.info(f"Found {len(files)} files to process")
        
        # Process files
        documents = []
        skipped_files = []
        
        for idx, filepath in enumerate(tqdm(files, desc="Processing files"), 1):
            try:
                document = self._process_file(filepath, idx)
                if document:
                    documents.append(document)
            except Exception as e:
                logger.error(f"Error processing file {filepath}: {e}")
                skipped_files.append(str(filepath))
        
        # Create dataset
        dataset = TrainingDataset(
            description=f"Dataset from {self.config.input_dir}",
            documents=documents
        )
        
        # Remove duplicates if enabled
        if self.config.remove_duplicates:
            removed = dataset.remove_duplicates()
            logger.info(f"Removed {removed} duplicate documents")
        
        # Report skipped files
        if skipped_files:
            logger.warning(f"Skipped {len(skipped_files)} files due to errors")
            if logger.isEnabledFor(logging.DEBUG):
                for f in skipped_files[:10]:  # Show first 10
                    logger.debug(f"  - {f}")
                if len(skipped_files) > 10:
                    logger.debug(f"  ... and {len(skipped_files) - 10} more")
        
        return dataset
    
    def _process_file(self, filepath: Path, idx: int) -> Optional[EducationalDocument]:
        """Process a single file into an EducationalDocument."""
        # Read file
        text = self.file_processor.read_file(filepath)
        
        # Check text length
        if len(text) < self.rules.min_text_length:
            logger.warning(f"File too short ({len(text)} chars): {filepath.name}")
            return None
        
        if len(text) > self.rules.max_text_length:
            logger.warning(f"File too long ({len(text)} chars), truncating: {filepath.name}")
            text = text[:self.rules.max_text_length]
        
        # Generate labels
        if self.config.auto_label:
            labels = self._auto_label_document(text)
            difficulty = self.labeler.estimate_difficulty(text, labels)
            level = "auto"
        else:
            labels = self._manual_label_prompt(text, filepath.name)
            difficulty = self._manual_difficulty_prompt(filepath.name)
            level = "manual"
        
        # Create metadata
        metadata = DocumentMetadata.from_text(text, filepath.name)
        
        # Generate document ID
        doc_id = self._generate_document_id(filepath, idx)
        
        # Create document
        document = EducationalDocument(
            id=doc_id,
            text=text,
            labels=labels,
            difficulty=difficulty,
            metadata=metadata,
            tags=self._extract_tags(text, filepath)
        )
        
        # Check confidence threshold
        if (self.config.require_manual_review and 
            self.config.auto_label and 
            (document.confidence or 0) < self.config.confidence_threshold):
            logger.warning(f"Low confidence ({document.confidence}) for {filepath.name}")
            # In a real implementation, you might trigger manual review here
        
        return document
    
    def _auto_label_document(self, text: str) -> DocumentLabels:
        """Automatically label document using enhanced analysis."""
        # Get scores from auto-labeler
        scores = self.labeler.analyze_text(text)
        
        # Normalize scores
        total = sum(scores.values())
        if total > 0:
            scores = {k: v/total for k, v in scores.items()}
        else:
            # Default to fundamental if no patterns detected
            scores = {band.value: 1.0 if band == EducationalBand.FUNDAMENTAL else 0.0 
                     for band in EducationalBand}
        
        return DocumentLabels(**scores)
    
    def _manual_label_prompt(self, text: str, filename: str) -> DocumentLabels:
        """Prompt user for manual labeling."""
        print(f"\n{'='*60}")
        print(f"MANUAL LABELING: {filename}")
        print(f"{'='*60}")
        
        print(f"\nText preview (first 500 chars):")
        print(text[:500] + ("..." if len(text) > 500 else ""))
        
        print(f"\nEnter label weights (0-1, must sum to 1.0):")
        
        bands = [b.value for b in EducationalBand]
        labels = {}
        
        for band in bands:
            while True:
                try:
                    value = float(input(f"  {band.capitalize():12s}: "))
                    if 0 <= value <= 1:
                        labels[band] = value
                        break
                    print("    Value must be between 0 and 1")
                except ValueError:
                    print("    Please enter a valid number")
        
        # Normalize if needed
        total = sum(labels.values())
        if abs(total - 1.0) > 0.001:
            print(f"\nSum is {total:.3f}, normalizing to 1.0...")
            labels = {k: v/total for k, v in labels.items()}
        
        return DocumentLabels(**labels)
    
    def _manual_difficulty_prompt(self, filename: str) -> float:
        """Prompt user for manual difficulty rating."""
        while True:
            try:
                difficulty = float(input(f"  Difficulty (1-10) for {filename}: "))
                if 1 <= difficulty <= 10:
                    return difficulty
                print("    Difficulty must be between 1 and 10")
            except ValueError:
                print("    Please enter a valid number")
    
    def _generate_document_id(self, filepath: Path, idx: int) -> str:
        """Generate a unique document ID."""
        # Use file stem with index to ensure uniqueness
        stem = re.sub(r'[^a-zA-Z0-9_-]', '_', filepath.stem)
        stem = stem[:30]  # Limit length
        
        timestamp = datetime.now().strftime("%Y%m%d")
        return f"doc_{timestamp}_{idx:04d}_{stem}"
    
    def _extract_tags(self, text: str, filepath: Path) -> List[str]:
        """Extract content tags from text and filename."""
        tags = []
        
        # Add file extension tag
        tags.append(f"ext:{filepath.suffix.lower()[1:]}")
        
        # Add length category
        text_len = len(text)
        if text_len < 500:
            tags.append("length:short")
        elif text_len < 2000:
            tags.append("length:medium")
        else:
            tags.append("length:long")
        
        # Add content-based tags (simplified)
        text_lower = text.lower()
        
        if re.search(r'\b(math|algebra|calculus|geometry)\b', text_lower):
            tags.append("subject:math")
        
        if re.search(r'\b(science|physics|chemistry|biology)\b', text_lower):
            tags.append("subject:science")
        
        if re.search(r'\b(programming|code|algorithm|software)\b', text_lower):
            tags.append("subject:cs")
        
        if re.search(r'\$\$.*?\$\$|\$.*?\$', text):
            tags.append("has:math_notation")
        
        if len(re.findall(r'\b(figure|table)\b', text_lower)) > 0:
            tags.append("has:figures_tables")
        
        return tags
    
    def create_sample_dataset(self) -> TrainingDataset:
        """Create a sample dataset for testing."""
        sample_docs = [
            EducationalDocument(
                id="sample_001",
                text="Linear regression is a linear approach for modeling the relationship between "
                     "a scalar response and one or more explanatory variables. The case of one "
                     "explanatory variable is called simple linear regression.",
                labels=DocumentLabels(fundamental=0.8, procedural=0.1, analytical=0.1, 
                                    applicative=0.0, creative=0.0),
                difficulty=3.0,
                metadata=DocumentMetadata.from_text(
                    "Linear regression is a linear approach...",
                    "sample_fundamental.txt"
                )
            ),
            EducationalDocument(
                id="sample_002",
                text="To implement gradient descent: 1. Initialize weights randomly. "
                     "2. Calculate gradient of loss function. 3. Update weights: "
                     "w = w - η * ∇L(w). 4. Repeat until convergence.",
                labels=DocumentLabels(fundamental=0.1, procedural=0.7, analytical=0.1, 
                                    applicative=0.1, creative=0.0),
                difficulty=5.5,
                metadata=DocumentMetadata.from_text(
                    "To implement gradient descent...",
                    "sample_procedural.txt"
                )
            ),
            EducationalDocument(
                id="sample_003",
                text="Proof: Let f be continuous on [a,b]. By the Intermediate Value Theorem, "
                     "if f(a) < 0 < f(b), then ∃c∈(a,b) such that f(c) = 0. This follows from "
                     "the completeness of real numbers.",
                labels=DocumentLabels(fundamental=0.0, procedural=0.1, analytical=0.8, 
                                    applicative=0.0, creative=0.1),
                difficulty=8.0,
                metadata=DocumentMetadata.from_text(
                    "Proof: Let f be continuous...",
                    "sample_analytical.txt"
                )
            ),
            EducationalDocument(
                id="sample_004",
                text="For example, machine learning is applied in healthcare for disease "
                     "diagnosis. A real-world case study shows how neural networks can detect "
                     "diabetic retinopathy from retinal images with 95% accuracy.",
                labels=DocumentLabels(fundamental=0.0, procedural=0.1, analytical=0.0, 
                                    applicative=0.8, creative=0.1),
                difficulty=6.0,
                metadata=DocumentMetadata.from_text(
                    "For example, machine learning...",
                    "sample_applicative.txt"
                )
            ),
            EducationalDocument(
                id="sample_005",
                text="How can we design an efficient algorithm for large datasets? "
                     "Consider different approaches: divide and conquer, dynamic programming, "
                     "or approximation algorithms. What are the trade-offs?",
                labels=DocumentLabels(fundamental=0.0, procedural=0.1, analytical=0.2, 
                                    applicative=0.1, creative=0.6),
                difficulty=9.0,
                metadata=DocumentMetadata.from_text(
                    "How can we design an efficient algorithm...",
                    "sample_creative.txt"
                )
            )
        ]
        
        return TrainingDataset(
            description="Sample educational dataset with all five bands",
            documents=sample_docs
        )


# ============================================================================
# Command Line Interface
# ============================================================================

def main():
    """Main command line interface."""
    parser = argparse.ArgumentParser(
        description="Enhanced Educational Dataset Preparation Tool v2.0",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s create --input-dir ./data --output ./dataset.json
  %(prog)s create --input-dir ./docs --pattern "**/*.pdf" --mode manual
  %(prog)s validate --dataset ./dataset.json
  %(prog)s stats --dataset ./dataset.json
  %(prog)s filter --dataset ./dataset.json --output ./filtered.json --min-difficulty 5
  %(prog)s sample --output ./sample.json
        """
    )
    
    subparsers = parser.add_subparsers(dest='command', help='Command to execute')
    
    # Create dataset command
    create_parser = subparsers.add_parser('create', help='Create new dataset from files')
    create_parser.add_argument('--input-dir', required=True, help='Input directory path')
    create_parser.add_argument('--output', default='training_data.json', help='Output JSON file')
    create_parser.add_argument('--pattern', default='**/*.txt', help='File pattern (glob)')
    create_parser.add_argument('--mode', choices=['auto', 'manual'], default='auto',
                             help='Labeling mode: auto or manual')
    create_parser.add_argument('--rules', help='Processing rules JSON file')
    create_parser.add_argument('--no-validate', action='store_true', 
                             help='Skip validation before saving')
    create_parser.add_argument('--no-dedupe', action='store_true', 
                             help='Skip duplicate removal')
    create_parser.add_argument('--log-level', default='INFO', 
                             choices=['DEBUG', 'INFO', 'WARNING', 'ERROR'],
                             help='Logging level')
    
    # Sample dataset command
    sample_parser = subparsers.add_parser('sample', help='Create sample dataset')
    sample_parser.add_argument('--output', default='sample_data.json', help='Output JSON file')
    sample_parser.add_argument('--size', type=int, default=5, choices=range(1, 101),
                             help='Number of sample documents (1-100)')
    
    # Validate dataset command
    validate_parser = subparsers.add_parser('validate', help='Validate existing dataset')
    validate_parser.add_argument('--dataset', required=True, help='Dataset JSON file to validate')
    validate_parser.add_argument('--fix', action='store_true', help='Attempt to fix validation issues')
    
    # Statistics command
    stats_parser = subparsers.add_parser('stats', help='Show dataset statistics')
    stats_parser.add_argument('--dataset', required=True, help='Dataset JSON file')
    stats_parser.add_argument('--format', choices=['text', 'json'], default='text',
                            help='Output format')
    
    # Filter dataset command
    filter_parser = subparsers.add_parser('filter', help='Filter existing dataset')
    filter_parser.add_argument('--dataset', required=True, help='Input dataset JSON file')
    filter_parser.add_argument('--output', required=True, help='Output dataset JSON file')
    filter_parser.add_argument('--min-difficulty', type=float, help='Minimum difficulty')
    filter_parser.add_argument('--max-difficulty', type=float, help='Maximum difficulty')
    filter_parser.add_argument('--primary-band', choices=[b.value for b in EducationalBand],
                             help='Filter by primary band')
    filter_parser.add_argument('--min-confidence', type=float, help='Minimum confidence')
    filter_parser.add_argument('--source-pattern', help='Filter by source file pattern')
    
    # Split dataset command
    split_parser = subparsers.add_parser('split', help='Split dataset into train/test')
    split_parser.add_argument('--dataset', required=True, help='Input dataset JSON file')
    split_parser.add_argument('--train-output', default='train_data.json', help='Train output file')
    split_parser.add_argument('--test-output', default='test_data.json', help='Test output file')
    split_parser.add_argument('--test-size', type=float, default=0.2, help='Test set proportion (0-1)')
    split_parser.add_argument('--seed', type=int, default=42, help='Random seed')
    
    args = parser.parse_args()
    
    # Configure logging
    log_level = getattr(args, 'log_level', 'INFO')
    setup_logging(log_level)
    
    try:
        if args.command == 'create':
            # Load processing rules
            rules = ProcessingRules()
            if args.rules:
                rules = ProcessingRules.from_json_file(args.rules)
                logger.info(f"Loaded processing rules from {args.rules}")
            
            # Create configuration
            config = DatasetConfig(
                input_dir=args.input_dir,
                output_file=args.output,
                mode='auto' if args.mode == 'auto' else 'manual',
                file_pattern=args.pattern,
                auto_label=(args.mode == 'auto'),
                validate_on_save=not args.no_validate,
                remove_duplicates=not args.no_dedupe,
                log_level=log_level
            )
            
            # Build dataset
            builder = DatasetBuilder(config, rules)
            dataset = builder.build_from_directory()
            
            # Save dataset
            dataset.save_to_json(args.output)
            dataset.print_summary()
            
            print(f"\n✅ Dataset successfully created: {args.output}")
            
        elif args.command == 'sample':
            builder = DatasetBuilder(DatasetConfig())
            
            # Create sample dataset
            dataset = builder.create_sample_dataset()
            
            # Limit size if requested
            if args.size < len(dataset.documents):
                dataset.documents = dataset.documents[:args.size]
            
            # Save to file
            dataset.save_to_json(args.output)
            dataset.print_summary()
            
            print(f"\n✅ Sample dataset created: {args.output}")
            
        elif args.command == 'validate':
            # Load and validate dataset
            dataset = TrainingDataset.load_from_json(args.dataset)
            
            print("\n" + "="*70)
            print("DATASET VALIDATION REPORT")
            print("="*70)
            
            # Check for common issues
            issues = []
            
            # Check document IDs
            ids = [doc.id for doc in dataset.documents]
            if len(ids) != len(set(ids)):
                duplicates = [id for id in set(ids) if ids.count(id) > 1]
                issues.append(f"Duplicate document IDs: {duplicates}")
            
            # Check text lengths
            short_docs = [doc.id for doc in dataset.documents 
                         if len(doc.text) < 50]
            if short_docs:
                issues.append(f"Very short documents (<50 chars): {short_docs[:5]}")
            
            # Check label validity
            invalid_labels = []
            for doc in dataset.documents:
                try:
                    doc.labels = DocumentLabels(**doc.labels.model_dump())
                except Exception as e:
                    invalid_labels.append(f"{doc.id}: {e}")
            
            if invalid_labels:
                issues.append(f"Invalid labels: {invalid_labels[:3]}")
            
            if issues:
                print("❌ Validation failed with the following issues:")
                for issue in issues:
                    print(f"  - {issue}")
                
                if args.fix:
                    print("\n🛠️  Attempting to fix issues...")
                    # Implement fixes here
                    print("(Fix functionality not yet implemented)")
            else:
                print("✅ Dataset validation passed!")
                dataset.update_statistics()
                print(f"\nDataset contains {len(dataset.documents)} valid documents")
            
        elif args.command == 'stats':
            # Load dataset
            dataset = TrainingDataset.load_from_json(args.dataset)
            dataset.update_statistics()
            
            if args.format == 'json':
                print(json.dumps(dataset.statistics, indent=2))
            else:
                dataset.print_summary()
        
        elif args.command == 'filter':
            # Load dataset
            dataset = TrainingDataset.load_from_json(args.dataset)
            
            # Build filter criteria
            filters = {}
            if args.min_difficulty:
                filters['min_difficulty'] = args.min_difficulty
            if args.max_difficulty:
                filters['max_difficulty'] = args.max_difficulty
            if args.primary_band:
                filters['primary_band'] = args.primary_band
            if args.min_confidence:
                filters['min_confidence'] = args.min_confidence
            if args.source_pattern:
                filters['source_pattern'] = args.source_pattern
            
            # Apply filters
            filtered_dataset = dataset.filter_documents(**filters)
            
            # Save filtered dataset
            filtered_dataset.save_to_json(args.output)
            
            print(f"\n✅ Filtered dataset saved: {args.output}")
            print(f"   Original: {len(dataset.documents)} documents")
            print(f"   Filtered: {len(filtered_dataset.documents)} documents")
            
            # Show statistics
            filtered_dataset.update_statistics()
            print("\n📊 Filtered Dataset Statistics:")
            print(f"   Difficulty: {filtered_dataset.statistics['difficulty']['mean']:.2f} "
                  f"± {filtered_dataset.statistics['difficulty']['std']:.2f}")
            
            if 'band_distribution' in filtered_dataset.statistics:
                print(f"   Band distribution:")
                for band, count in filtered_dataset.statistics['band_distribution'].items():
                    print(f"     {band}: {count}")
        
        elif args.command == 'split':
            # Load dataset
            dataset = TrainingDataset.load_from_json(args.dataset)
            
            # Split dataset
            train_dataset, test_dataset = dataset.split_train_test(
                test_size=args.test_size,
                random_seed=args.seed
            )
            
            # Save splits
            train_dataset.save_to_json(args.train_output)
            test_dataset.save_to_json(args.test_output)
            
            print(f"\n✅ Dataset split completed:")
            print(f"   Training set: {len(train_dataset.documents)} documents -> {args.train_output}")
            print(f"   Test set: {len(test_dataset.documents)} documents -> {args.test_output}")
            print(f"   Split ratio: {1-args.test_size:.1%} train, {args.test_size:.1%} test")
            
        else:
            parser.print_help()
    
    except ValidationError as e:
        print(f"\n❌ Validation Error:")
        print(json.dumps(json.loads(e.json()), indent=2))
        sys.exit(1)
    
    except FileNotFoundError as e:
        print(f"\n❌ File not found: {e}")
        sys.exit(1)
    
    except Exception as e:
        print(f"\n❌ Unexpected error: {e}")
        logger.exception("Detailed error traceback:")
        sys.exit(1)


# ============================================================================
# Example Usage
# ============================================================================

if __name__ == "__main__":
    print("\n" + "="*70)
    print("ENHANCED EDUCATIONAL DATASET PREPARATION TOOL v2.0")
    print("="*70)
    print()
    
    main()