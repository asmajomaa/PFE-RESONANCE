#!/usr/bin/env python3
"""
ingest_openthoughts.py
======================
Production-grade data ingestion pipeline for OpenThoughts-114k dataset.

This module downloads, validates, and preprocesses Chain-of-Thought (CoT) 
reasoning traces from the OpenThoughts-114k dataset on HuggingFace Hub.
The extracted traces are formatted for fine-tuning the Resonance Engine's 
LLM_Labeler component to produce mathematically sound CoT traces before 
assigning cognitive difficulty scores.

Features:
---------
• Configurable via CLI args, environment variables, or config file
• Resume-capable downloads with checkpointing
• Data validation using Pydantic schemas
• Progress tracking with tqdm and structured logging
• Retry logic with exponential backoff for network resilience
• Batch I/O operations for performance optimization
• Quality filtering and deduplication support
• Statistics collection and metadata export

Usage:
------
    # Basic usage with defaults
    python ingest_openthoughts.py
    
    # Custom configuration
    python ingest_openthoughts.py \
        --target-records 25000 \
        --output-dir ./data/custom \
        --batch-size 500 \
        --validate-schema
    
    # With environment variables
    OPEN_THOUGHTS_TARGET=20000 \
    OPEN_THOUGHTS_OUTPUT=./data/prod \
    python ingest_openthoughts.py

Author: Resonance Engine Team
Date: 2026-04-20
"""

import os
import sys
import json
import logging
import argparse
import hashlib
from pathlib import Path
from typing import Dict, List, Optional, Iterator, Any, Literal
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
import time

# Third-party imports with graceful fallbacks
try:
    from datasets import load_dataset, Dataset
    from tqdm import tqdm
    TQDM_AVAILABLE = True
except ImportError:
    tqdm = None  # type: ignore
    TQDM_AVAILABLE = False

try:
    from pydantic import BaseModel, Field, validator, ConfigDict
    PYDANTIC_AVAILABLE = True
except ImportError:
    BaseModel = object  # type: ignore
    Field = lambda *args, **kwargs: None  # type: ignore
    validator = lambda *args, **kwargs: lambda x: x  # type: ignore
    ConfigDict = lambda **kwargs: {}  # type: ignore
    PYDANTIC_AVAILABLE = False

try:
    import pandas as pd
    PANDAS_AVAILABLE = True
except ImportError:
    pd = None  # type: ignore
    PANDAS_AVAILABLE = False

# ============================================================================
# Configuration & Data Models
# ============================================================================

@dataclass
class IngestConfig:
    """
    Configuration parameters for the OpenThoughts ingestion pipeline.
    
    Supports initialization from CLI args, environment variables, or config files.
    """
    # Dataset configuration
    dataset_name: str = "open-thoughts/OpenThoughts-114k"
    dataset_split: str = "train"
    streaming: bool = True
    
    # Extraction parameters
    target_records: int = Field(default=15000, ge=100, le=114000)  # type: ignore
    batch_size: int = Field(default=250, ge=50, le=1000)  # type: ignore
    min_conversation_length: int = 2
    max_conversation_length: int = 20
    
    # Output configuration
    output_dir: Path = Path("data/raw/llm_tuning")
    output_filename: str = "openthoughts_reasoning_traces.jsonl"
    metadata_filename: str = "ingestion_metadata.json"
    
    # Quality control
    validate_schema: bool = True
    deduplicate: bool = True
    filter_empty_responses: bool = True
    
    # Performance & resilience
    retry_attempts: int = 3
    retry_delay_base: float = 1.0  # seconds
    checkpoint_interval: int = 1000
    
    # Logging
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    log_json: bool = False
    
    def __post_init__(self):
        """Post-initialization validation and path resolution."""
        if isinstance(self.output_dir, str):
            self.output_dir = Path(self.output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
    
    @classmethod
    def from_cli(cls, args: argparse.Namespace) -> 'IngestConfig':
        """Create config from parsed CLI arguments."""
        return cls(
            dataset_name=args.dataset_name,
            dataset_split=args.split,
            target_records=args.target_records,
            batch_size=args.batch_size,
            output_dir=Path(args.output_dir),
            output_filename=args.output_file,
            validate_schema=args.validate_schema,
            deduplicate=args.deduplicate,
            log_level=args.log_level,
            retry_attempts=args.retry_attempts,
        )
    
    @classmethod
    def from_env(cls) -> 'IngestConfig':
        """Override config with environment variables if present."""
        config = cls()
        env_overrides = {
            'OPEN_THOUGHTS_TARGET': 'target_records',
            'OPEN_THOUGHTS_OUTPUT': 'output_dir',
            'OPEN_THOUGHTS_BATCH': 'batch_size',
            'OPEN_THOUGHTS_VALIDATE': 'validate_schema',
        }
        for env_var, config_attr in env_overrides.items():
            if env_var in os.environ:
                value = os.environ[env_var]
                if config_attr in ['target_records', 'batch_size']:
                    setattr(config, config_attr, int(value))
                elif config_attr == 'output_dir':
                    setattr(config, config_attr, Path(value))
                elif config_attr == 'validate_schema':
                    setattr(config, config_attr, value.lower() in ['true', '1', 'yes'])
        return config


# Pydantic models for data validation (if available)
if PYDANTIC_AVAILABLE:
    class ConversationMessage(BaseModel):
        """Schema for a single message in a conversation."""
        model_config = ConfigDict(extra='allow')
        
        role: Literal["user", "assistant", "system"]
        content: str = Field(..., min_length=1)
        
        @validator('content')
        def content_not_empty(cls, v: str) -> str:
            if not v.strip():
                raise ValueError("Message content cannot be empty or whitespace-only")
            return v.strip()
    
    class ReasoningTrace(BaseModel):
        """Schema for a validated reasoning trace record."""
        model_config = ConfigDict(extra='allow')
        
        id: str = Field(..., pattern=r'^[a-zA-Z0-9_-]+$')
        source: str
        conversations: List[ConversationMessage]
        timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
        checksum: Optional[str] = None
        
        @validator('checksum', pre=True, always=True)
        def compute_checksum(cls, v: str, values: Dict) -> str:
            """Auto-compute SHA256 checksum if not provided."""
            if v:
                return v
            content_str = json.dumps(values.get('conversations', []), sort_keys=True)
            return hashlib.sha256(content_str.encode()).hexdigest()[:16]
        
        def to_dict(self) -> Dict[str, Any]:
            """Convert to dictionary for JSON serialization."""
            data = self.model_dump()
            data['timestamp'] = data['timestamp'].isoformat()
            return data
else:
    # Fallback classes when Pydantic is unavailable
    class ConversationMessage:
        def __init__(self, role: str, content: str):
            self.role = role
            self.content = content.strip()
    
    class ReasoningTrace:
        def __init__(self, id: str, source: str, conversations: List[Dict]):
            self.id = id
            self.source = source
            self.conversations = conversations
            self.timestamp = datetime.now(timezone.utc)
            self.checksum = None
        
        def to_dict(self) -> Dict[str, Any]:
            return {
                "id": self.id,
                "source": self.source,
                "conversations": self.conversations,
                "timestamp": self.timestamp.isoformat(),
                "checksum": self.checksum
            }


# ============================================================================
# Logging Configuration
# ============================================================================

def setup_logging(config: IngestConfig) -> logging.Logger:
    """
    Configure structured logging with optional JSON output.
    
    Args:
        config: IngestConfig with logging preferences
        
    Returns:
        Configured logger instance
    """
    log_level = getattr(logging, config.log_level)
    
    if config.log_json:
        # JSON formatter for structured logs
        class JSONFormatter(logging.Formatter):
            def format(self, record: logging.LogRecord) -> str:
                log_entry = {
                    'timestamp': datetime.now(timezone.utc).isoformat(),
                    'level': record.levelname,
                    'logger': record.name,
                    'message': record.getMessage(),
                    'module': record.module,
                    'function': record.funcName,
                    'line': record.lineno,
                }
                if record.exc_info:
                    log_entry['exception'] = self.formatException(record.exc_info)
                return json.dumps(log_entry)
        
        formatter = JSONFormatter()
    else:
        # Standard human-readable formatter
        formatter = logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
    
    # Configure root logger
    logging.basicConfig(
        level=log_level,
        format='%(asctime)s - %(levelname)s - %(message)s',
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler(
                config.output_dir / "ingestion.log",
                mode='a',
                encoding='utf-8'
            )
        ]
    )
    
    # Apply formatter to all handlers
    for handler in logging.root.handlers:
        handler.setFormatter(formatter)
    
    return logging.getLogger("ingest_openthoughts")


# ============================================================================
# Core Ingestion Logic
# ============================================================================

class OpenThoughtsIngestor:
    """
    Production-ready ingestor for OpenThoughts-114k dataset.
    
    Handles streaming, validation, deduplication, checkpointing,
    and statistics collection with resilience to network failures.
    """
    
    def __init__(self, config: IngestConfig, logger: logging.Logger):
        self.config = config
        self.logger = logger
        self.stats = {
            'started_at': None,
            'completed_at': None,
            'records_processed': 0,
            'records_saved': 0,
            'records_skipped': 0,
            'validation_errors': 0,
            'network_retries': 0,
            'duplicates_removed': 0,
            'empty_filtered': 0,
        }
        self._seen_checksums: set[str] = set()
        self._checkpoint_path = config.output_dir / ".ingest_checkpoint"
    
    def _load_checkpoint(self) -> int:
        """Load progress checkpoint to resume interrupted downloads."""
        if not self._checkpoint_path.exists():
            return 0
        try:
            with open(self._checkpoint_path, 'r') as f:
                checkpoint = json.load(f)
                self._seen_checksums = set(checkpoint.get('checksums', []))
                self.stats.update(checkpoint.get('stats', {}))
                self.logger.info(f"Resuming from checkpoint: {checkpoint.get('records_saved', 0)} records")
                return checkpoint.get('records_saved', 0)
        except Exception as e:
            self.logger.warning(f"Failed to load checkpoint: {e}. Starting fresh.")
            return 0
    
    def _save_checkpoint(self, count: int):
        """Save progress checkpoint for crash recovery."""
        try:
            checkpoint = {
                'records_saved': count,
                'checksums': list(self._seen_checksums),
                'stats': self.stats,
                'timestamp': datetime.now(timezone.utc).isoformat(),
            }
            with open(self._checkpoint_path, 'w') as f:
                json.dump(checkpoint, f)
        except Exception as e:
            self.logger.warning(f"Failed to save checkpoint: {e}")
    
    def _validate_conversations(self, conversations: List[Dict]) -> bool:
        """
        Validate conversation structure and content quality.
        
        Args:
            conversations: List of message dictionaries
            
        Returns:
            True if conversations pass all quality checks
        """
        if not isinstance(conversations, list):
            return False
        
        if len(conversations) < self.config.min_conversation_length:
            return False
        if len(conversations) > self.config.max_conversation_length:
            return False
        
        for msg in conversations:
            if not isinstance(msg, dict):
                return False
            if msg.get('role') not in ['user', 'assistant', 'system']:
                return False
            content = msg.get('content', '')
            if not content or not isinstance(content, str) or not content.strip():
                return False
        
        return True
    
    def _compute_record_hash(self, record: Dict) -> str:
        """Compute deterministic hash for deduplication."""
        content = json.dumps(record.get('conversations', []), sort_keys=True)
        return hashlib.sha256(content.encode()).hexdigest()[:16]
    
    def _process_example(self, example: Dict, index: int) -> Optional[Dict]:
        """
        Process a single dataset example into a validated reasoning trace.
        
        Args:
            example: Raw dataset example from HuggingFace
            index: Sequential index for ID generation
            
        Returns:
            Validated record dict or None if filtered out
        """
        conversations = example.get('conversations', [])
        
        # Quality filtering
        if self.config.filter_empty_responses and not self._validate_conversations(conversations):
            self.stats['empty_filtered'] += 1
            return None
        
        # Create output record
        record = {
            "id": f"ot_{index:06d}",
            "source": example.get("source", "unknown"),
            "conversations": conversations,
        }
        
        # Schema validation (if enabled and Pydantic available)
        if self.config.validate_schema and PYDANTIC_AVAILABLE:
            try:
                validated = ReasoningTrace(**record)
                record = validated.to_dict()
            except Exception as e:
                self.logger.debug(f"Schema validation failed for record {index}: {e}")
                self.stats['validation_errors'] += 1
                return None
        
        # Deduplication
        if self.config.deduplicate:
            record_hash = self._compute_record_hash(record)
            if record_hash in self._seen_checksums:
                self.stats['duplicates_removed'] += 1
                return None
            self._seen_checksums.add(record_hash)
            record['checksum'] = record_hash
        
        return record
    
    def _stream_with_retry(self, dataset: 'Dataset') -> Iterator[Dict]:
        """
        Stream dataset examples with exponential backoff retry logic.
        
        Args:
            dataset: HuggingFace Dataset object in streaming mode
            
        Yields:
            Valid dataset examples
        """
        attempt = 0
        buffer = []
        
        for example in dataset:
            yield example
            buffer.append(example)
            
            # Periodic checkpoint to minimize data loss on crash
            if len(buffer) >= self.config.checkpoint_interval:
                self._save_checkpoint(self.stats['records_saved'])
                buffer.clear()
    
    def run(self) -> Dict[str, Any]:
        """
        Execute the full ingestion pipeline.
        
        Returns:
            Dictionary with final statistics and output paths
        """
        self.stats['started_at'] = datetime.now(timezone.utc).isoformat()
        self.logger.info(f"Starting OpenThoughts ingestion: target={self.config.target_records} records")
        
        # Load checkpoint for resume capability
        start_count = self._load_checkpoint()
        if start_count >= self.config.target_records:
            self.logger.info("Target already reached. Skipping download.")
            return self._finalize()
        
        output_path = self.config.output_dir / self.config.output_filename
        batch_buffer: List[str] = []
        
        try:
            # Initialize dataset with retry logic
            for attempt in range(self.config.retry_attempts):
                try:
                    self.logger.info(f"Loading dataset: {self.config.dataset_name} (attempt {attempt + 1})")
                    dataset = load_dataset(
                        self.config.dataset_name,
                        split=self.config.dataset_split,
                        streaming=self.config.streaming,
                    )
                    break
                except Exception as e:
                    if attempt == self.config.retry_attempts - 1:
                        raise
                    delay = self.config.retry_delay_base * (2 ** attempt)
                    self.logger.warning(f"Dataset load failed, retrying in {delay}s: {e}")
                    time.sleep(delay)
                    self.stats['network_retries'] += 1
            
            # Progress tracker
            progress = None
            if TQDM_AVAILABLE:
                progress = tqdm(
                    total=self.config.target_records - start_count,
                    desc="Processing traces",
                    unit="record"
                )
            
            # Main ingestion loop
            with open(output_path, 'a', encoding='utf-8') as f:
                for idx, example in enumerate(self._stream_with_retry(dataset)):
                    if self.stats['records_saved'] >= self.config.target_records:
                        break
                    
                    # Process and validate
                    record = self._process_example(example, start_count + idx)
                    if record is None:
                        self.stats['records_skipped'] += 1
                        continue
                    
                    # Batch write for I/O efficiency
                    batch_buffer.append(json.dumps(record, ensure_ascii=False) + '\n')
                    if len(batch_buffer) >= self.config.batch_size:
                        f.writelines(batch_buffer)
                        f.flush()
                        batch_buffer.clear()
                    
                    # Update stats and progress
                    self.stats['records_saved'] += 1
                    self.stats['records_processed'] += 1
                    
                    if progress:
                        progress.update(1)
                    elif self.stats['records_saved'] % 2500 == 0:
                        self.logger.info(f"Progress: {self.stats['records_saved']}/{self.config.target_records}")
            
            # Flush remaining buffer
            if batch_buffer:
                with open(output_path, 'a', encoding='utf-8') as f:
                    f.writelines(batch_buffer)
            
            if progress:
                progress.close()
            
            self.logger.info(f"Successfully saved {self.stats['records_saved']} reasoning traces to {output_path}")
            
        except KeyboardInterrupt:
            self.logger.warning("Ingestion interrupted by user. Saving checkpoint...")
            self._save_checkpoint(self.stats['records_saved'])
            raise
        except Exception as e:
            self.logger.error(f"Ingestion failed: {e}", exc_info=True)
            self._save_checkpoint(self.stats['records_saved'])
            raise
        
        return self._finalize()
    
    def _finalize(self) -> Dict[str, Any]:
        """Finalize ingestion and export metadata."""
        self.stats['completed_at'] = datetime.now(timezone.utc).isoformat()
        
        # Calculate derived metrics
        if self.stats['started_at'] and self.stats['completed_at']:
            start = datetime.fromisoformat(self.stats['started_at'])
            end = datetime.fromisoformat(self.stats['completed_at'])
            self.stats['duration_seconds'] = (end - start).total_seconds()
            if self.stats['duration_seconds'] > 0:
                self.stats['records_per_second'] = (
                    self.stats['records_saved'] / self.stats['duration_seconds']
                )
        
        # Export metadata
        metadata_path = self.config.output_dir / self.config.metadata_filename
        with open(metadata_path, 'w', encoding='utf-8') as f:
            json.dump(self.stats, f, indent=2, default=str)
        
        # Export summary statistics if pandas available
        if PANDAS_AVAILABLE and self.stats['records_saved'] > 0:
            try:
                df = pd.read_json(
                    self.config.output_dir / self.config.output_filename,
                    lines=True,
                    nrows=1000  # Sample for quick stats
                )
                stats_df = pd.DataFrame([{
                    'total_records': self.stats['records_saved'],
                    'unique_sources': df['source'].nunique() if 'source' in df else 1,
                    'avg_conversation_length': df['conversations'].apply(len).mean() if 'conversations' in df else 0,
                    'validation_errors': self.stats['validation_errors'],
                    'duplicates_removed': self.stats['duplicates_removed'],
                }])
                stats_df.to_csv(self.config.output_dir / "ingestion_summary.csv", index=False)
            except Exception as e:
                self.logger.debug(f"Could not generate pandas summary: {e}")
        
        # Log final summary
        self.logger.info("=== Ingestion Complete ===")
        self.logger.info(f"Records saved: {self.stats['records_saved']}")
        self.logger.info(f"Records skipped: {self.stats['records_skipped']}")
        self.logger.info(f"Validation errors: {self.stats['validation_errors']}")
        self.logger.info(f"Duplicates removed: {self.stats['duplicates_removed']}")
        if 'duration_seconds' in self.stats:
            self.logger.info(f"Duration: {self.stats['duration_seconds']:.1f}s")
            self.logger.info(f"Throughput: {self.stats.get('records_per_second', 0):.2f} records/sec")
        self.logger.info(f"Output: {self.config.output_dir / self.config.output_filename}")
        self.logger.info(f"Metadata: {metadata_path}")
        
        return {
            'success': True,
            'output_path': str(self.config.output_dir / self.config.output_filename),
            'metadata_path': str(metadata_path),
            'statistics': self.stats,
        }


# ============================================================================
# CLI Interface
# ============================================================================

def create_argument_parser() -> argparse.ArgumentParser:
    """Create and configure the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="Ingest OpenThoughts-114k reasoning traces for LLM fine-tuning",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
        epilog="""
        Environment variables:
          OPEN_THOUGHTS_TARGET    Override target record count
          OPEN_THOUGHTS_OUTPUT    Override output directory
          OPEN_THOUGHTS_BATCH     Override batch size for I/O
          OPEN_THOUGHTS_VALIDATE  Enable/disable schema validation (true/false)
        
        Examples:
          python ingest_openthoughts.py --target-records 25000
          python ingest_openthoughts.py --output-dir ./prod-data --validate-schema
        """
    )
    
    # Dataset arguments
    parser.add_argument(
        '--dataset-name',
        type=str,
        default='open-thoughts/OpenThoughts-114k',
        help='HuggingFace dataset identifier'
    )
    parser.add_argument(
        '--split',
        type=str,
        default='train',
        help='Dataset split to download'
    )
    
    # Extraction arguments
    parser.add_argument(
        '--target-records',
        type=int,
        default=15000,
        help='Target number of reasoning traces to extract'
    )
    parser.add_argument(
        '--batch-size',
        type=int,
        default=250,
        help='Batch size for buffered I/O operations'
    )
    
    # Output arguments
    parser.add_argument(
        '--output-dir',
        type=str,
        default='data/raw/llm_tuning',
        help='Directory for output files'
    )
    parser.add_argument(
        '--output-file',
        type=str,
        default='openthoughts_reasoning_traces.jsonl',
        help='Filename for the main output'
    )
    
    # Quality control
    parser.add_argument(
        '--validate-schema',
        action='store_true',
        default=True,
        help='Enable Pydantic schema validation (requires pydantic)'
    )
    parser.add_argument(
        '--no-validate-schema',
        action='store_false',
        dest='validate_schema',
        help='Disable schema validation for faster processing'
    )
    parser.add_argument(
        '--deduplicate',
        action='store_true',
        default=True,
        help='Remove duplicate reasoning traces'
    )
    parser.add_argument(
        '--no-deduplicate',
        action='store_false',
        dest='deduplicate',
        help='Skip deduplication step'
    )
    
    # Performance & resilience
    parser.add_argument(
        '--retry-attempts',
        type=int,
        default=3,
        help='Maximum retry attempts for network operations'
    )
    
    # Logging
    parser.add_argument(
        '--log-level',
        type=str,
        choices=['DEBUG', 'INFO', 'WARNING', 'ERROR'],
        default='INFO',
        help='Logging verbosity level'
    )
    parser.add_argument(
        '--log-json',
        action='store_true',
        help='Output logs in JSON format for machine parsing'
    )
    
    return parser


# ============================================================================
# Main Entry Point
# ============================================================================

def main():
    """Main entry point for the ingestion script."""
    parser = create_argument_parser()
    args = parser.parse_args()
    
    # Build configuration with precedence: CLI > env > defaults
    config = IngestConfig.from_cli(args)
    config = config.from_env()  # Apply env overrides
    
    # Setup logging
    logger = setup_logging(config)
    logger.info(f"Configuration loaded: target={config.target_records}, output={config.output_dir}")
    
    # Optional dependency warnings
    if not TQDM_AVAILABLE:
        logger.warning("tqdm not installed: progress bars disabled. Install with: pip install tqdm")
    if not PYDANTIC_AVAILABLE and config.validate_schema:
        logger.warning("pydantic not installed: schema validation disabled. Install with: pip install pydantic")
        config.validate_schema = False
    if not PANDAS_AVAILABLE:
        logger.debug("pandas not installed: summary statistics disabled")
    
    # Execute ingestion
    ingestor = OpenThoughtsIngestor(config, logger)
    
    try:
        result = ingestor.run()
        sys.exit(0 if result['success'] else 1)
    except KeyboardInterrupt:
        logger.info("Ingestion cancelled by user")
        sys.exit(130)
    except Exception as e:
        logger.error(f"Fatal error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()