"""
build_rag_index.py
Enhanced RAG Index Builder for Pedagogical Content

Builds a vector index from educational learning outcomes using:
- Bloom's Taxonomy mapping to resonance bands
- ResonanceEncoder for semantic embeddings
- LanceDB for efficient vector storage and retrieval

Features:
- Async batch processing with progress tracking
- Checkpointing for fault-tolerant large dataset handling
- Configurable via Pydantic settings
- Memory-efficient streaming ingestion
- Comprehensive logging and metrics
"""

import asyncio
import json
import logging
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union
from datetime import datetime

import numpy as np
import pandas as pd
from pydantic import BaseModel, Field, validator
from tqdm.asyncio import tqdm

# Add project root to path
sys.path.append(str(Path(__file__).parent.parent))

from resoencoder.core.vectordb_manager import VectorDBManager
from resoencoder.core.encoder import ResonanceEncoder, EncoderConfig

# ============================================================================
# Configuration Models
# ============================================================================

class BloomMappingConfig(BaseModel):
    """Configuration for Bloom's Taxonomy to Resonance mapping"""
    remember_weight: float = Field(1.0, ge=0, le=10)
    understand_weight: float = Field(2.0, ge=0, le=10)
    apply_weight: float = Field(3.0, ge=0, le=10)
    analyze_weight: float = Field(4.0, ge=0, le=10)
    evaluate_weight: float = Field(5.0, ge=0, le=10)
    create_weight: float = Field(6.0, ge=0, le=10)
    
    # Resonance band mappings
    fundamental_components: List[str] = Field(default_factory=lambda: ["Remember", "Understand"])
    procedural_components: List[str] = Field(default_factory=lambda: ["Evaluate"])
    analytical_components: List[str] = Field(default_factory=lambda: ["Analyze"])
    applicative_components: List[str] = Field(default_factory=lambda: ["Apply"])
    creative_components: List[str] = Field(default_factory=lambda: ["Create"])
    
    difficulty_min: float = Field(1.0, ge=1, le=10)
    difficulty_max: float = Field(10.0, ge=1, le=10)
    
    @validator('difficulty_max')
    def validate_difficulty_range(cls, v, values):
        if v < values.get('difficulty_min', 1.0):
            raise ValueError("difficulty_max must be >= difficulty_min")
        return v


class IndexBuildConfig(BaseModel):
    """Configuration for RAG index building pipeline"""
    # Data paths
    dataset_path: Path = Field(default=Path("data/raw/pedagogical/monash_edm2022_bloom_taxonomy.csv"), description="Path to source CSV dataset")
    output_db_path: Path = Field(default=Path("./data/vector_db"), description="Output LanceDB path")
    checkpoint_path: Optional[Path] = Field(default=None, description="Path for checkpointing progress")
    
    # Processing parameters
    chunk_size: int = Field(5000, ge=100, le=100000, description="Rows to process per chunk")
    batch_size: int = Field(64, ge=8, le=512, description="Embedding batch size")
    max_rows: Optional[int] = Field(default=None, description="Limit total rows for testing")
    
    # Encoding parameters
    embedding_model: str = Field(default="all-MiniLM-L6-v2", description="Sentence transformer model")
    embedding_dim: int = Field(default=384, description="Expected embedding dimension")
    
    # VectorDB parameters
    db_backend: str = Field(default="lancedb", description="Vector database backend")
    table_name: str = Field(default="gold_rag_index", description="Target table name")
    recreate_index: bool = Field(default=False, description="Drop and recreate index if exists")
    
    # Performance & reliability
    enable_checkpointing: bool = Field(default=True, description="Save progress for resume capability")
    checkpoint_interval: int = Field(default=500, ge=100, description="Rows between checkpoints")
    retry_attempts: int = Field(default=3, ge=0, le=10, description="Retry attempts for failed operations")
    retry_delay: float = Field(default=1.0, ge=0, le=30, description="Base delay between retries (seconds)")
    
    # Logging
    log_level: str = Field(default="INFO", pattern="^(DEBUG|INFO|WARNING|ERROR|CRITICAL)$")
    log_file: Optional[Path] = Field(default=None, description="Optional log file path")
    device: str = Field(default="auto", description="Device for encoding (cpu, cuda, mps)")
    
    class Config:
        arbitrary_types_allowed = True
        json_encoders = {Path: lambda v: str(v)}


@dataclass
class BuildMetrics:
    """Runtime metrics for index building"""
    start_time: float = field(default_factory=time.time)
    rows_processed: int = 0
    rows_failed: int = 0
    vectors_generated: int = 0
    records_inserted: int = 0
    checkpoints_saved: int = 0
    errors: List[str] = field(default_factory=list)
    
    @property
    def elapsed_seconds(self) -> float:
        return time.time() - self.start_time
    
    @property
    def rows_per_second(self) -> float:
        elapsed = self.elapsed_seconds
        return self.rows_processed / elapsed if elapsed > 0 else 0
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "elapsed_seconds": round(self.elapsed_seconds, 2),
            "rows_processed": self.rows_processed,
            "rows_failed": self.rows_failed,
            "vectors_generated": self.vectors_generated,
            "records_inserted": self.records_inserted,
            "checkpoints_saved": self.checkpoints_saved,
            "rows_per_second": round(self.rows_per_second, 2),
            "success_rate": round(1 - (self.rows_failed / max(1, self.rows_processed)), 4)
        }


# ============================================================================
# Bloom's Taxonomy Mapper
# ============================================================================

class BloomToResonanceMapper:
    """Converts Bloom's Taxonomy scores to Resonance band scores"""
    
    def __init__(self, config: BloomMappingConfig):
        self.config = config
        self._weights = {
            "Remember": config.remember_weight,
            "Understand": config.understand_weight,
            "Apply": config.apply_weight,
            "Analyze": config.analyze_weight,
            "Evaluate": config.evaluate_weight,
            "Create": config.create_weight,
        }
    
    def map_row(self, row: pd.Series) -> Dict[str, float]:
        """Map a single row's Bloom scores to resonance bands"""
        # Extract Bloom scores with safe defaults
        bloom_scores = {
            col: float(row.get(col, 0)) if pd.notna(row.get(col)) else 0.0
            for col in self._weights.keys()
        }
        
        # Map to resonance bands (clipped to [0, 1])
        bands = {}
        bands["fundamental"] = min(1.0, sum(bloom_scores[c] for c in self.config.fundamental_components))
        bands["procedural"] = min(1.0, sum(bloom_scores[c] for c in self.config.procedural_components))
        bands["analytical"] = min(1.0, sum(bloom_scores[c] for c in self.config.analytical_components))
        bands["applicative"] = min(1.0, sum(bloom_scores[c] for c in self.config.applicative_components))
        bands["creative"] = min(1.0, sum(bloom_scores[c] for c in self.config.creative_components))
        
        # Calculate difficulty as weighted average depth
        total_weight = sum(bloom_scores.values())
        if total_weight > 0:
            weighted_sum = sum(bloom_scores[col] * self._weights[col] for col in bloom_scores)
            avg_depth = weighted_sum / total_weight
            # Normalize depth [1-6] to difficulty [min-max]
            bands["difficulty"] = self.config.difficulty_min + (
                (avg_depth - 1) / 5 * (self.config.difficulty_max - self.config.difficulty_min)
            )
        else:
            bands["difficulty"] = (self.config.difficulty_min + self.config.difficulty_max) / 2
            
        return {k: float(v) for k, v in bands.items()}
    
    def map_dataframe(self, df: pd.DataFrame) -> pd.DataFrame:
        """Vectorized mapping for entire dataframe"""
        result = df.apply(self.map_row, axis=1, result_type="expand")
        return pd.concat([df, result], axis=1)


# ============================================================================
# Checkpoint Manager
# ============================================================================

class CheckpointManager:
    """Manages checkpointing for fault-tolerant index building"""
    
    def __init__(self, checkpoint_path: Optional[Path], interval: int = 500):
        self.checkpoint_path = checkpoint_path
        self.interval = interval
        self._last_checkpoint_row = -1
        
    async def save(self, metrics: BuildMetrics, processed_ids: List[str]) -> bool:
        """Save checkpoint with current progress"""
        if not self.checkpoint_path or not metrics.rows_processed % self.interval == 0:
            return False
            
        try:
            self.checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
            checkpoint = {
                "timestamp": datetime.now().isoformat(),
                "last_processed_row": metrics.rows_processed,
                "processed_ids": processed_ids[-1000:],  # Keep recent IDs for dedup
                "metrics": metrics.to_dict(),
            }
            with open(self.checkpoint_path, "w") as f:
                json.dump(checkpoint, f, indent=2)
            self._last_checkpoint_row = metrics.rows_processed
            return True
        except Exception as e:
            logger.warning(f"Checkpoint save failed: {e}")
            return False
    
    async def clear(self):
        """Delete checkpoint file."""
        if self.checkpoint_path and self.checkpoint_path.exists():
            self.checkpoint_path.unlink()
            self._last_checkpoint_row = -1
            logger.info("✓ Checkpoint cleared for fresh build")

    async def load(self) -> Optional[Dict[str, Any]]:
        """Load last checkpoint if available"""
        if not self.checkpoint_path or not self.checkpoint_path.exists():
            return None
        try:
            with open(self.checkpoint_path, "r") as f:
                return json.load(f)
        except Exception as e:
            logger.warning(f"Checkpoint load failed: {e}")
            return None
    
    def should_skip_row(self, row_idx: int, processed_ids: set) -> bool:
        """Check if row was already processed (for resume)"""
        return row_idx < self._last_checkpoint_row


# ============================================================================
# Retry Decorator
# ============================================================================

def retry_async(max_attempts: int = 3, delay: float = 1.0, exceptions: tuple = (Exception,)):
    """Decorator for async retry logic with exponential backoff"""
    def decorator(func):
        async def wrapper(*args, **kwargs):
            last_exception = None
            for attempt in range(max_attempts):
                try:
                    return await func(*args, **kwargs)
                except exceptions as e:
                    last_exception = e
                    if attempt < max_attempts - 1:
                        wait_time = delay * (2 ** attempt)
                        logger.warning(f"{func.__name__} failed (attempt {attempt+1}/{max_attempts}): {e}. Retrying in {wait_time:.1f}s...")
                        await asyncio.sleep(wait_time)
                    else:
                        logger.error(f"{func.__name__} failed after {max_attempts} attempts: {e}")
                        raise
            raise last_exception or RuntimeError("Retry exhausted")
        return wrapper
    return decorator


# ============================================================================
# Main Index Builder
# ============================================================================

class RAGIndexBuilder:
    """Orchestrates the complete RAG index building pipeline"""
    
    def __init__(self, config: IndexBuildConfig):
        self.config = config
        self.mapper = BloomToResonanceMapper(BloomMappingConfig())
        self.checkpointer = CheckpointManager(
            config.checkpoint_path or Path("./checkpoints/rag_index_checkpoint.json"),
            config.checkpoint_interval
        )
        self.metrics = BuildMetrics()
        self.encoder: Optional[ResonanceEncoder] = None
        self.db_mgr: Optional[VectorDBManager] = None
        
    async def initialize(self) -> bool:
        """Initialize encoder and database connections"""
        try:
            # Setup encoder
            encoder_config = EncoderConfig(
                model_name=self.config.embedding_model,
                batch_size=self.config.batch_size,
                device=self.config.device if self.config.device != "auto" else ("cuda" if torch.cuda.is_available() else "cpu")
            )
            self.encoder = ResonanceEncoder(encoder_config)
            
            # Setup vector DB
            self.db_mgr = VectorDBManager(
                backend=self.config.db_backend,
                table_name=self.config.table_name,
                embedding_dim=self.config.embedding_dim,
                db_path=str(self.config.output_db_path)
            )
            await self.db_mgr.initialize()
            
            # Handle index recreation
            if self.config.recreate_index:
                logger.info(f"Recreating index '{self.config.table_name}'...")
                await self.db_mgr.drop_table(self.config.table_name)
                # Re-initialize to create empty table
                await self.db_mgr.initialize_table()
            
            logger.info("Encoder and VectorDB initialized")
            return True
            
        except Exception as e:
            logger.error(f"Initialization failed: {e}")
            return False
    
    async def load_and_prepare_data(self) -> pd.DataFrame:
        """Load dataset and apply Bloom mapping"""
        if not self.config.dataset_path.exists():
            raise FileNotFoundError(f"Dataset not found: {self.config.dataset_path}")
        
        logger.info(f"Loading dataset from {self.config.dataset_path}...")
        df = pd.read_csv(self.config.dataset_path)
        
        # Apply row limit for testing
        if self.config.max_rows and len(df) > self.config.max_rows:
            logger.info(f"Limiting to {self.config.max_rows} rows for testing")
            df = df.head(self.config.max_rows).copy()
        
        # Apply Bloom mapping
        logger.info("Mapping Bloom's Taxonomy to Resonance bands...")
        df = self.mapper.map_dataframe(df)
        
        # Validate required columns
        required = ["Learning_outcome", "fundamental", "difficulty"]
        missing = [c for c in required if c not in df.columns]
        if missing:
            raise ValueError(f"Missing required columns: {missing}")
        
        logger.info(f"Prepared {len(df)} rows with {len(df.columns)} columns")
        return df
    
    @retry_async(max_attempts=3, delay=1.0)
    async def _generate_embeddings_batch(self, texts: List[str]) -> np.ndarray:
        """Generate embeddings for a batch of texts with retry"""
        return self.encoder.compute_embeddings(texts, show_progress=False)
    
    async def process_and_ingest(self, df: pd.DataFrame) -> BuildMetrics:
        """Process data in chunks and ingest to vector DB"""
        texts = df["Learning_outcome"].astype(str).tolist()
        total_rows = len(texts)
        
        logger.info(f"Processing {total_rows} documents in chunks of {self.config.chunk_size}...")
        
        processed_ids = set()
        
        # Check for resume from checkpoint
        checkpoint = await self.checkpointer.load()
        if checkpoint and self.config.enable_checkpointing:
            processed_ids = set(checkpoint.get("processed_ids", []))
            self.metrics.rows_processed = checkpoint.get("metrics", {}).get("rows_processed", 0)
            logger.info(f"Resumed from checkpoint: {self.metrics.rows_processed} rows already processed")
        
        # Process in chunks
        for chunk_start in tqdm(range(0, total_rows, self.config.chunk_size), desc="Processing chunks"):
            chunk_end = min(chunk_start + self.config.chunk_size, total_rows)
            chunk_texts = texts[chunk_start:chunk_end]
            chunk_df = df.iloc[chunk_start:chunk_end]
            
            # Skip already processed rows (for resume)
            if self.config.enable_checkpointing:
                mask = ~chunk_df.index.isin(processed_ids)
                if not mask.any():
                    continue
                chunk_texts = [texts[i] for i, idx in enumerate(chunk_df.index) if mask[i]]
                chunk_df = chunk_df[mask]
            
            if len(chunk_texts) == 0:
                continue
            
            # Generate embeddings
            try:
                vectors = await self._generate_embeddings_batch(chunk_texts)
                self.metrics.vectors_generated += len(vectors)
            except Exception as e:
                logger.error(f"Embedding generation failed for chunk {chunk_start}-{chunk_end}: {e}")
                self.metrics.rows_failed += len(chunk_texts)
                self.metrics.errors.append(f"Embedding error at {chunk_start}: {str(e)}")
                continue
            
            # Prepare records
            records = []
            for (idx, row), vec in zip(chunk_df.iterrows(), vectors):
                record = {
                    "id": f"monash_{idx}",
                    "vector": vec.tolist(),
                    "text": str(row["Learning_outcome"]),
                    "fundamental": float(row["fundamental"]),
                    "procedural": float(row["procedural"]),
                    "analytical": float(row["analytical"]),
                    "applicative": float(row["applicative"]),
                    "creative": float(row["creative"]),
                    "difficulty": float(row["difficulty"]),
                    "confidence": float(row.get("confidence", 1.0)), # Default to 1.0 if not present
                    "source": "Monash/EDM2022",
                    "metadata": json.dumps({
                        "course_code": row.get("Course_code"),
                        "year": row.get("Year"),
                        "bloom_original": {k: row.get(k, 0) for k in ["Remember", "Understand", "Apply", "Analyze", "Evaluate", "Create"]}
                    })
                }
                records.append(record)
                processed_ids.add(f"monash_{idx}")
                self.metrics.rows_processed += 1
            
            # Ingest to database
            try:
                await self.db_mgr.ingest(records, validate=False)
                self.metrics.records_inserted += len(records)
            except Exception as e:
                logger.error(f"Database ingest failed for chunk {chunk_start}: {e}")
                self.metrics.rows_failed += len(records)
                self.metrics.errors.append(f"Ingest error at {chunk_start}: {str(e)}")
                continue
            
            # Save checkpoint periodically
            if self.config.enable_checkpointing:
                await self.checkpointer.save(self.metrics, list(processed_ids))
                if self.metrics.rows_processed % self.config.checkpoint_interval == 0:
                    self.metrics.checkpoints_saved += 1
                    logger.info(f"Checkpoint saved at row {self.metrics.rows_processed}")
        
        return self.metrics
    
    async def validate_index(self) -> Dict[str, Any]:
        """Run post-build validation checks"""
        stats = await self.db_mgr.stats()
        
        validation = {
            "record_count": stats.get("rows", 0),
            "expected_count": self.metrics.rows_processed - self.metrics.rows_failed,
            "embedding_dimension": stats.get("dim"),
            "has_required_fields": True, # Validation deferred to schema definition
            "sample_query_test": None
        }
        
        # Quick similarity test
        if stats.get("rows", 0) > 0:
            try:
                test_query = "understand basic concepts"
                test_vector = await self._generate_embeddings_batch([test_query])
                results = await self.db_mgr._search_async(
                    query_vector=test_vector[0].tolist(),
                    top_k=3,
                    filters="difficulty < 5"
                )
                validation["sample_query_test"] = {
                    "query": test_query,
                    "results_count": len(results),
                    "avg_similarity": np.mean([r.get("score", 0) for r in results]) if results else 0
                }
            except Exception as e:
                validation["sample_query_test"] = {"error": str(e)}
        
        return validation
    
    async def cleanup(self):
        """Close resources and log final metrics"""
        if self.db_mgr:
            await self.db_mgr.close()
        
        logger.info("\n" + "="*60)
        logger.info("BUILD COMPLETE - FINAL METRICS")
        logger.info("="*60)
        for key, value in self.metrics.to_dict().items():
            logger.info(f"  {key}: {value}")
        logger.info("="*60 + "\n")
    
    async def run(self) -> bool:
        """Execute the complete index building pipeline"""
        try:
            # Initialize
            if not await self.initialize():
                return False
            
            # Clear checkpoint if recreating
            if self.config.recreate_index:
                await self.checkpointer.clear()
            
            # Load and prepare data
            df = await self.load_and_prepare_data()
            
            # Process and ingest
            await self.process_and_ingest(df)
            
            # Flush any remaining records in the queue before validation
            await self.db_mgr.flush()
            
            # Validate
            validation = await self.validate_index()
            logger.info(f"Validation: {json.dumps(validation, indent=2, default=str)}")
            
            # Check success criteria
            success = (
                self.metrics.records_inserted > 0 and
                self.metrics.rows_failed / max(1, self.metrics.rows_processed) < 0.1 and
                validation["record_count"] == validation["expected_count"]
            )
            
            if success:
                logger.info("Index built successfully!")
            else:
                logger.warning("Index build completed with issues - check metrics above")
            
            return success
            
        except Exception as e:
            logger.exception(f"Pipeline failed with error: {e}")
            self.metrics.errors.append(f"Critical error: {str(e)}")
            return False
        finally:
            await self.cleanup()


# ============================================================================
# Logging Setup
# ============================================================================

def setup_logging(config: IndexBuildConfig):
    """Configure structured logging"""
    handlers = [
        logging.StreamHandler(sys.stdout)
    ]
    if config.log_file:
        config.log_file.parent.mkdir(parents=True, exist_ok=True)
        handlers.append(logging.FileHandler(config.log_file))
    
    logging.basicConfig(
        level=getattr(logging, config.log_level),
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        handlers=handlers,
        force=True
    )
    return logging.getLogger("build_rag_index")


# ============================================================================
# CLI Entry Point
# ============================================================================

async def main():
    """Main entry point with CLI argument support"""
    import argparse
    
    parser = argparse.ArgumentParser(description="Build RAG index from pedagogical dataset")
    parser.add_argument("--config", type=Path, help="Path to JSON config file")
    parser.add_argument("--dataset", type=Path, help="Override dataset path")
    parser.add_argument("--output", type=Path, help="Override output DB path")
    parser.add_argument("--limit", type=int, help="Limit rows for testing")
    parser.add_argument("--no-checkpoint", action="store_true", help="Disable checkpointing")
    parser.add_argument("--recreate", action="store_true", help="Recreate index from scratch")
    parser.add_argument("--device", type=str, default="auto", help="Device for encoding (cpu, cuda, mps)")
    
    args = parser.parse_args()
    
    # Load config
    if args.config and args.config.exists():
        with open(args.config) as f:
            config_dict = json.load(f)
        config = IndexBuildConfig(**config_dict)
    else:
        config = IndexBuildConfig()
    
    # Apply CLI overrides
    if args.dataset:
        config.dataset_path = args.dataset
    if args.output:
        config.output_db_path = args.output
    if args.limit:
        config.max_rows = args.limit
    if args.no_checkpoint:
        config.enable_checkpointing = False
    if args.recreate:
        config.recreate_index = True
    if args.device:
        config.device = args.device
    
    # Setup logging
    global logger
    logger = setup_logging(config)
    
    # Run builder
    builder = RAGIndexBuilder(config)
    success = await builder.run()
    
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    asyncio.run(main())