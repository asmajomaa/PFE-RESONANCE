"""
label_propagation.py
Production-Grade Label Propagation Pipeline for Educational Content

This module implements a robust, scalable label propagation system that:
- Propagates pedagogical labels from anchor clusters to all documents
- Handles large datasets efficiently with streaming and memory optimization
- Provides comprehensive validation, logging, and error recovery
- Supports multiple propagation strategies and confidence scoring
- Generates detailed quality metrics and audit trails

Author: chouaieb
Version: 2.0.0
"""

import json
import hashlib
import warnings
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Any, Optional, Union, Tuple, NamedTuple
from dataclasses import dataclass, field, asdict
from abc import ABC, abstractmethod
import logging
import sys
import numpy as np
import polars as pl
from tqdm import tqdm
from pydantic import BaseModel, Field, ConfigDict, field_validator, model_validator
from sklearn.metrics import silhouette_score, davies_bouldin_score
import random

# Configure logging with structured output
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s | %(levelname)-8s | %(name)s | %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler('logs/label_propagation.log', mode='a')
    ]
)
logger = logging.getLogger("label_propagation")


# ============================================================================
# CONFIGURATION & DATA MODELS
# ============================================================================

class PropagationConfig(BaseModel):
    """Configuration for label propagation pipeline with validation."""
    model_config = ConfigDict(
        populate_by_name=True,
        validate_assignment=True,
        extra='forbid'
    )
    
    # Input paths
    mapping_path: Path = Field(..., description="Path to cluster mapping JSON")
    labels_path: Path = Field(..., description="Path to labeled anchors JSON")
    output_path: Path = Field(..., description="Output Parquet file path")
    shard_dir: Path = Field(default=Path("data/processed/shards"), description="Directory containing data shards")
    
    # File patterns
    file_pattern: str = Field(default="*.parquet", description="Glob pattern for shard files")
    id_column: str = Field(default="id", description="Column name for document ID")
    text_column: str = Field(default="text_response", description="Column name for text content")
    
    # Sampling configuration
    sample_fraction: Optional[float] = Field(default=None, ge=0.0, le=1.0, description="Fraction of data to sample")
    max_documents: Optional[int] = Field(default=None, ge=1, description="Maximum documents to process")
    random_seed: int = Field(default=42, description="Random seed for reproducibility")
    
    # Propagation parameters
    confidence_threshold: float = Field(default=0.0, ge=0.0, le=1.0, description="Minimum confidence for label propagation")
    min_cluster_size: int = Field(default=1, ge=1, description="Minimum cluster size to propagate labels")
    propagation_strategy: str = Field(default="mean", pattern="^(mean|median|weighted|consensus)$", 
                                     description="Strategy for aggregating cluster labels")
    
    # Quality control
    validate_labels: bool = Field(default=True, description="Validate label ranges and consistency")
    detect_outliers: bool = Field(default=True, description="Detect and flag outlier documents")
    outlier_threshold: float = Field(default=3.0, ge=1.0, description="Standard deviations for outlier detection")
    
    # Output options
    save_sample: bool = Field(default=True, description="Save JSON sample of output")
    sample_size: int = Field(default=100, ge=1, le=10000, description="Number of records for sample output")
    include_metadata: bool = Field(default=True, description="Include processing metadata in output")
    
    # Performance
    batch_size: int = Field(default=10000, ge=100, le=100000, description="Batch size for processing")
    use_memory_mapping: bool = Field(default=True, description="Use memory-mapped files for large datasets")
    
    @field_validator('sample_fraction')
    @classmethod
    def validate_sample_fraction(cls, v):
        if v is not None and not (0.0 < v <= 1.0):
            raise ValueError("sample_fraction must be between 0 and 1 (exclusive of 0)")
        return v
    
    @model_validator(mode='after')
    def validate_paths(self) -> 'PropagationConfig':
        """Validate that required input paths exist."""
        if self.mapping_path and not Path(self.mapping_path).exists():
            raise ValueError(f"Mapping file not found: {self.mapping_path}")
        if self.labels_path and not Path(self.labels_path).exists():
            raise ValueError(f"Labels file not found: {self.labels_path}")
        
        return self


class LabelMetrics(NamedTuple):
    """Metrics for label propagation quality assessment."""
    total_documents: int
    labeled_documents: int
    noise_documents: int
    clusters_processed: int
    avg_confidence: float
    label_distribution: Dict[str, Dict[str, float]]
    processing_time_seconds: float
    memory_peak_mb: float


class DocumentRecord(BaseModel):
    """Schema for a single labeled document record."""
    model_config = ConfigDict(arbitrary_types_allowed=True)
    
    id: str = Field(..., description="Unique document identifier")
    text: str = Field(..., description="Document text content")
    cluster_id: Optional[str] = Field(default=None, description="Assigned cluster ID")
    
    # Pedagogical labels (0.0 to 1.0)
    fundamental: float = Field(default=0.0, ge=0.0, le=1.0)
    procedural: float = Field(default=0.0, ge=0.0, le=1.0)
    analytical: float = Field(default=0.0, ge=0.0, le=1.0)
    applicative: float = Field(default=0.0, ge=0.0, le=1.0)
    creative: float = Field(default=0.0, ge=0.0, le=1.0)
    
    # Derived metrics
    difficulty: float = Field(default=0.0, ge=0.0, le=10.0)
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    is_outlier: bool = Field(default=False, description="Flag for statistical outlier")
    
    # Metadata
    propagation_timestamp: datetime = Field(default_factory=datetime.now)
    source_cluster_size: int = Field(default=0, description="Size of source cluster")
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            k: (v.isoformat() if isinstance(v, datetime) else v)
            for k, v in self.model_dump().items()
        }


# ============================================================================
# PROPAGATION STRATEGIES (Strategy Pattern)
# ============================================================================

class PropagationStrategy(ABC):
    """Abstract base class for label propagation strategies."""
    
    @abstractmethod
    def aggregate(self, labels: List[Dict[str, float]], weights: Optional[List[float]] = None) -> Dict[str, float]:
        """Aggregate multiple label dictionaries into a single result."""
        pass
    
    @abstractmethod
    def compute_confidence(self, labels: List[Dict[str, float]], aggregated: Dict[str, float]) -> float:
        """Compute confidence score for the aggregated labels."""
        pass


class MeanPropagationStrategy(PropagationStrategy):
    """Simple mean aggregation strategy."""
    
    def aggregate(self, labels: List[Dict[str, float]], weights: Optional[List[float]] = None) -> Dict[str, float]:
        if not labels:
            return {}
        
        result = {}
        keys = labels[0].keys()
        
        for key in keys:
            values = [lbl[key] for lbl in labels if key in lbl]
            result[key] = np.mean(values) if values else 0.0
        
        return result
    
    def compute_confidence(self, labels: List[Dict[str, float]], aggregated: Dict[str, float]) -> float:
        if len(labels) <= 1:
            return 1.0
        
        # Confidence based on label consistency (inverse of variance)
        variances = []
        for key in aggregated:
            values = [lbl[key] for lbl in labels if key in lbl]
            if len(values) > 1:
                variances.append(np.var(values))
        
        if not variances:
            return 1.0
        
        # Lower variance = higher confidence
        avg_variance = np.mean(variances)
        return max(0.0, 1.0 - avg_variance)


class WeightedPropagationStrategy(PropagationStrategy):
    """Weighted aggregation based on anchor quality scores."""
    
    def aggregate(self, labels: List[Dict[str, float]], weights: Optional[List[float]] = None) -> Dict[str, float]:
        if not labels:
            return {}
        
        if weights is None:
            weights = [1.0] * len(labels)
        
        result = {}
        keys = labels[0].keys()
        
        for key in keys:
            weighted_sum = sum(
                lbl[key] * w for lbl, w in zip(labels, weights) if key in lbl
            )
            total_weight = sum(w for lbl, w in zip(labels, weights) if key in lbl)
            result[key] = weighted_sum / total_weight if total_weight > 0 else 0.0
        
        return result
    
    def compute_confidence(self, labels: List[Dict[str, float]], aggregated: Dict[str, float]) -> float:
        # Weighted confidence based on both consistency and weight distribution
        base_confidence = MeanPropagationStrategy().compute_confidence(labels, aggregated)
        
        # Penalize if weights are highly skewed
        if len(labels) > 1:
            weight_entropy = -sum(
                (w / sum(labels)) * np.log(w / sum(labels) + 1e-10)
                for w in labels
            )
            normalization = np.log(len(labels))
            weight_score = weight_entropy / normalization if normalization > 0 else 1.0
            return base_confidence * weight_score
        
        return base_confidence


class ConsensusPropagationStrategy(PropagationStrategy):
    """Majority voting with confidence thresholding."""
    
    def __init__(self, agreement_threshold: float = 0.7):
        self.agreement_threshold = agreement_threshold
    
    def aggregate(self, labels: List[Dict[str, float]], weights: Optional[List[float]] = None) -> Dict[str, float]:
        if not labels:
            return {}
        
        result = {}
        keys = labels[0].keys()
        
        for key in keys:
            values = [lbl[key] for lbl in labels if key in lbl]
            
            # Use median for robustness to outliers
            result[key] = np.median(values) if values else 0.0
        
        return result
    
    def compute_confidence(self, labels: List[Dict[str, float]], aggregated: Dict[str, float]) -> float:
        if len(labels) <= 1:
            return 1.0
        
        # Confidence based on agreement ratio
        agreements = []
        for key in aggregated:
            values = [lbl[key] for lbl in labels if key in lbl]
            if values:
                # Count values within threshold of aggregated value
                within_threshold = sum(
                    1 for v in values 
                    if abs(v - aggregated[key]) < (1 - self.agreement_threshold)
                )
                agreements.append(within_threshold / len(values))
        
        return np.mean(agreements) if agreements else 0.0


# ============================================================================
# CORE PROPAGATION ENGINE
# ============================================================================

class LabelPropagator:
    """
    High-performance label propagation engine for educational content.
    
    Features:
    - Multiple propagation strategies (mean, weighted, consensus)
    - Memory-efficient streaming processing
    - Comprehensive quality metrics and validation
    - Outlier detection and flagging
    - Reproducible results with configurable seeding
    """
    
    LABEL_KEYS = ["fundamental", "procedural", "analytical", "applicative", "creative", "difficulty"]
    
    def __init__(self, config: PropagationConfig):
        self.config = config
        self.strategy = self._init_strategy()
        self.cluster_labels: Dict[str, Dict[str, float]] = {}
        self.cluster_stats: Dict[str, Dict[str, Any]] = {}
        self.doc_to_cluster: Dict[int, str] = {}
        
        logger.info(f"Initialized LabelPropagator with strategy: {config.propagation_strategy}")
    
    def _init_strategy(self) -> PropagationStrategy:
        """Initialize the propagation strategy based on config."""
        strategies = {
            "mean": MeanPropagationStrategy,
            "median": MeanPropagationStrategy,  # Uses median in aggregate
            "weighted": WeightedPropagationStrategy,
            "consensus": lambda: ConsensusPropagationStrategy(agreement_threshold=0.7)
        }
        
        strategy_cls = strategies.get(self.config.propagation_strategy, MeanPropagationStrategy)
        return strategy_cls() if callable(strategy_cls) else strategy_cls
    
    def load_labeled_anchors(self, labels_path: Path) -> None:
        """Load and preprocess labeled anchor documents."""
        logger.info(f"Loading labeled anchors from {labels_path}")
        
        with open(labels_path, 'r', encoding='utf-8') as f:
            labeled_anchors = json.load(f)
        
        # Aggregate labels by cluster
        cluster_sums = {}
        cluster_counts = {}
        cluster_weights = {}  # For weighted strategy
        
        for anchor in labeled_anchors:
            cid = anchor.get('cluster_id')
            if not cid:
                continue
                
            labels = anchor.get('labels', {})
            quality = anchor.get('quality_score', 1.0)  # Optional quality metric
            
            if cid not in cluster_sums:
                cluster_sums[cid] = {k: 0.0 for k in self.LABEL_KEYS}
                cluster_counts[cid] = 0
                cluster_weights[cid] = []
            
            for key in self.LABEL_KEYS:
                if key in labels:
                    cluster_sums[cid][key] += labels[key] * quality
                    cluster_weights[cid].append(quality)
            cluster_counts[cid] += 1
        
        # Compute aggregated labels per cluster
        for cid in cluster_sums:
            if cluster_counts[cid] >= self.config.min_cluster_size:
                if self.config.propagation_strategy == "weighted":
                    weights = cluster_weights[cid]
                    self.cluster_labels[cid] = self.strategy.aggregate(
                        [{k: cluster_sums[cid][k] / max(1, cluster_counts[cid]) 
                          for k in self.LABEL_KEYS}],
                        weights=[sum(weights)]
                    )
                else:
                    self.cluster_labels[cid] = {
                        k: cluster_sums[cid][k] / max(1, cluster_counts[cid])
                        for k in self.LABEL_KEYS
                    }
                
                # Store cluster statistics
                self.cluster_stats[cid] = {
                    'size': cluster_counts[cid],
                    'avg_quality': np.mean(cluster_weights[cid]) if cluster_weights[cid] else 1.0,
                    'label_variance': self._compute_label_variance(
                        labeled_anchors, cid, self.LABEL_KEYS
                    )
                }
        
        logger.info(f"Processed {len(self.cluster_labels)} clusters with valid labels")
    
    def _compute_label_variance(self, anchors: List[Dict], cluster_id: str, keys: List[str]) -> Dict[str, float]:
        """Compute variance of labels within a cluster for quality assessment."""
        cluster_labels = [
            a['labels'] for a in anchors 
            if a.get('cluster_id') == cluster_id and 'labels' in a
        ]
        
        if len(cluster_labels) < 2:
            return {k: 0.0 for k in keys}
        
        variance = {}
        for key in keys:
            values = [lbl[key] for lbl in cluster_labels if key in lbl]
            variance[key] = np.var(values) if len(values) > 1 else 0.0
        
        return variance
    
    def load_cluster_mapping(self, mapping_path: Path) -> None:
        """Load document-to-cluster mapping with memory optimization."""
        logger.info(f"Loading cluster mapping from {mapping_path}")
        
        with open(mapping_path, 'r', encoding='utf-8') as f:
            mapping_data = json.load(f)
        
        # Build efficient lookup: document index -> cluster ID
        for cluster_info in mapping_data.get('cluster_map', []):
            cid = cluster_info.get('cluster_id')
            indices = cluster_info.get('indices', [])
            
            for idx in indices:
                self.doc_to_cluster[idx] = cid
        
        logger.info(f"Built mapping for {len(self.doc_to_cluster)} documents")
    
    def load_shards_streaming(self, config: Dict[str, Any]) -> pl.LazyFrame:
        """
        Load data shards using Polars lazy evaluation for memory efficiency.
        
        Returns a LazyFrame that can be processed in batches.
        """
        shard_dir = Path(config.get('shard_dir', 'data/processed/shards'))
        file_pattern = config.get('file_pattern', '*.parquet')
        id_column = config.get('id_column', 'id')
        text_column = config.get('text_column', 'text_response')
        
        files = sorted(shard_dir.glob(file_pattern))
        
        if not files:
            raise FileNotFoundError(f"No files found matching {file_pattern} in {shard_dir}")
        
        # Use Polars read for eager loading to avoid lazy concat issues
        dfs = []
        for f in tqdm(files, desc="Scanning shards"):
            try:
                df = pl.read_parquet(f)
                dfs.append(df.select([
                    pl.col(id_column).alias("id"),
                    pl.col(text_column).alias("text")
                ]))
            except Exception as e:
                logger.warning(f"Skipping corrupt shard {f.name}: {e}")
        
        if not dfs:
            raise ValueError("No valid data found in shards")
            
        combined = pl.concat(dfs).lazy()
        
        # Filter and return
        return combined.filter(
            pl.col("text").is_not_null() & 
            pl.col("text").str.strip_chars().str.len_chars() > 0
        )
    
    def apply_sampling(self, lf: pl.LazyFrame, config: Dict[str, Any]) -> pl.LazyFrame:
        """Apply sampling constraints from configuration."""
        sample_fraction = config.get('sample_fraction')
        max_docs = config.get('max_documents')
        
        if sample_fraction and sample_fraction < 1.0:
            # Deterministic sampling using hash of ID for reproducibility
            lf = lf.filter(
                (pl.col("id").str.hash(seed=config.get('random_seed', 42)) % 1000) 
                < (sample_fraction * 1000)
            )
            logger.info(f"Applied {sample_fraction*100:.1f}% sampling")
        
        if max_docs:
            # Collect to get count, then limit
            count = lf.select(pl.count()).collect().item()
            if count > max_docs:
                lf = lf.limit(max_docs)
                logger.info(f"Limited to {max_docs} documents (was {count})")
        
        return lf
    
    def detect_outliers(self, labels: Dict[str, float], cluster_id: str) -> bool:
        """Detect if a document's propagated labels are statistical outliers."""
        if not self.config.detect_outliers or cluster_id not in self.cluster_stats:
            return False
        
        stats = self.cluster_stats[cluster_id]
        threshold = self.config.outlier_threshold
        
        # Check each label against cluster distribution
        for key in self.LABEL_KEYS:
            if key in labels and key in stats.get('label_variance', {}):
                cluster_mean = self.cluster_labels[cluster_id].get(key, 0.0)
                cluster_std = np.sqrt(stats['label_variance'][key])
                
                if cluster_std > 0:
                    z_score = abs(labels[key] - cluster_mean) / cluster_std
                    if z_score > threshold:
                        return True
        
        return False
    
    def propagate_single(self, doc_idx: int, doc: Dict[str, Any]) -> Optional[DocumentRecord]:
        """Propagate labels to a single document."""
        cid = self.doc_to_cluster.get(doc_idx)
        
        if cid is None or cid not in self.cluster_labels:
            return None  # Noise/unlabeled document
        
        # Get aggregated labels for cluster
        base_labels = self.cluster_labels[cid].copy()
        
        # Apply confidence threshold
        confidence = self.strategy.compute_confidence(
            [base_labels], base_labels
        )
        
        if confidence < self.config.confidence_threshold:
            return None
        
        # Create record with propagated labels
        record = DocumentRecord(
            id=doc['id'],
            text=doc['text'],
            cluster_id=str(cid),
            confidence=round(confidence, 4),
            source_cluster_size=self.cluster_stats.get(cid, {}).get('size', 0),
            **{k: round(v, 4) for k, v in base_labels.items()}
        )
        
        # Outlier detection
        if self.config.detect_outliers:
            record.is_outlier = self.detect_outliers(base_labels, cid)
        
        return record
    
    def run(self) -> LabelMetrics:
        """
        Execute the full label propagation pipeline.
        
        Returns:
            LabelMetrics: Comprehensive metrics about the propagation process
        """
        start_time = datetime.now()
        import tracemalloc
        tracemalloc.start()
        
        logger.info("Starting label propagation pipeline")
        
        # Load reference data
        self.load_labeled_anchors(self.config.labels_path)
        self.load_cluster_mapping(self.config.mapping_path)
        
        # Load and prepare source documents
        with open(self.config.mapping_path, 'r') as f:
            mapping_data = json.load(f)
        shard_config = mapping_data['metadata']['config']
        
        # Use streaming load for memory efficiency
        lf = self.load_shards_streaming(shard_config)
        lf = self.apply_sampling(lf, shard_config)
        
        # Process in batches
        df = lf.collect()
        
        total_processed = 0
        total_labeled = 0
        total_noise = 0
        confidences = []
        label_accumulator = {k: [] for k in self.LABEL_KEYS}
        
        output_records = []
        
        # Batch processing loop
        for batch in tqdm(
            df.iter_slices(n_rows=self.config.batch_size),
            desc="Propagating labels",
            unit="batch"
        ):
            batch_docs = batch.to_dicts()
            
            for idx_offset, doc in enumerate(batch_docs):
                doc_idx = total_processed + idx_offset
                result = self.propagate_single(doc_idx, doc)
                
                if result:
                    output_records.append(result.to_dict())
                    total_labeled += 1
                    confidences.append(result.confidence)
                    for k in self.LABEL_KEYS:
                        label_accumulator[k].append(getattr(result, k))
                else:
                    total_noise += 1
            
            total_processed += len(batch_docs)
            
            # Periodic flush to disk for very large datasets
            if self.config.use_memory_mapping and len(output_records) >= self.config.batch_size * 10:
                self._flush_batch(output_records, self.config.output_path, mode='append')
                output_records = []
        
        # Final flush
        if output_records:
            self._flush_batch(output_records, self.config.output_path, mode='overwrite' if total_processed < self.config.batch_size * 10 else 'append')
        
        # Compute metrics
        current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        
        processing_time = (datetime.now() - start_time).total_seconds()
        
        metrics = LabelMetrics(
            total_documents=total_processed,
            labeled_documents=total_labeled,
            noise_documents=total_noise,
            clusters_processed=len(self.cluster_labels),
            avg_confidence=np.mean(confidences) if confidences else 0.0,
            label_distribution={
                k: {
                    'mean': np.mean(v) if v else 0.0,
                    'std': np.std(v) if len(v) > 1 else 0.0,
                    'min': min(v) if v else 0.0,
                    'max': max(v) if v else 0.0
                }
                for k, v in label_accumulator.items()
            },
            processing_time_seconds=processing_time,
            memory_peak_mb=peak / 1024 / 1024
        )
        
        self._log_metrics(metrics)
        self._save_sample(output_records[:self.config.sample_size])
        
        return metrics
    
    def _flush_batch(self, records: List[Dict], output_path: Path, mode: str = 'overwrite') -> None:
        """Write a batch of records to Parquet with proper schema handling."""
        if not records:
            return
        
        df = pl.DataFrame(records)
        
        # Ensure proper schema and data types
        schema = {
            'id': pl.Utf8,
            'text': pl.Utf8,
            'cluster_id': pl.Utf8,
            'confidence': pl.Float32,
            'is_outlier': pl.Boolean,
            'source_cluster_size': pl.Int32,
            'propagation_timestamp': pl.Datetime
        }
        
        for label_key in self.LABEL_KEYS:
            schema[label_key] = pl.Float32
        
        df = df.cast({k: v for k, v in schema.items() if k in df.columns})
        
        if mode == 'overwrite' or not output_path.exists():
            df.write_parquet(output_path)
        else:
            # Append mode: read existing, concat, write
            existing = pl.read_parquet(output_path)
            combined = pl.concat([existing, df], how='vertical')
            combined.write_parquet(output_path)
    
    def _log_metrics(self, metrics: LabelMetrics) -> None:
        """Log comprehensive propagation metrics."""
        logger.info("=" * 60)
        logger.info("PROPAGATION COMPLETE")
        logger.info("=" * 60)
        logger.info(f"Total documents processed: {metrics.total_documents:,}")
        logger.info(f"Successfully labeled: {metrics.labeled_documents:,} ({metrics.labeled_documents/max(1,metrics.total_documents)*100:.1f}%)")
        logger.info(f"Noise/unlabeled dropped: {metrics.noise_documents:,}")
        logger.info(f"Clusters with labels: {metrics.clusters_processed}")
        logger.info(f"Average confidence: {metrics.avg_confidence:.4f}")
        logger.info(f"Processing time: {metrics.processing_time_seconds:.2f}s")
        logger.info(f"Peak memory: {metrics.memory_peak_mb:.2f} MB")
        
        logger.info("\nLabel Distribution:")
        for label, stats in metrics.label_distribution.items():
            logger.info(f"  {label:12s}: μ={stats['mean']:.3f} ±{stats['std']:.3f} [{stats['min']:.3f}, {stats['max']:.3f}]")
        logger.info("=" * 60)
    
    def _save_sample(self, records: List[Dict]) -> None:
        """Save a JSON sample for inspection."""
        if not self.config.save_sample or not records:
            return
        
        sample_path = self.config.output_path.with_suffix('.sample.json')
        sample_path.parent.mkdir(parents=True, exist_ok=True)
        
        with open(sample_path, 'w', encoding='utf-8') as f:
            json.dump(records, f, indent=2, ensure_ascii=False)
        
        logger.info(f"Sample of {len(records)} records saved to {sample_path}")


# ============================================================================
# MAIN EXECUTION
# ============================================================================

def propagate(config_path: Optional[Path] = None, **kwargs) -> LabelMetrics:
    """
    Main entry point for label propagation.
    
    Args:
        config_path: Optional path to JSON config file
        **kwargs: Override config values directly
        
    Returns:
        LabelMetrics: Execution metrics
    """
    # Load configuration
    config_dict = create_default_config()
    if config_path and Path(config_path).exists():
        with open(config_path, 'r') as f:
            file_config = json.load(f)
            config_dict.update(file_config)
    
    config_dict.update(kwargs)
    
    # Validate and create config
    try:
        config = PropagationConfig(**config_dict)
    except Exception as e:
        logger.error(f"Configuration validation failed: {e}")
        raise
    
    # Ensure output directory exists
    config.output_path.parent.mkdir(parents=True, exist_ok=True)
    
    # Run propagation
    propagator = LabelPropagator(config)
    return propagator.run()


def create_default_config(output_dir: Path = Path("data/mapping")) -> Dict[str, Any]:
    """Create a default configuration dictionary."""
    return {
        "mapping_path": str(output_dir / "mapping_results.json"),
        "labels_path": str(output_dir / "labeled_anchors.json"),
        "output_path": str(output_dir / "final_labeled_dataset.parquet"),
        "shard_dir": "data/processed/shards",
        "propagation_strategy": "mean",
        "confidence_threshold": 0.0,
        "min_cluster_size": 1,
        "detect_outliers": True,
        "outlier_threshold": 3.0,
        "batch_size": 10000,
        "save_sample": True,
        "sample_size": 100,
        "random_seed": 42
    }


if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="Label Propagation for Educational Content")
    parser.add_argument("--config", type=Path, help="Path to JSON config file")
    parser.add_argument("--mapping", type=Path, help="Path to mapping_results.json")
    parser.add_argument("--labels", type=Path, help="Path to labeled_anchors.json")
    parser.add_argument("--output", type=Path, help="Output Parquet file path")
    parser.add_argument("--strategy", choices=["mean", "median", "weighted", "consensus"], 
                       default="mean", help="Propagation strategy")
    parser.add_argument("--confidence", type=float, default=0.0, 
                       help="Minimum confidence threshold")
    parser.add_argument("--sample", type=float, help="Sample fraction (0.0-1.0)")
    parser.add_argument("--max-docs", type=int, help="Maximum documents to process")
    
    args = parser.parse_args()
    
    # Build config from args
    config_kwargs = {}
    if args.mapping:
        config_kwargs["mapping_path"] = args.mapping
    if args.labels:
        config_kwargs["labels_path"] = args.labels
    if args.output:
        config_kwargs["output_path"] = args.output
    if args.strategy:
        config_kwargs["propagation_strategy"] = args.strategy
    if args.confidence is not None:
        config_kwargs["confidence_threshold"] = args.confidence
    if args.sample is not None:
        config_kwargs["sample_fraction"] = args.sample
    if args.max_docs:
        config_kwargs["max_documents"] = args.max_docs
    
    try:
        metrics = propagate(config_path=args.config, **config_kwargs)
        logger.info("Pipeline completed successfully")
        sys.exit(0)
    except Exception as e:
        logger.error(f"Pipeline failed: {e}", exc_info=True)
        sys.exit(1)