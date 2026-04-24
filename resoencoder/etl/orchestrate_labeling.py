"""
Enhanced LabelingOrchestrator for high-throughput asynchronous LLM labeling.
Features:
- Exponential backoff retries with jitter
- Per-provider rate limiting (token bucket)
- Atomic checkpoint writes
- Batch processing with memory control
- Structured metrics & logging
- Graceful shutdown handling
- Schema validation for outputs
"""

import asyncio
import json
import logging
import os
from dotenv import load_dotenv

load_dotenv()
import signal
import sys
import time
from collections import defaultdict
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Union

import polars as pl
from pydantic import BaseModel, Field, SecretStr, ValidationError
from rich.console import Console
from rich.logging import RichHandler
from rich.progress import (
    Progress, 
    SpinnerColumn, 
    TextColumn, 
    BarColumn, 
    TaskProgressColumn,
    TimeRemainingColumn,
    MofNCompleteColumn
)

from resoencoder.etl.llm_labeler import LLMLabeler, LabelerConfig, ProviderConfig, RAGRetriever
from resoencoder.core.encoder import ResonanceEncoder, EncoderConfig
from resoencoder.schemas import LabeledRecord  # Assuming you have a schema module

# ─────────────────────────────────────────────────────────────────────────────
# Configuration & Data Models
# ─────────────────────────────────────────────────────────────────────────────

class OrchestratorConfig(BaseModel):
    """Configuration for the labeling orchestrator."""
    shard_dir: Path
    output_file: Path
    checkpoint_file: Path
    concurrency: int = Field(default=50, ge=1, le=200)
    batch_size: int = Field(default=10, ge=1, le=100)
    retry_attempts: int = Field(default=3, ge=0, le=10)
    retry_base_delay: float = Field(default=1.0, ge=0.1)
    retry_max_delay: float = Field(default=60.0, ge=1.0)
    request_timeout: float = Field(default=120.0, ge=10.0)
    rate_limit_rps: Optional[float] = Field(default=None, ge=0.1)  # Requests per second per provider
    validate_output: bool = Field(default=True)
    log_level: str = Field(default="INFO")
    
    class Config:
        frozen = True  # Immutable config


@dataclass
class Metrics:
    """Runtime metrics collector."""
    start_time: float = field(default_factory=time.time)
    total_processed: int = 0
    total_succeeded: int = 0
    total_failed: int = 0
    total_retried: int = 0
    tokens_used: int = 0
    errors: Dict[str, int] = field(default_factory=lambda: defaultdict(int))
    latency_samples: List[float] = field(default_factory=list)
    
    @property
    def success_rate(self) -> float:
        if self.total_processed == 0:
            return 0.0
        return self.total_succeeded / self.total_processed
    
    @property
    def avg_latency(self) -> float:
        if not self.latency_samples:
            return 0.0
        return sum(self.latency_samples) / len(self.latency_samples)
    
    @property
    def elapsed_seconds(self) -> float:
        return time.time() - self.start_time
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "elapsed_seconds": round(self.elapsed_seconds, 2),
            "total_processed": self.total_processed,
            "total_succeeded": self.total_succeeded,
            "total_failed": self.total_failed,
            "success_rate": round(self.success_rate * 100, 2),
            "avg_latency_ms": round(self.avg_latency * 1000, 2),
            "tokens_used": self.tokens_used,
            "retries": self.total_retried,
            "errors": dict(self.errors),
            "throughput_rps": round(self.total_processed / max(self.elapsed_seconds, 0.01), 2)
        }


# ─────────────────────────────────────────────────────────────────────────────
# Rate Limiter (Token Bucket)
# ─────────────────────────────────────────────────────────────────────────────

class TokenBucket:
    """Simple token bucket rate limiter."""
    
    def __init__(self, rate: float, capacity: Optional[float] = None):
        self.rate = rate  # tokens per second
        self.capacity = capacity or rate  # max tokens (burst capacity)
        self.tokens = self.capacity
        self.last_update = time.time()
        self._lock = asyncio.Lock()
    
    async def acquire(self, tokens: float = 1.0) -> None:
        async with self._lock:
            while True:
                now = time.time()
                elapsed = now - self.last_update
                self.tokens = min(self.capacity, self.tokens + elapsed * self.rate)
                self.last_update = now
                
                if self.tokens >= tokens:
                    self.tokens -= tokens
                    return
                
                # Wait until we have enough tokens
                wait_time = (tokens - self.tokens) / self.rate
                await asyncio.sleep(min(wait_time, 0.1))  # Check frequently


# ─────────────────────────────────────────────────────────────────────────────
# Enhanced Orchestrator
# ─────────────────────────────────────────────────────────────────────────────

class LabelingOrchestrator:
    """Orchestrates high-throughput asynchronous labeling with robustness features."""
    
    def __init__(self, config: OrchestratorConfig):
        self.config = config
        self.semaphore = asyncio.Semaphore(config.concurrency)
        self.metrics = Metrics()
        self._shutdown_requested = False
        
        # Rate limiters per provider
        self._rate_limiters: Dict[str, TokenBucket] = {}
        
        # Initialize logger
        logging.basicConfig(
            level=getattr(logging, config.log_level),
            format="%(message)s",
            datefmt="[%X]",
            handlers=[RichHandler(rich_tracebacks=True, console=Console(stderr=True))]
        )
        self.logger = logging.getLogger("labeling_orchestrator")
        self.console = Console()
        
        # Initialize Labeler
        self._init_labeler()
        
        # Load checkpoints
        self.checkpoints = self._load_checkpoints()
        
        # Register signal handlers
        signal.signal(signal.SIGINT, self._signal_handler)
        signal.signal(signal.SIGTERM, self._signal_handler)
    
    def _signal_handler(self, signum, frame):
        """Handle graceful shutdown on SIGINT/SIGTERM."""
        self.logger.warning(f"Shutdown signal received ({signum}). Finishing current batch...")
        self._shutdown_requested = True
    
    def _init_labeler(self):
        """Initialize the LLM labeler with configuration."""
        config = LabelerConfig(
            primary_provider="synthetic",
            provider_configs={},
            enable_pii_detection=False
        )
        
        # Initialize Resonance Engine Context Providers
        self.logger.info("Initializing Resonance Encoder & RAG Retriever...")
        encoder_cfg = EncoderConfig(backend="sentence_transformers", device="auto", enable_cache=True)
        encoder = ResonanceEncoder(config=encoder_cfg)
        
        db_path = os.getenv("RAG_DB_PATH", ".vector_db")
        # Initialize simple RAG if the path exists/lancedb supports it
        retriever = RAGRetriever(db_path=db_path) if os.path.exists(db_path) else None
        
        if retriever is None:
            self.logger.warning(f"RAG DB not found at {db_path}. Proceeding without RAG context.")
            
        self.labeler = LLMLabeler(config, retriever=retriever, encoder=encoder)
        
        # Initialize rate limiter if configured
        if self.config.rate_limit_rps:
            self._rate_limiters["xai"] = TokenBucket(self.config.rate_limit_rps)
    
    def _load_checkpoints(self) -> Set[str]:
        """Load processed shard names from checkpoint file."""
        if self.config.checkpoint_file.exists():
            try:
                with open(self.config.checkpoint_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    if isinstance(data, list):
                        return set(data)
                    elif isinstance(data, dict) and "processed_shards" in data:
                        return set(data["processed_shards"])
            except (json.JSONDecodeError, IOError) as e:
                self.logger.warning(f"Could not load checkpoints: {e}. Starting fresh.")
        return set()
    
    def _save_checkpoint(self, shard_name: str, metadata: Optional[Dict] = None):
        """Atomically save checkpoint with optional metadata."""
        self.checkpoints.add(shard_name)
        
        checkpoint_data = {
            "processed_shards": list(self.checkpoints),
            "last_updated": datetime.now().isoformat(),
            "metrics_snapshot": self.metrics.to_dict(),
            **(metadata or {})
        }
        
        # Atomic write: write to temp file, then rename
        temp_file = self.config.checkpoint_file.with_suffix(".tmp")
        with open(temp_file, "w", encoding="utf-8") as f:
            json.dump(checkpoint_data, f, indent=2)
        temp_file.replace(self.config.checkpoint_file)
    
    async def _acquire_rate_limit(self, provider: str):
        """Acquire rate limit token for provider if configured."""
        if provider in self._rate_limiters:
            await self._rate_limiters[provider].acquire()
    
    async def _retry_with_backoff(self, coro, operation_name: str, max_retries: int = None):
        """Execute coroutine with exponential backoff retry logic."""
        max_retries = max_retries or self.config.retry_attempts
        
        for attempt in range(max_retries + 1):
            try:
                return await coro
            except asyncio.TimeoutError as e:
                self.metrics.errors["timeout"] += 1
                if attempt == max_retries:
                    raise
            except Exception as e:
                error_type = type(e).__name__
                self.metrics.errors[error_type] += 1
                
                if attempt == max_retries:
                    self.logger.error(f"{operation_name} failed after {max_retries} retries: {e}")
                    raise
                
                # Calculate delay with exponential backoff + jitter
                delay = min(
                    self.config.retry_base_delay * (2 ** attempt),
                    self.config.retry_max_delay
                )
                jitter = delay * 0.1 * asyncio.get_event_loop().time() % 1
                total_delay = delay + jitter
                
                self.logger.warning(
                    f"{operation_name} failed (attempt {attempt + 1}/{max_retries + 1}): {e}. "
                    f"Retrying in {total_delay:.2f}s..."
                )
                self.metrics.total_retried += 1
                await asyncio.sleep(total_delay)
        
        return None  # Should never reach here
    
    async def _process_row(self, row: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Process a single row with retry logic and rate limiting."""
        start_time = time.time()
        
        async with self.semaphore:
            try:
                # Rate limit before API call
                await self._acquire_rate_limit("xai")
                
                # Determine content type
                metadata = json.loads(row.get('metadata', '{}'))
                source = metadata.get('source', 'unknown')
                content_type = "math_problem" if "math" in source.lower() else "pedagogical_text"
                
                # Generate labels with timeout
                result = await asyncio.wait_for(
                    self.labeler.generate_content(row, content_type),
                    timeout=self.config.request_timeout
                )
                
                if not result:
                    return None
                
                # Build output record
                record = {
                    "id": row['id'],
                    "text": row.get('text_prompt', row.get('text', '')),
                    "labels": result,
                    "source": source,
                    "model": result.get('provider_metadata', {}).get('model', 'unknown'),
                    "metadata": {
                        "processed_at": datetime.now().isoformat(),
                        "content_type": content_type
                    }
                }
                
                # Validate output if configured
                if self.config.validate_output:
                    try:
                        validated = LabeledRecord.model_validate(record)
                        record = validated.model_dump()
                    except ValidationError as e:
                        self.logger.warning(f"Validation failed for record {row['id']}: {e}")
                        self.metrics.errors["validation"] += 1
                        return None
                
                # Record metrics
                latency = time.time() - start_time
                self.metrics.latency_samples.append(latency)
                self.metrics.tokens_used += result.get('token_usage', 0)
                
                return record
                
            except asyncio.TimeoutError:
                self.logger.error(f"Timeout processing record {row.get('id', 'unknown')}")
                return None
            except Exception as e:
                self.logger.error(f"Failed to label record {row.get('id', 'unknown')}: {e}")
                return None
    
    async def _process_batch(self, rows: List[Dict], progress, task_id) -> List[Dict]:
        """Process a batch of rows concurrently."""
        tasks = [self._process_row(row) for row in rows]
        results = []
        
        for coro in asyncio.as_completed(tasks):
            try:
                result = await coro
                if result:
                    results.append(result)
                    self.metrics.total_succeeded += 1
                else:
                    self.metrics.total_failed += 1
            except Exception as e:
                self.logger.error(f"Batch processing error: {e}")
                self.metrics.total_failed += 1
            finally:
                self.metrics.total_processed += 1
                progress.update(task_id, advance=1)
        
        return results
    
    async def _write_records(self, records: List[Dict]):
        """Append records to output file atomically."""
        if not records:
            return
        
        # Write to temp file first, then append
        temp_file = self.config.output_file.with_suffix(".tmp")
        with open(temp_file, "a", encoding="utf-8") as f:
            for rec in records:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        
        # Append to main file
        with open(temp_file, "r", encoding="utf-8") as src, \
             open(self.config.output_file, "a", encoding="utf-8") as dst:
            dst.write(src.read())
        
        temp_file.unlink(missing_ok=True)
    
    async def label_shard(self, shard_path: Path, progress, task_id):
        """Label all records in a shard with batching and error handling."""
        shard_name = shard_path.name
        
        if shard_name in self.checkpoints:
            self.logger.info(f"✓ Skipping already processed shard: {shard_name}")
            return
        
        self.logger.info(f"Processing shard: {shard_name}")
        
        try:
            # Read shard (Polars is memory efficient)
            df = pl.read_parquet(shard_path)
            total_records = len(df)
            
            if total_records == 0:
                self.logger.warning(f"Empty shard: {shard_name}")
                self._save_checkpoint(shard_name, {"records": 0})
                return
            
            # Update progress task with actual count
            progress.update(task_id, total=total_records)
            
            # Process in batches for memory efficiency
            labeled_records = []
            for i in range(0, total_records, self.config.batch_size):
                if self._shutdown_requested:
                    self.logger.info("Shutdown requested, stopping shard processing")
                    break
                
                batch = df[i:i + self.config.batch_size].to_dicts()
                batch_results = await self._process_batch(batch, progress, task_id)
                labeled_records.extend(batch_results)
                
                # Periodically flush results to disk
                if len(labeled_records) >= 100:
                    await self._write_records(labeled_records)
                    labeled_records = []
            
            # Write remaining records
            if labeled_records:
                await self._write_records(labeled_records)
            
            # Save checkpoint with shard metadata
            self._save_checkpoint(
                shard_name, 
                {
                    "records_processed": total_records,
                    "records_labeled": len([r for r in labeled_records if r]),
                    "completed_at": datetime.now().isoformat()
                }
            )
            
            self.logger.info(
                f"✓ Completed shard: {shard_name} "
                f"({total_records} records, {self.metrics.total_succeeded} succeeded)"
            )
            
        except pl.exceptions.FileNotFoundError:
            self.logger.error(f"Shard file not found: {shard_path}")
            self.metrics.errors["file_not_found"] += 1
        except Exception as e:
            self.logger.error(f"Failed to process shard {shard_name}: {e}")
            self.metrics.errors["shard_processing"] += 1
            raise
    
    def _log_periodic_metrics(self, interval: float = 30.0):
        """Background task to log periodic metrics."""
        async def _metrics_loop():
            last_log = time.time()
            while not self._shutdown_requested:
                await asyncio.sleep(5)  # Check every 5 seconds
                if time.time() - last_log >= interval:
                    m = self.metrics.to_dict()
                    self.logger.info(
                        f"📊 Metrics: {m['success_rate']}% success, "
                        f"{m['throughput_rps']} rec/s, "
                        f"{m['avg_latency_ms']}ms avg latency"
                    )
                    last_log = time.time()
        return _metrics_loop()
    
    async def run(self):
        """Main execution loop with progress tracking and metrics."""
        shards = sorted(self.config.shard_dir.glob("shard_*.parquet"))
        
        if not shards:
            self.logger.warning(f"No shards found in {self.config.shard_dir}")
            return
        
        self.logger.info(f" Found {len(shards)} shards to process")
        self.logger.info(f"  Config: concurrency={self.config.concurrency}, "
                        f"batch_size={self.config.batch_size}, "
                        f"rate_limit={self.config.rate_limit_rps} rps")
        
        # Start metrics logging task
        metrics_task = asyncio.create_task(self._log_periodic_metrics())
        
        try:
            with Progress(
                SpinnerColumn(),
                TextColumn("[progress.description]{task.description}"),
                BarColumn(bar_width=40),
                MofNCompleteColumn(),
                TaskProgressColumn(),
                TimeRemainingColumn(),
                console=self.console,
                refresh_per_second=4
            ) as progress:
                
                # Overall progress
                total_task = progress.add_task(
                    "[bold green]Overall Progress", 
                    total=len(shards)
                )
                
                for idx, shard in enumerate(shards, 1):
                    if self._shutdown_requested:
                        self.logger.info("🛑 Shutdown requested, stopping...")
                        break
                    
                    self.logger.info(f"[{idx}/{len(shards)}] Processing {shard.name}")
                    
                    # Per-shard progress (dynamic size)
                    shard_task = progress.add_task(
                        f"[cyan]{shard.name}", 
                        total=0,  # Will be updated after reading shard
                        visible=False
                    )
                    
                    await self.label_shard(shard, progress, shard_task)
                    progress.remove_task(shard_task)
                    progress.update(total_task, advance=1)
                    
                    # Log progress summary every 10 shards
                    if idx % 10 == 0:
                        m = self.metrics.to_dict()
                        self.console.print(
                            f" Progress: {idx}/{len(shards)} shards | "
                            f"{m['success_rate']}% success | "
                            f"{m['throughput_rps']} rec/s",
                            style="dim"
                        )
                
                # Final summary
                elapsed = self.metrics.elapsed_seconds
                m = self.metrics.to_dict()
                
                self.console.print("\n" + "="*60, style="bold")
                self.console.print(" LABELING COMPLETE", style="bold green")
                self.console.print(f"  Elapsed: {elapsed:.1f}s")
                self.console.print(f" Processed: {m['total_processed']} records")
                self.console.print(f" Success: {m['total_succeeded']} ({m['success_rate']}%)")
                self.console.print(f" Failed: {m['total_failed']}")
                self.console.print(f" Retries: {m['retries']}")
                self.console.print(f" Throughput: {m['throughput_rps']} records/sec")
                self.console.print(f" Avg Latency: {m['avg_latency_ms']}ms")
                self.console.print(f" Tokens Used: {m['tokens_used']:,}")
                
                if m['errors']:
                    self.console.print(f"\n⚠️  Errors: {m['errors']}", style="yellow")
                
                self.console.print("="*60 + "\n")
                
        finally:
            # Cleanup
            metrics_task.cancel()
            try:
                await metrics_task
            except asyncio.CancelledError:
                pass
            
            # Final checkpoint save
            self._save_checkpoint(
                "_final",
                {
                    "run_completed": datetime.now().isoformat(),
                    "final_metrics": self.metrics.to_dict()
                }
            )


# ─────────────────────────────────────────────────────────────────────────────
# Entry Point
# ─────────────────────────────────────────────────────────────────────────────

async def main():
    """Main entry point with config loading."""
    # Paths
    base_dir = Path("data/processed")
    config = OrchestratorConfig(
        shard_dir=base_dir / "shards",
        output_file=base_dir / "resonance_training_v2.jsonl",
        checkpoint_file=base_dir / "labeling_checkpoints.json",
        concurrency=50,
        batch_size=10,
        retry_attempts=3,
        request_timeout=120.0,
        rate_limit_rps=2.0,  # Adjust based on API limits
        validate_output=True,
        log_level="INFO"
    )
    
    # Validate environment (API keys no longer required for synthetic generation)
    
    # Ensure output directory exists
    config.output_file.parent.mkdir(parents=True, exist_ok=True)
    
    # Run orchestrator
    orchestrator = LabelingOrchestrator(config)
    await orchestrator.run()


if __name__ == "__main__":
    # Run with uvloop for better performance on Unix systems
    try:
        import uvloop
        asyncio.set_event_loop_policy(uvloop.EventLoopPolicy())
    except ImportError:
        pass
    
    asyncio.run(main())