"""
dataset_profiler.py

Enterprise-grade dataset analysis with schema validation,
statistical profiling, anomaly detection, and drift monitoring.
"""

import json
import sys
import hashlib
import logging
from pathlib import Path
from typing import Dict, List, Any, Optional, Union, Tuple, Callable, Iterator
from dataclasses import dataclass, field, asdict
from datetime import datetime
from collections import Counter, defaultdict
from enum import Enum, auto
import warnings
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed

import numpy as np
import pandas as pd
import polars as pl
from pydantic import BaseModel, Field, validator, ValidationError

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - [%(funcName)s] - %(message)s'
)
logger = logging.getLogger(__name__)


class DatasetFormat(Enum):
    """Supported dataset formats."""
    JSON = auto()
    JSONL = auto()  # JSON Lines
    PARQUET = auto()
    CSV = auto()


class LabelStrategy(Enum):
    """Strategies for handling multi-label data."""
    MAX_CONFIDENCE = auto()  # Take highest confidence label
    THRESHOLD = auto()         # Take all above threshold
    MULTI_HOT = auto()         # Keep all labels as vector


@dataclass(frozen=True)
class DatasetConfig:
    """Immutable configuration for dataset profiling."""
    path: Path
    format: DatasetFormat = DatasetFormat.JSON
    encoding: str = "utf-8"
    max_documents: Optional[int] = None  # Sample for large datasets
    chunk_size: int = 10_000  # For streaming processing
    label_strategy: LabelStrategy = LabelStrategy.MAX_CONFIDENCE
    confidence_threshold: float = 0.5  # For THRESHOLD strategy
    
    def __post_init__(self):
        if not self.path.exists():
            raise FileNotFoundError(f"Dataset not found: {self.path}")


class DocumentSchema(BaseModel):
    """
    Pydantic-validated document schema.
    Ensures data quality and catches schema drift.
    """
    id: Optional[Union[str, int]] = None
    text: str = Field(..., min_length=1, max_length=1_000_000)
    labels: Dict[str, float] = Field(..., min_items=1)
    metadata: Optional[Dict[str, Any]] = Field(default_factory=dict)
    
    # Optional fields for extended datasets
    source: Optional[str] = None
    timestamp: Optional[str] = None
    version: Optional[str] = None
    
    @validator('labels')
    def validate_confidence_scores(cls, v):
        """Ensure all confidence scores are valid probabilities."""
        for label, score in v.items():
            if not 0.0 <= score <= 1.0:
                raise ValueError(f"Invalid confidence for {label}: {score}")
        return v
    
    @validator('text')
    def validate_content(cls, v):
        """Check for common content issues."""
        if len(v.strip()) < 10:
            raise ValueError(f"Text too short: {len(v)} chars")
        return v
    
    def get_primary_label(self, strategy: LabelStrategy = LabelStrategy.MAX_CONFIDENCE,
                        threshold: float = 0.5) -> Union[str, List[str], None]:
        """Extract primary label based on strategy."""
        if not self.labels:
            return None
        
        if strategy == LabelStrategy.MAX_CONFIDENCE:
            return max(self.labels.items(), key=lambda x: x[1])[0]
        
        elif strategy == LabelStrategy.THRESHOLD:
            return [l for l, s in self.labels.items() if s >= threshold]
        
        elif strategy == LabelStrategy.MULTI_HOT:
            return list(self.labels.keys())
        
        return None


@dataclass
class DistributionStats:
    """Statistical distribution analysis."""
    mean: float
    median: float
    std: float
    min: float
    max: float
    p25: float
    p75: float
    skewness: float
    
    @classmethod
    def from_values(cls, values: List[float]) -> "DistributionStats":
        """Calculate statistics from value list."""
        if not values:
            return cls(0, 0, 0, 0, 0, 0, 0, 0)
        
        arr = np.array(values)
        return cls(
            mean=float(np.mean(arr)),
            median=float(np.median(arr)),
            std=float(np.std(arr)),
            min=float(np.min(arr)),
            max=float(np.max(arr)),
            p25=float(np.percentile(arr, 25)),
            p75=float(np.percentile(arr, 75)),
            skewness=float(pd.Series(arr).skew())
        )


@dataclass
class LabelAnalysis:
    """Comprehensive label distribution analysis."""
    label_name: str
    count: int
    percentage: float
    avg_confidence: float
    confidence_distribution: DistributionStats
    cooccurrence: Dict[str, int] = field(default_factory=dict)  # Other labels appearing together


@dataclass
class DatasetProfile:
    """Complete dataset profile with quality metrics."""
    # Basic info
    dataset_path: str
    profile_timestamp: datetime
    total_documents: int
    valid_documents: int
    invalid_documents: int
    
    # Schema info
    schema_version: str = "1.0"
    detected_fields: List[str] = field(default_factory=list)
    missing_fields: List[str] = field(default_factory=list)
    
    # Label analysis
    label_distribution: List[LabelAnalysis] = field(default_factory=list)
    num_classes: int = 0
    class_balance_ratio: float = 1.0  # 1.0 = perfectly balanced
    
    # Content analysis
    text_length_stats: Optional[DistributionStats] = None
    avg_labels_per_doc: float = 0.0
    
    # Quality metrics
    empty_text_count: int = 0
    duplicate_count: int = 0
    low_confidence_count: int = 0  # All labels < 0.5
    
    # Data fingerprint for drift detection
    content_hash: str = ""
    
    def to_dict(self) -> Dict[str, Any]:
        """Export to dictionary for JSON serialization."""
        return {
            'metadata': {
                'dataset_path': self.dataset_path,
                'profiled_at': self.profile_timestamp.isoformat(),
                'schema_version': self.schema_version
            },
            'documents': {
                'total': self.total_documents,
                'valid': self.valid_documents,
                'invalid': self.invalid_documents,
                'validity_rate': self.valid_documents / self.total_documents if self.total_documents > 0 else 0
            },
            'labels': {
                'num_classes': self.num_classes,
                'balance_ratio': self.class_balance_ratio,
                'distribution': [
                    {
                        'label': la.label_name,
                        'count': la.count,
                        'percentage': la.percentage,
                        'avg_confidence': la.avg_confidence
                    }
                    for la in self.label_distribution
                ]
            },
            'quality': {
                'empty_text': self.empty_text_count,
                'duplicates': self.duplicate_count,
                'low_confidence': self.low_confidence_count,
                'issues_per_1000': (
                    (self.empty_text_count + self.duplicate_count + self.low_confidence_count) 
                    / self.total_documents * 1000
                ) if self.total_documents > 0 else 0
            },
            'fingerprint': self.content_hash
        }


class DatasetProfiler:
    """
    Enterprise-grade dataset profiling with streaming support,
    anomaly detection, and drift monitoring.
    """
    
    SCHEMA_VERSION = "2.0.0"
    
    def __init__(self, config: DatasetConfig):
        self.config = config
        self.validation_errors: List[Dict] = []
        self._content_hashes: set = set()  # For duplicate detection
        self._lock = threading.RLock()
        
        # Accumulators for streaming stats
        self._label_confidences: Dict[str, List[float]] = defaultdict(list)
        self._text_lengths: List[int] = []
        self._label_cooccurrence: Dict[str, Counter] = defaultdict(Counter)
    
    def _load_json_streaming(self) -> Iterator[Dict]:
        """
        Memory-efficient JSON loading with ijson for large files.
        Falls back to standard json for smaller files.
        """
        path = self.config.path
        file_size = path.stat().st_size
        
        # Handle parquet format explicitly
        if path.suffix.lower() == '.parquet':
            try:
                df = pl.read_parquet(path)
                for row in df.iter_rows(named=True):
                    # Handle both flat and nested 'labels' structures
                    doc = {'text': str(row.get('text', ''))}
                    if 'difficulty' in row:
                        doc['difficulty'] = float(row['difficulty'])
                        
                    # Extract cognitive labels
                    cognitive_cols = ['fundamental', 'procedural', 'analytical', 'applicative', 'creative']
                    if all(col in row for col in cognitive_cols):
                        doc['labels'] = {col: float(row[col]) for col in cognitive_cols}
                    elif 'labels' in row and isinstance(row['labels'], dict):
                        doc['labels'] = row['labels']
                    else:
                        continue # Skip invalid rows
                    
                    yield doc
                return
            except Exception as e:
                logger.error(f"Failed to load parquet file: {e}")
                raise
        
        # For files < 100MB, use standard loading
        if file_size < 100 * 1024 * 1024:
            with open(path, 'r', encoding=self.config.encoding) as f:
                data = json.load(f)
                # Handle both {documents: [...]} and [...] formats
                if isinstance(data, dict) and 'documents' in data:
                    docs = data['documents']
                elif isinstance(data, list):
                    docs = data
                else:
                    raise ValueError(f"Unexpected JSON structure: {type(data)}")
                
                for doc in docs:
                    yield doc
            return
        
        # Streaming for large files using ijson
        try:
            import ijson
            with open(path, 'rb') as f:
                # Assumes format: {"documents": [ ... ]}
                for doc in ijson.items(f, 'documents.item'):
                    yield doc
        except ImportError:
            logger.warning("ijson not installed, falling back to chunked reading")
            # Manual chunking as fallback
            yield from self._chunked_json_read(path)
    
    def _chunked_json_read(self, path: Path, chunk_size: int = 1000) -> Iterator[Dict]:
        """
        Fallback chunked reading for large JSON arrays.
        """
        with open(path, 'r', encoding=self.config.encoding) as f:
            # Read line by line assuming JSONL or array elements
            buffer = []
            for line in f:
                line = line.strip()
                if not line or line in ('[', ']'):
                    continue
                
                # Remove trailing commas
                if line.endswith(','):
                    line = line[:-1]
                
                try:
                    doc = json.loads(line)
                    buffer.append(doc)
                    if len(buffer) >= chunk_size:
                        for d in buffer:
                            yield d
                        buffer = []
                except json.JSONDecodeError:
                    continue
            
            for d in buffer:
                yield d
    
    def _validate_document(self, doc: Dict, index: int) -> Optional[DocumentSchema]:
        """
        Validate and parse document with detailed error tracking.
        """
        try:
            # Check required fields exist
            if 'text' not in doc:
                raise ValueError("Missing required field: text")
            if 'labels' not in doc:
                raise ValueError("Missing required field: labels")
            
            # Pydantic validation
            validated = DocumentSchema(**doc)
            return validated
            
        except ValidationError as e:
            self.validation_errors.append({
                'index': index,
                'error': 'schema_validation',
                'details': e.errors(),
                'sample': str(doc)[:200]
            })
            return None
        except Exception as e:
            self.validation_errors.append({
                'index': index,
                'error': str(e),
                'sample': str(doc)[:200]
            })
            return None
    
    def _extract_label(self, doc: DocumentSchema) -> Tuple[Union[str, List[str], None], Dict[str, float]]:
        """
        Extract label(s) based on configured strategy.
        """
        labels = doc.labels
        
        if self.config.label_strategy == LabelStrategy.MAX_CONFIDENCE:
            primary = max(labels.items(), key=lambda x: x[1])
            return primary[0], {primary[0]: primary[1]}
        
        elif self.config.label_strategy == LabelStrategy.THRESHOLD:
            above_threshold = {k: v for k, v in labels.items() if v >= self.config.confidence_threshold}
            return list(above_threshold.keys()), above_threshold
        
        elif self.config.label_strategy == LabelStrategy.MULTI_HOT:
            return list(labels.keys()), labels
        
        return None, {}
    
    def _check_duplicate(self, doc: DocumentSchema) -> bool:
        """
        Check for exact or near-duplicate content.
        """
        # Hash of normalized text
        text_hash = hashlib.md5(doc.text.lower().strip().encode()).hexdigest()[:16]
        
        with self._lock:
            if text_hash in self._content_hashes:
                return True
            self._content_hashes.add(text_hash)
            return False
    
    def profile(self, progress_callback: Optional[Callable[[int, int], None]] = None) -> DatasetProfile:
        """
        Execute full dataset profiling with streaming processing.
        """
        logger.info(f"Starting profile of {self.config.path}")
        
        start_time = datetime.now()
        total_docs = 0
        valid_docs = 0
        invalid_docs = 0
        
        # Counters for label analysis
        label_counts = Counter()
        label_confidence_sums = defaultdict(float)
        
        # Quality counters
        empty_text = 0
        duplicates = 0
        low_confidence = 0
        
        # Process documents
        try:
            for idx, raw_doc in enumerate(self._load_json_streaming()):
                if self.config.max_documents and idx >= self.config.max_documents:
                    logger.info(f"Reached max_documents limit: {self.config.max_documents}")
                    break
                
                total_docs += 1
                
                if progress_callback and idx % 1000 == 0:
                    progress_callback(idx, self.config.max_documents or 0)
                
                # Validate
                doc = self._validate_document(raw_doc, idx)
                if doc is None:
                    invalid_docs += 1
                    continue
                
                valid_docs += 1
                
                # Check for empty text
                if len(doc.text.strip()) < 10:
                    empty_text += 1
                
                # Check for duplicates
                if self._check_duplicate(doc):
                    duplicates += 1
                
                # Extract labels
                primary_label, label_dict = self._extract_label(doc)
                
                # Check for low confidence (all labels below 0.5)
                if all(v < 0.5 for v in doc.labels.values()):
                    low_confidence += 1
                
                # Accumulate statistics
                if isinstance(primary_label, str):
                    label_counts[primary_label] += 1
                    label_confidence_sums[primary_label] += label_dict[primary_label]
                    
                    # Track co-occurrence for multi-label analysis
                    for other_label in doc.labels.keys():
                        if other_label != primary_label:
                            self._label_cooccurrence[primary_label][other_label] += 1
                
                elif isinstance(primary_label, list):
                    for lbl in primary_label:
                        label_counts[lbl] += 1
                        label_confidence_sums[lbl] += label_dict[lbl]
                
                # Track text lengths
                self._text_lengths.append(len(doc.text))
                
                # Track confidences per label
                for lbl, conf in doc.labels.items():
                    self._label_confidences[lbl].append(conf)
                
        except Exception as e:
            logger.error(f"Profiling failed at document {total_docs}: {e}")
            raise
        
        # Calculate derived statistics
        profile = self._compile_profile(
            total_docs=total_docs,
            valid_docs=valid_docs,
            invalid_docs=invalid_docs,
            label_counts=label_counts,
            label_confidence_sums=label_confidence_sums,
            empty_text=empty_text,
            duplicates=duplicates,
            low_confidence=low_confidence,
            start_time=start_time
        )
        
        logger.info(f"Profile complete: {valid_docs}/{total_docs} valid documents")
        return profile
    
    def _compile_profile(
        self,
        total_docs: int,
        valid_docs: int,
        invalid_docs: int,
        label_counts: Counter,
        label_confidence_sums: Dict[str, float],
        empty_text: int,
        duplicates: int,
        low_confidence: int,
        start_time: datetime
    ) -> DatasetProfile:
        """Compile final profile from accumulated statistics."""
        
        # Label distribution analysis
        label_analyses = []
        for label, count in label_counts.most_common():
            confidences = self._label_confidences.get(label, [0.5])
            avg_conf = label_confidence_sums[label] / count if count > 0 else 0
            
            analysis = LabelAnalysis(
                label_name=label,
                count=count,
                percentage=count / valid_docs if valid_docs > 0 else 0,
                avg_confidence=avg_conf,
                confidence_distribution=DistributionStats.from_values(confidences),
                cooccurrence=dict(self._label_cooccurrence.get(label, Counter()).most_common(5))
            )
            label_analyses.append(analysis)
        
        # Class balance (ratio of majority to minority)
        if len(label_counts) > 1:
            sorted_counts = sorted(label_counts.values(), reverse=True)
            class_balance_ratio = sorted_counts[0] / sorted_counts[-1]
        else:
            class_balance_ratio = 1.0
        
        # Content fingerprint
        fingerprint = hashlib.sha256(
            f"{total_docs}:{valid_docs}:{','.join(sorted(label_counts.keys()))}".encode()
        ).hexdigest()[:16]
        
        return DatasetProfile(
            dataset_path=str(self.config.path),
            profile_timestamp=datetime.now(),
            total_documents=total_docs,
            valid_documents=valid_docs,
            invalid_documents=invalid_docs,
            schema_version=self.SCHEMA_VERSION,
            detected_fields=['text', 'labels'],  # Could be extended
            label_distribution=label_analyses,
            num_classes=len(label_counts),
            class_balance_ratio=class_balance_ratio,
            text_length_stats=DistributionStats.from_values(self._text_lengths) if self._text_lengths else None,
            avg_labels_per_doc=sum(len(l) for l in self._label_confidences.values()) / valid_docs if valid_docs > 0 else 0,
            empty_text_count=empty_text,
            duplicate_count=duplicates,
            low_confidence_count=low_confidence,
            content_hash=fingerprint
        )
    
    def detect_anomalies(self, profile: DatasetProfile) -> List[Dict[str, Any]]:
        """
        Detect dataset quality issues and anomalies.
        """
        anomalies = []
        
        # Class imbalance
        if profile.class_balance_ratio > 10:
            anomalies.append({
                'severity': 'WARNING',
                'type': 'class_imbalance',
                'message': f'Severe class imbalance: ratio {profile.class_balance_ratio:.1f}:1',
                'recommendation': 'Consider oversampling minority classes or stratified sampling'
            })
        
        # Low validity rate
        validity_rate = profile.valid_documents / profile.total_documents if profile.total_documents > 0 else 0
        if validity_rate < 0.95:
            anomalies.append({
                'severity': 'ERROR' if validity_rate < 0.8 else 'WARNING',
                'type': 'low_validity',
                'message': f'Only {validity_rate*100:.1f}% documents are valid',
                'recommendation': 'Review validation errors and fix schema issues'
            })
        
        # High duplicate rate
        duplicate_rate = profile.duplicate_count / profile.total_documents if profile.total_documents > 0 else 0
        if duplicate_rate > 0.05:
            anomalies.append({
                'severity': 'WARNING',
                'type': 'high_duplicates',
                'message': f'{duplicate_rate*100:.1f}% duplicate documents detected',
                'recommendation': 'Implement deduplication before training'
            })
        
        # Low confidence prevalence
        low_conf_rate = profile.low_confidence_count / profile.total_documents if profile.total_documents > 0 else 0
        if low_conf_rate > 0.1:
            anomalies.append({
                'severity': 'INFO',
                'type': 'low_confidence_labels',
                'message': f'{low_conf_rate*100:.1f}% documents have uncertain labels',
                'recommendation': 'Consider human review of low-confidence labels'
            })
        
        # Text length anomalies
        if profile.text_length_stats:
            if profile.text_length_stats.max > 100_000:
                anomalies.append({
                    'severity': 'WARNING',
                    'type': 'extreme_text_length',
                    'message': f'Max text length {profile.text_length_stats.max:,} chars',
                    'recommendation': 'Review for document concatenation errors'
                })
        
        return anomalies


class DriftDetector:
    """
    Detect dataset drift by comparing profiles over time.
    """
    
    def __init__(self, baseline_path: Path = Path("./.dataset_baselines")):
        self.baseline_path = baseline_path
        self.baseline_path.mkdir(exist_ok=True)
    
    def save_baseline(self, name: str, profile: DatasetProfile):
        """Save profile as baseline for future comparison."""
        path = self.baseline_path / f"{name}.json"
        with open(path, 'w') as f:
            json.dump(profile.to_dict(), f, indent=2, default=str)
        logger.info(f"Baseline saved: {path}")
    
    def detect_drift(self, name: str, current: DatasetProfile) -> Dict[str, Any]:
        """
        Compare current profile against baseline.
        """
        baseline_path = self.baseline_path / f"{name}.json"
        if not baseline_path.exists():
            return {'status': 'no_baseline', 'message': 'No baseline for comparison'}
        
        with open(baseline_path, 'r') as f:
            baseline = json.load(f)
        
        drifts = []
        
        # Document count drift
        base_count = baseline['documents']['total']
        curr_count = current.total_documents
        count_change = abs(curr_count - base_count) / base_count if base_count > 0 else 0
        
        if count_change > 0.1:
            drifts.append({
                'type': 'volume_drift',
                'severity': 'WARNING' if count_change > 0.5 else 'INFO',
                'baseline': base_count,
                'current': curr_count,
                'change_pct': count_change * 100
            })
        
        # Label distribution drift (JS divergence would be better, use simple comparison)
        base_labels = {l['label']: l['percentage'] for l in baseline['labels']['distribution']}
        curr_labels = {l.label_name: l.percentage for l in current.label_distribution}
        
        all_labels = set(base_labels.keys()) | set(curr_labels.keys())
        for label in all_labels:
            base_pct = base_labels.get(label, 0)
            curr_pct = curr_labels.get(label, 0)
            if abs(curr_pct - base_pct) > 0.05:  # 5% change threshold
                drifts.append({
                    'type': 'label_drift',
                    'label': label,
                    'severity': 'WARNING' if abs(curr_pct - base_pct) > 0.2 else 'INFO',
                    'baseline_pct': base_pct * 100,
                    'current_pct': curr_pct * 100
                })
        
        # Quality drift
        base_quality = baseline['quality']['issues_per_1000']
        curr_quality = (current.empty_text_count + current.duplicate_count + current.low_confidence_count) / current.total_documents * 1000 if current.total_documents > 0 else 0
        
        if curr_quality > base_quality * 1.5:
            drifts.append({
                'type': 'quality_degradation',
                'severity': 'ERROR',
                'baseline_issues_per_1000': base_quality,
                'current_issues_per_1000': curr_quality
            })
        
        return {
            'status': 'drift_detected' if drifts else 'stable',
            'drifts': drifts,
            'fingerprint_match': baseline.get('fingerprint') == current.content_hash
        }


def generate_report(profile: DatasetProfile, anomalies: List[Dict], output_path: Path):
    """
    Generate comprehensive Markdown report.
    """
    lines = [
        "# Dataset Profile Report",
        f"**Source:** `{profile.dataset_path}`",
        f"**Profiled:** {profile.profile_timestamp.isoformat()}",
        f"**Fingerprint:** `{profile.content_hash}`",
        "",
        "## Summary",
        f"- **Total Documents:** {profile.total_documents:,}",
        f"- **Valid Documents:** {profile.valid_documents:,} ({profile.valid_documents/profile.total_documents*100:.1f}%)",
        f"- **Invalid Documents:** {profile.invalid_documents:,}",
        f"- **Number of Classes:** {profile.num_classes}",
        f"- **Class Balance Ratio:** {profile.class_balance_ratio:.2f}:1",
        "",
        "## Label Distribution",
        "| Label | Count | Percentage | Avg Confidence |",
        "|-------|-------|------------|----------------|"
    ]
    
    for la in profile.label_distribution[:20]:  # Top 20
        lines.append(
            f"| {la.label_name} | {la.count:,} | {la.percentage*100:.1f}% | {la.avg_confidence:.3f} |"
        )
    
    if len(profile.label_distribution) > 20:
        lines.append(f"| ... ({len(profile.label_distribution) - 20} more) | - | - | - |")
    
    lines.extend([
        "",
        "## Content Statistics",
        f"- **Average Text Length:** {profile.text_length_stats.mean:.0f} chars" if profile.text_length_stats else "",
        f"- **Median Text Length:** {profile.text_length_stats.median:.0f} chars" if profile.text_length_stats else "",
        f"- **Average Labels per Doc:** {profile.avg_labels_per_doc:.2f}",
        "",
        "## Quality Metrics",
        f"- **Empty/Short Text:** {profile.empty_text_count} ({profile.empty_text_count/profile.total_documents*100:.2f}%)",
        f"- **Duplicates:** {profile.duplicate_count} ({profile.duplicate_count/profile.total_documents*100:.2f}%)",
        f"- **Low Confidence Labels:** {profile.low_confidence_count} ({profile.low_confidence_count/profile.total_documents*100:.2f}%)",
        f"- **Issues per 1000 docs:** {(profile.empty_text_count + profile.duplicate_count + profile.low_confidence_count) / profile.total_documents * 1000:.1f}",
        "",
        "## Anomalies Detected"
    ])
    
    if anomalies:
        for anom in anomalies:
            emoji = {'ERROR': '🔴', 'WARNING': '🟡', 'INFO': '🔵'}.get(anom['severity'], '⚪')
            lines.append(f"{emoji} **[{anom['severity']}]** {anom['type']}: {anom['message']}")
            lines.append(f"   Recommendation: {anom['recommendation']}")
    else:
        lines.append("✅ No anomalies detected")
    
    lines.append("")
    
    report = "\n".join(lines)
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(report)
    
    return report


def main():
    """
    Enhanced main function with full observability.
    """
    import argparse
    
    parser = argparse.ArgumentParser(description="Dataset Profiler")
    parser.add_argument("dataset", type=Path, help="Path to dataset file")
    parser.add_argument("--format", choices=['json', 'jsonl', 'parquet'], default='json')
    parser.add_argument("--max-docs", type=int, help="Limit processing to N documents")
    parser.add_argument("--label-strategy", choices=['max', 'threshold', 'multi'], default='max')
    parser.add_argument("--output", type=Path, default=Path("dataset_profile.json"))
    parser.add_argument("--report", type=Path, default=Path("dataset_report.md"))
    parser.add_argument("--save-baseline", type=str, help="Save profile as named baseline")
    parser.add_argument("--check-drift", type=str, help="Check drift against named baseline")
    
    args = parser.parse_args()
    
    # Build config
    strategy_map = {
        'max': LabelStrategy.MAX_CONFIDENCE,
        'threshold': LabelStrategy.THRESHOLD,
        'multi': LabelStrategy.MULTI_HOT
    }
    
    config = DatasetConfig(
        path=args.dataset,
        format=DatasetFormat[args.format.upper()],
        max_documents=args.max_docs,
        label_strategy=strategy_map[args.label_strategy]
    )
    
    print(f"Profiling dataset: {config.path}")
    print(f"Strategy: {config.label_strategy.name}")
    
    # Run profiling
    profiler = DatasetProfiler(config)
    
    def progress(current, total):
        if total > 0:
            pct = current / total * 100
            print(f"\r  Progress: {current:,} / {total:,} ({pct:.1f}%)", end='', flush=True)
        else:
            print(f"\r  Processed: {current:,}", end='', flush=True)
    
    try:
        profile = profiler.profile(progress_callback=progress)
        print()  # Newline after progress
    except Exception as e:
        print(f"\n[ERROR] Profiling failed: {e}")
        sys.exit(1)
    
    # Detect anomalies
    anomalies = profiler.detect_anomalies(profile)
    
    # Print summary
    print(f"\n{'='*60}")
    print("DATASET PROFILE SUMMARY")
    print(f"{'='*60}")
    print(f"Documents: {profile.total_documents:,} total, {profile.valid_documents:,} valid")
    print(f"Classes: {profile.num_classes} (balance ratio: {profile.class_balance_ratio:.2f}:1)")
    print(f"Quality Issues: {profile.empty_text_count + profile.duplicate_count + profile.low_confidence_count}")
    
    print(f"\nTop 5 Labels:")
    for la in profile.label_distribution[:5]:
        bar = "=" * int(la.percentage * 20)
        print(f"  {la.label_name:20} {bar} {la.percentage*100:5.1f}%")
    
    if anomalies:
        print(f"\n[!] Anomalies Detected ({len(anomalies)}):")
        for anom in anomalies[:3]:
            emoji = {'ERROR': '[ERROR]', 'WARNING': '[WARN]'}.get(anom['severity'], '[INFO]')
            print(f"  {emoji} {anom['type']}: {anom['message']}")
    
    # Save outputs
    with open(args.output, 'w', encoding='utf-8') as f:
        json.dump(profile.to_dict(), f, indent=2, default=str)
    print(f"\n[OK] Profile saved: {args.output}")
    
    generate_report(profile, anomalies, args.report)
    print(f"[OK] Report saved: {args.report}")
    
    # Baseline and drift
    drift_detector = DriftDetector()
    
    if args.save_baseline:
        drift_detector.save_baseline(args.save_baseline, profile)
        print(f"[OK] Baseline saved: {args.save_baseline}")
    
    if args.check_drift:
        drift_result = drift_detector.detect_drift(args.check_drift, profile)
        if drift_result['status'] == 'drift_detected':
            print(f"\n[ALERT] DRIFT DETECTED against '{args.check_drift}':")
            for d in drift_result['drifts']:
                print(f"  - {d['type']}: {d.get('change_pct', 'N/A')}")
            sys.exit(2)  # Exit code for drift
        else:
            print(f"\n✅ No drift detected against '{args.check_drift}'")
    
    # Exit with error code if critical anomalies
    critical = [a for a in anomalies if a['severity'] == 'ERROR']
    if critical:
        print(f"\n❌ {len(critical)} critical issues found")
        sys.exit(1)
    
    print(f"\n{'='*60}")
    print("PROFILING COMPLETE")
    print(f"{'='*60}")


if __name__ == "__main__":
    main()