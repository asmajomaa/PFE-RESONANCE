#!/usr/bin/env python3
"""
Enhanced Educational Content Mapping Pipeline
Maps educational content into semantic clusters using UMAP + HDBSCAN
with ResonanceEncoder embeddings.

Features:
- Configurable via YAML/JSON or CLI arguments
- Progress tracking with rich output
- Memory-efficient batch processing
- Comprehensive logging and metrics
- Caching to avoid redundant computation
- Visualization exports (Plotly, SVG)
- Quality validation and reporting
- Parallel processing support
"""

# ============================================================================
# IMPORTS & SETUP
# ============================================================================

print("INIT: Starting mapping script...")

import os
import sys
import json
import logging
import warnings
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional, Union, Tuple, Any
from dataclasses import dataclass, field, asdict
import argparse

# Third-party libraries
import numpy as np
import polars as pl
from tqdm import tqdm
import umap
import hdbscan
from scipy.spatial.distance import cdist

# Optional visualization
try:
    import plotly.express as px
    import plotly.graph_objects as go
    PLOTLY_AVAILABLE = True
except ImportError:
    PLOTLY_AVAILABLE = False
    warnings.warn("Plotly not available - visualization features disabled")

# Project imports
sys.path.append(os.getcwd())
from resoencoder.core.encoder import ResonanceEncoder, EncoderConfig

# Suppress non-critical warnings
warnings.filterwarnings("ignore", category=UserWarning, module="umap")
warnings.filterwarnings("ignore", category=FutureWarning)

# ============================================================================
# CONFIGURATION
# ============================================================================

@dataclass
class MappingConfig:
    """Configuration for the mapping pipeline"""
    
    # Paths
    shard_dir: str = "data/processed/shards"
    output_dir: str = "data/mapping"
    cache_dir: str = "data/cache"
    
    # Data loading
    file_pattern: str = "*.parquet"
    text_column: str = "text_response"
    id_column: str = "id"
    max_documents: Optional[int] = None  # None = load all
    sample_fraction: Optional[float] = None  # For testing
    
    # Embedding
    model_name: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_dim: int = 384
    batch_size: int = 32
    device: Optional[str] = None  # "cpu", "cuda", or None for auto
    
    # UMAP parameters
    umap_n_neighbors: int = 15
    umap_n_components: int = 15
    umap_metric: str = "cosine"
    umap_min_dist: float = 0.1
    umap_random_state: int = 42
    
    # HDBSCAN parameters
    hdbscan_min_cluster_size: int = 50
    hdbscan_min_samples: int = 10
    hdbscan_metric: str = "euclidean"
    hdbscan_cluster_selection: str = "eom"  # "eom" or "leaf"
    
    # Anchor extraction
    anchors_per_cluster: int = 3
    exclude_noise: bool = True
    min_cluster_size_for_anchors: int = 10
    
    # Output & caching
    save_raw_embeddings: bool = True
    save_reduced_embeddings: bool = True
    save_cluster_viz: bool = True
    enable_cache: bool = True
    cache_embeddings: bool = True
    
    # Performance
    n_jobs: int = -1  # -1 = all CPUs
    verbose: int = 1  # 0=silent, 1=info, 2=debug
    
    def __post_init__(self):
        """Validate and normalize config"""
        if self.sample_fraction and not (0 < self.sample_fraction <= 1):
            raise ValueError("sample_fraction must be between 0 and 1")
        if self.max_documents and self.max_documents < 1:
            raise ValueError("max_documents must be positive")

# ============================================================================
# LOGGING SETUP
# ============================================================================

def setup_logging(output_dir: Path, verbose: int = 1) -> logging.Logger:
    """Configure structured logging"""
    logger = logging.getLogger("mapping_pipeline")
    logger.setLevel(logging.DEBUG if verbose >= 2 else logging.INFO)
    
    # Console handler
    ch = logging.StreamHandler(sys.stdout)
    ch.setLevel(logging.INFO if verbose >= 1 else logging.WARNING)
    console_format = logging.Formatter(
        '%(asctime)s | %(levelname)-8s | %(message)s',
        datefmt='%H:%M:%S'
    )
    ch.setFormatter(console_format)
    logger.addHandler(ch)
    
    # File handler
    output_dir.mkdir(parents=True, exist_ok=True)
    log_file = output_dir / f"pipeline_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
    fh = logging.FileHandler(log_file, mode='w', encoding='utf-8')
    fh.setLevel(logging.DEBUG)
    file_format = logging.Formatter(
        '%(asctime)s | %(levelname)-8s | %(name)s:%(lineno)d | %(message)s'
    )
    fh.setFormatter(file_format)
    logger.addHandler(fh)
    
    return logger

# ============================================================================
# CACHING UTILITIES
# ============================================================================

def compute_file_hash(filepath: Path) -> str:
    """Compute MD5 hash of file for cache validation"""
    import hashlib
    hasher = hashlib.md5()
    with open(filepath, 'rb') as f:
        for chunk in iter(lambda: f.read(8192), b''):
            hasher.update(chunk)
    return hasher.hexdigest()

def get_cache_key(config: MappingConfig, files: List[Path]) -> str:
    """Generate cache key based on config and input files"""
    import hashlib
    key_data = {
        'config': {k: v for k, v in asdict(config).items() 
                  if k not in ['output_dir', 'cache_dir', 'verbose']},
        'files': [str(f) + compute_file_hash(f) for f in sorted(files)],
        'version': '2.0'
    }
    return hashlib.sha256(json.dumps(key_data, sort_keys=True).encode()).hexdigest()[:16]

# ============================================================================
# DATA LOADING
# ============================================================================

def load_all_shards(config: MappingConfig, logger: logging.Logger) -> List[Dict[str, Any]]:
    """Load and preprocess documents from parquet shards"""
    shard_dir = Path(config.shard_dir)
    files = sorted(shard_dir.glob(config.file_pattern))
    
    if not files:
        logger.error(f"No files found matching {config.file_pattern} in {shard_dir}")
        return []
    
    logger.info(f"Found {len(files)} shard files")
    
    all_data = []
    total_size = 0
    
    for f in tqdm(files, desc="Loading shards", unit="file"):
        try:
            df = pl.read_parquet(f)
            
            # Validate required columns
            required_cols = [config.id_column, config.text_column]
            missing = [c for c in required_cols if c not in df.columns]
            if missing:
                logger.warning(f"Skipping {f.name}: missing columns {missing}")
                continue
            
            # Select and rename columns
            shard_data = df.select([
                pl.col(config.id_column).alias("id"),
                pl.col(config.text_column).alias("text"),
                pl.lit(f.name).alias("shard_source"),
                pl.lit(len(df)).alias("shard_size")
            ]).to_dicts()
            
            # Filter empty texts
            shard_data = [d for d in shard_data if d['text'] and str(d['text']).strip()]
            
            all_data.extend(shard_data)
            total_size += len(shard_data)
            
        except Exception as e:
            logger.error(f"Error loading {f.name}: {type(e).__name__}: {e}")
            continue
    
    # Apply sampling if configured
    if config.sample_fraction and config.sample_fraction < 1.0:
        import random
        random.seed(42)
        sample_size = int(len(all_data) * config.sample_fraction)
        logger.info(f"Sampling {sample_size}/{len(all_data)} documents ({config.sample_fraction*100:.1f}%)")
        all_data = random.sample(all_data, sample_size)
    
    if config.max_documents and len(all_data) > config.max_documents:
        logger.info(f"Limiting to {config.max_documents} documents")
        all_data = all_data[:config.max_documents]
    
    logger.info(f"Loaded {len(all_data)} valid documents ({total_size} total before filtering)")
    return all_data

# ============================================================================
# EMBEDDING COMPUTATION
# ============================================================================

def compute_embeddings_cached(
    texts: List[str],
    config: MappingConfig,
    cache_dir: Path,
    logger: logging.Logger
) -> np.ndarray:
    """Compute embeddings with optional caching"""
    cache_file = cache_dir / f"embeddings_{config.model_name.replace('/', '_')}_{len(texts)}docs.npy"
    
    if config.enable_cache and config.cache_embeddings and cache_file.exists():
        try:
            logger.info(f"Loading cached embeddings from {cache_file}")
            embeddings = np.load(cache_file)
            if len(embeddings) == len(texts):
                return embeddings
            logger.warning("Cache size mismatch - recomputing")
        except Exception as e:
            logger.warning(f"Cache load failed: {e} - recomputing")
    
    # Compute fresh embeddings
    logger.info(f"Initializing encoder: {config.model_name}")
    encoder_config = EncoderConfig(model_name=config.model_name)
    if config.device:
        encoder_config.device = config.device
    
    encoder = ResonanceEncoder(config=encoder_config)
    
    logger.info(f"Computing embeddings for {len(texts)} documents (batch_size={config.batch_size})...")
    embeddings = encoder.compute_embeddings(
        texts, 
        batch_size=config.batch_size,
        show_progress=config.verbose >= 1
    )
    
    # Validate output
    expected_shape = (len(texts), config.embedding_dim)
    if embeddings.shape != expected_shape:
        logger.error(f"Embedding shape mismatch: {embeddings.shape} vs {expected_shape}")
        raise ValueError("Embedding dimension mismatch")
    
    # Save cache
    if config.enable_cache and config.cache_embeddings:
        cache_dir.mkdir(parents=True, exist_ok=True)
        np.save(cache_file, embeddings)
        logger.info(f"Cached embeddings saved to {cache_file}")
    
    return embeddings

# ============================================================================
# DIMENSIONALITY REDUCTION
# ============================================================================

def apply_umap(
    embeddings: np.ndarray,
    config: MappingConfig,
    cache_dir: Path,
    logger: logging.Logger
) -> np.ndarray:
    """Apply UMAP with caching support"""
    cache_file = cache_dir / f"umap_{config.umap_n_components}d_{len(embeddings)}pts.npy"
    
    if config.enable_cache and cache_file.exists():
        try:
            reduced = np.load(cache_file)
            if reduced.shape == (len(embeddings), config.umap_n_components):
                logger.info(f"Loading cached UMAP output")
                return reduced
        except:
            pass
    
    logger.info(f"Running UMAP: {embeddings.shape[1]}D → {config.umap_n_components}D")
    logger.info(f"  Parameters: n_neighbors={config.umap_n_neighbors}, "
                f"metric={config.umap_metric}, min_dist={config.umap_min_dist}")
    
    reducer = umap.UMAP(
        n_neighbors=config.umap_n_neighbors,
        n_components=config.umap_n_components,
        metric=config.umap_metric,
        min_dist=config.umap_min_dist,
        random_state=config.umap_random_state,
        verbose=config.verbose >= 2,
        n_jobs=config.n_jobs
    )
    
    embeddings_reduced = reducer.fit_transform(embeddings)
    
    if config.enable_cache:
        cache_dir.mkdir(parents=True, exist_ok=True)
        np.save(cache_file, embeddings_reduced)
    
    return embeddings_reduced

# ============================================================================
# CLUSTERING
# ============================================================================

def apply_hdbscan(
    embeddings_reduced: np.ndarray,
    config: MappingConfig,
    logger: logging.Logger
) -> Tuple[np.ndarray, hdbscan.HDBSCAN]:
    """Apply HDBSCAN clustering with parameter validation"""
    logger.info(f"Running HDBSCAN: min_cluster_size={config.hdbscan_min_cluster_size}, "
                f"min_samples={config.hdbscan_min_samples}")
    
    clusterer = hdbscan.HDBSCAN(
        min_cluster_size=config.hdbscan_min_cluster_size,
        min_samples=config.hdbscan_min_samples,
        metric=config.hdbscan_metric,
        cluster_selection_method=config.hdbscan_cluster_selection,
        core_dist_n_jobs=config.n_jobs
    )
    
    cluster_labels = clusterer.fit_predict(embeddings_reduced)
    
    # Log clustering statistics
    unique, counts = np.unique(cluster_labels, return_counts=True)
    noise_count = counts[unique == -1].sum() if -1 in unique else 0
    n_clusters = len(unique) - (1 if -1 in unique else 0)
    
    logger.info(f"Clustering complete: {n_clusters} clusters, {noise_count} noise points")
    logger.info(f"Cluster size distribution: min={counts[counts>0].min() if len(counts[counts>0])>0 else 0}, "
                f"max={counts.max()}, median={np.median(counts[counts>0]) if len(counts[counts>0])>0 else 0}")
    
    return cluster_labels, clusterer

# ============================================================================
# ANCHOR EXTRACTION
# ============================================================================

def extract_anchors(
    docs: List[Dict],
    embeddings_reduced: np.ndarray,
    cluster_labels: np.ndarray,
    config: MappingConfig,
    logger: logging.Logger
) -> Tuple[List[Dict], List[Dict]]:
    """Extract representative anchor documents from each cluster"""
    unique_labels = np.unique(cluster_labels)
    n_clusters = len(unique_labels) - (1 if -1 in unique_labels and config.exclude_noise else 0)
    
    logger.info(f"Extracting {config.anchors_per_cluster} anchors from {n_clusters} clusters")
    
    cluster_map = []
    anchors = []
    
    for label in unique_labels:
        indices = np.where(cluster_labels == label)[0]
        
        if label == -1:
            if not config.exclude_noise:
                cluster_map.append({
                    "cluster_id": -1,
                    "count": len(indices),
                    "indices": indices.tolist(),
                    "is_noise": True
                })
            continue
        
        if len(indices) < config.min_cluster_size_for_anchors:
            logger.debug(f"Skipping cluster {label}: too small ({len(indices)} < {config.min_cluster_size_for_anchors})")
            continue
        
        # Compute cluster statistics
        cluster_vectors = embeddings_reduced[indices]
        centroid = np.mean(cluster_vectors, axis=0)
        distances = np.linalg.norm(cluster_vectors - centroid, axis=1)
        
        # Select anchors (closest to centroid)
        closest_local = np.argsort(distances)[:config.anchors_per_cluster]
        closest_global = indices[closest_local]
        
        # Build cluster metadata
        cluster_info = {
            "cluster_id": int(label),
            "count": len(indices),
            "indices": indices.tolist(),
            "centroid": centroid.tolist(),
            "avg_distance_to_centroid": float(np.mean(distances)),
            "std_distance_to_centroid": float(np.std(distances)),
            "anchor_indices": closest_global.tolist()
        }
        cluster_map.append(cluster_info)
        
        # Extract anchor documents
        for idx in closest_global:
            anchor = {
                "id": docs[idx]["id"],
                "text": docs[idx]["text"][:500] + "..." if len(docs[idx]["text"]) > 500 else docs[idx]["text"],
                "cluster_id": int(label),
                "distance_to_centroid": float(distances[np.where(indices == idx)[0][0]]),
                "shard_source": docs[idx].get("shard_source", "unknown")
            }
            anchors.append(anchor)
    
    logger.info(f"Extracted {len(anchors)} anchors from {len(cluster_map)} valid clusters")
    return cluster_map, anchors

# ============================================================================
# VISUALIZATION (Optional)
# ============================================================================

def create_visualization(
    embeddings_reduced: np.ndarray,
    cluster_labels: np.ndarray,
    docs: List[Dict],
    output_dir: Path,
    logger: logging.Logger
) -> Optional[str]:
    """Create interactive 2D visualization of clusters"""
    if not PLOTLY_AVAILABLE:
        logger.warning("Plotly not available - skipping visualization")
        return None
    
    logger.info("Creating 2D visualization...")
    
    # Further reduce to 2D for visualization
    viz_reducer = umap.UMAP(
        n_components=2,
        n_neighbors=15,
        metric='cosine',
        random_state=42,
        init='random'  # Faster for viz
    )
    embeddings_2d = viz_reducer.fit_transform(embeddings_reduced)
    
    # Prepare plot data
    df_viz = pl.DataFrame({
        "x": embeddings_2d[:, 0],
        "y": embeddings_2d[:, 1],
        "cluster": cluster_labels,
        "text_preview": [d["text"][:100] + "..." for d in docs]
    })
    
    # Create interactive plot
    fig = px.scatter(
        df_viz.to_pandas(),
        x="x", y="y",
        color="cluster",
        color_continuous_scale="Viridis",
        hover_data=["text_preview"],
        title="Educational Content Semantic Map",
        width=1200, height=800
    )
    
    fig.update_layout(
        hovermode="closest",
        legend_title="Cluster ID",
        coloraxis_colorbar_title="Cluster"
    )
    
    # Save outputs
    viz_dir = output_dir / "visualizations"
    viz_dir.mkdir(exist_ok=True)
    
    html_path = viz_dir / "cluster_map.html"
    fig.write_html(str(html_path))
    
    svg_path = viz_dir / "cluster_map.svg"
    fig.write_image(str(svg_path), engine="kaleido") if hasattr(fig, 'write_image') else None
    
    logger.info(f"Visualization saved: {html_path}")
    return str(html_path)

# ============================================================================
# METRICS & REPORTING
# ============================================================================

def compute_clustering_metrics(
    embeddings_reduced: np.ndarray,
    cluster_labels: np.ndarray,
    logger: logging.Logger
) -> Dict[str, float]:
    """Compute quality metrics for clustering"""
    from sklearn.metrics import silhouette_score, davies_bouldin_score
    
    # Filter out noise points for metrics
    mask = cluster_labels != -1
    if mask.sum() < 2:
        logger.warning("Too few clustered points for metrics")
        return {}
    
    embeddings_filtered = embeddings_reduced[mask]
    labels_filtered = cluster_labels[mask]
    
    metrics = {}
    
    # Silhouette score (higher is better, range [-1, 1])
    if len(np.unique(labels_filtered)) > 1:
        try:
            metrics["silhouette_score"] = float(silhouette_score(
                embeddings_filtered, labels_filtered, metric="euclidean"
            ))
        except:
            pass
    
    # Davies-Bouldin index (lower is better)
    try:
        metrics["davies_bouldin_index"] = float(davies_bouldin_score(
            embeddings_filtered, labels_filtered
        ))
    except:
        pass
    
    # Basic stats
    unique, counts = np.unique(labels_filtered, return_counts=True)
    metrics["n_clusters"] = len(unique)
    metrics["avg_cluster_size"] = float(np.mean(counts))
    metrics["cluster_size_std"] = float(np.std(counts))
    
    logger.info(f"Clustering metrics: {metrics}")
    return metrics

# ============================================================================
# MAIN PIPELINE
# ============================================================================

def main(config: Optional[MappingConfig] = None, args: Optional[argparse.Namespace] = None):
    """Execute the complete mapping pipeline"""
    
    # Parse CLI args if provided
    if args:
        config = MappingConfig(**{k: v for k, v in vars(args).items() 
                                 if v is not None and k in MappingConfig.__dataclass_fields__})
    
    config = config or MappingConfig()
    
    # Setup paths and logging
    output_dir = Path(config.output_dir)
    cache_dir = Path(config.cache_dir)
    logger = setup_logging(output_dir, config.verbose)
    
    start_time = datetime.now()
    logger.info(f"Pipeline started at {start_time}")
    logger.info(f"Configuration: {asdict(config)}")
    
    try:
        # 1. Load Data
        logger.info("📥 Stage 1: Loading documents")
        docs = load_all_shards(config, logger)
        if not docs:
            logger.error("No documents loaded - exiting")
            return
        
        # 2. Compute Embeddings
        logger.info("🔢 Stage 2: Computing embeddings")
        texts = [d['text'] for d in docs]
        embeddings = compute_embeddings_cached(texts, config, cache_dir, logger)
        
        if config.save_raw_embeddings:
            np.save(output_dir / "embeddings_raw.npy", embeddings)
        
        # 3. Dimensionality Reduction
        logger.info("🗺️  Stage 3: Applying UMAP")
        embeddings_reduced = apply_umap(embeddings, config, cache_dir, logger)
        
        if config.save_reduced_embeddings:
            np.save(output_dir / "embeddings_umap_15d.npy", embeddings_reduced)
        
        # 4. Clustering
        logger.info("🔍 Stage 4: Running HDBSCAN")
        cluster_labels, clusterer = apply_hdbscan(embeddings_reduced, config, logger)
        
        # 5. Extract Anchors
        logger.info("🎯 Stage 5: Extracting anchor documents")
        cluster_map, anchors = extract_anchors(docs, embeddings_reduced, cluster_labels, config, logger)
        
        # 6. Compute Metrics
        logger.info("📊 Stage 6: Computing quality metrics")
        metrics = compute_clustering_metrics(embeddings_reduced, cluster_labels, logger)
        
        # 7. Visualization (optional)
        if config.save_cluster_viz and PLOTLY_AVAILABLE:
            create_visualization(embeddings_reduced, cluster_labels, docs, output_dir, logger)
        
        # 8. Save Results
        logger.info("💾 Stage 7: Saving outputs")
        
        results = {
            "metadata": {
                "timestamp": datetime.now().isoformat(),
                "config": asdict(config),
                "metrics": metrics,
                "document_count": len(docs),
                "embedding_dim": embeddings.shape[1],
                "reduced_dim": embeddings_reduced.shape[1]
            },
            "cluster_map": cluster_map,
            "anchors": anchors
        }
        
        with open(output_dir / "mapping_results.json", "w", encoding="utf-8") as f:
            json.dump(results, f, indent=2, ensure_ascii=False)
        
        # Save summary report
        summary = {
            "total_documents": len(docs),
            "n_clusters": len([c for c in cluster_map if c["cluster_id"] != -1]),
            "n_anchors": len(anchors),
            "noise_points": int((cluster_labels == -1).sum()),
            "metrics": metrics,
            "output_files": [
                str(output_dir / "mapping_results.json"),
                str(output_dir / "embeddings_raw.npy") if config.save_raw_embeddings else None,
                str(output_dir / "embeddings_umap_15d.npy") if config.save_reduced_embeddings else None
            ]
        }
        
        with open(output_dir / "summary.json", "w") as f:
            json.dump(summary, f, indent=2)
        
        # Print summary
        elapsed = (datetime.now() - start_time).total_seconds()
        logger.info("\n" + "="*60)
        logger.info("✅ PIPELINE COMPLETE")
        logger.info("="*60)
        logger.info(f"Documents processed: {len(docs)}")
        logger.info(f"Clusters found: {summary['n_clusters']}")
        logger.info(f"Anchors extracted: {summary['n_anchors']}")
        logger.info(f"Noise points: {summary['noise_points']}")
        if metrics:
            logger.info(f"Silhouette score: {metrics.get('silhouette_score', 'N/A'):.3f}")
        logger.info(f"Elapsed time: {elapsed/60:.1f} minutes")
        logger.info(f"Outputs: {output_dir}")
        logger.info("="*60 + "\n")
        
    except Exception as e:
        logger.exception(f"Pipeline failed: {type(e).__name__}: {e}")
        raise
    finally:
        # Cleanup
        logging.shutdown()

# ============================================================================
# CLI INTERFACE
# ============================================================================

def parse_args():
    """Parse command-line arguments"""
    parser = argparse.ArgumentParser(
        description="Educational Content Semantic Mapping Pipeline",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter
    )
    
    # Paths
    parser.add_argument("--shard-dir", type=str, help="Directory containing parquet shards")
    parser.add_argument("--output-dir", type=str, help="Output directory for results")
    parser.add_argument("--cache-dir", type=str, help="Cache directory for intermediate files")
    
    # Data
    parser.add_argument("--text-column", type=str, help="Column name for text content")
    parser.add_argument("--max-documents", type=int, help="Maximum documents to process")
    parser.add_argument("--sample-fraction", type=float, help="Fraction of data to sample (0-1)")
    
    # Embedding
    parser.add_argument("--model-name", type=str, help="Sentence transformer model name")
    parser.add_argument("--batch-size", type=int, help="Embedding batch size")
    parser.add_argument("--device", type=str, choices=["cpu", "cuda"], help="Compute device")
    
    # UMAP
    parser.add_argument("--umap-n-components", type=int, help="UMAP output dimensions")
    parser.add_argument("--umap-n-neighbors", type=int, help="UMAP n_neighbors parameter")
    parser.add_argument("--umap-metric", type=str, help="UMAP distance metric")
    
    # HDBSCAN
    parser.add_argument("--hdbscan-min-cluster-size", type=int, help="Minimum cluster size")
    parser.add_argument("--hdbscan-min-samples", type=int, help="HDBSCAN min_samples")
    
    # Output
    parser.add_argument("--no-cache", action="store_true", help="Disable caching")
    parser.add_argument("--no-viz", action="store_true", help="Skip visualization")
    parser.add_argument("--verbose", "-v", action="count", default=1, help="Increase verbosity")
    
    return parser.parse_args()

if __name__ == "__main__":
    args = parse_args()
    main(args=args)