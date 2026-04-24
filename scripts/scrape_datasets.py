#!/usr/bin/env python3
"""
Production-grade dataset scraper for educational research data.

Features:
- Secure credential management via environment variables
- Robust retry logic with exponential backoff
- Async HTTP support for concurrent downloads
- Schema validation for downloaded datasets
- Structured JSON logging
- CLI interface with argparse
- Checksum verification for data integrity
- Rate limiting and respectful scraping practices
"""

import os
import sys
import csv
import json
import hashlib
import logging
import asyncio
import argparse
from pathlib import Path
from datetime import datetime, timedelta
from typing import Optional, Dict, List, Union, Literal
from dataclasses import dataclass, field, asdict
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError
from urllib.parse import urlencode, urlparse
import httpx  # Modern async HTTP client
from pydantic import BaseModel, Field, validator, ConfigDict
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn
from rich.logging import RichHandler

# ============================================================================
# Configuration Models (Pydantic)
# ============================================================================

class ScraperConfig(BaseModel):
    """Configuration for the dataset scraper."""
    model_config = ConfigDict(
        env_prefix="SCRAPER_",
        env_file=".env",
        extra="forbid"
    )
    
    # API Configuration
    scrapedo_token: str = Field(..., description="Scrape.do API token")
    scrapedo_base_url: str = Field(default="http://api.scrape.do", description="Scrape.do API base URL")
    
    # Download Settings
    timeout_seconds: int = Field(default=300, ge=30, le=1800, description="Request timeout in seconds")
    max_retries: int = Field(default=3, ge=1, le=10, description="Maximum retry attempts")
    retry_delay_base: float = Field(default=2.0, ge=0.5, le=10.0, description="Base delay for exponential backoff (seconds)")
    retry_delay_max: float = Field(default=60.0, ge=10.0, le=300.0, description="Maximum retry delay (seconds)")
    
    # Rate Limiting
    requests_per_minute: int = Field(default=10, ge=1, le=60, description="Max requests per minute")
    
    # Output Settings
    output_dir: Path = Field(default=Path("data/raw/pedagogical"), description="Output directory for downloaded files")
    validate_checksums: bool = Field(default=True, description="Verify file integrity with SHA256 checksums")
    
    # Logging
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = Field(default="INFO")
    log_json: bool = Field(default=False, description="Output logs in JSON format")
    log_file: Optional[Path] = Field(default=None, description="Optional log file path")
    
    @validator('output_dir')
    def validate_output_dir(cls, v):
        """Ensure output directory is writable."""
        v.mkdir(parents=True, exist_ok=True)
        if not os.access(v, os.W_OK):
            raise ValueError(f"Output directory not writable: {v}")
        return v


class DatasetTarget(BaseModel):
    """Definition of a dataset to download."""
    model_config = ConfigDict(frozen=True)
    
    name: str = Field(..., description="Human-readable name of the dataset")
    url: str = Field(..., description="Source URL for the dataset")
    output_filename: str = Field(..., description="Filename for the downloaded file")
    expected_rows: Optional[int] = Field(default=None, description="Expected number of data rows for validation")
    expected_columns: Optional[List[str]] = Field(default=None, description="Expected CSV column headers")
    checksum_sha256: Optional[str] = Field(default=None, description="Expected SHA256 checksum for integrity verification")
    content_type: Literal["csv", "json", "jsonl", "txt"] = Field(default="csv", description="Expected file format")
    
    @property
    def output_path(self, base_dir: Path) -> Path:
        """Get the full output path for this dataset."""
        return base_dir / self.output_filename


# ============================================================================
# Enhanced Logging Setup
# ============================================================================

def setup_logging(config: ScraperConfig) -> logging.Logger:
    """Configure structured logging with optional JSON output."""
    
    # Clear existing handlers
    root_logger = logging.getLogger()
    root_logger.handlers.clear()
    
    # Set root level
    root_logger.setLevel(getattr(logging, config.log_level))
    
    if config.log_json:
        # JSON formatter for structured logging
        class JSONFormatter(logging.Formatter):
            def format(self, record: logging.LogRecord) -> str:
                log_entry = {
                    "timestamp": datetime.utcnow().isoformat() + "Z",
                    "level": record.levelname,
                    "logger": record.name,
                    "message": record.getMessage(),
                    "module": record.module,
                    "function": record.funcName,
                    "line": record.lineno,
                }
                if record.exc_info:
                    log_entry["exception"] = self.formatException(record.exc_info)
                return json.dumps(log_entry)
        
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(JSONFormatter())
    else:
        # Rich handler for pretty console output
        handler = RichHandler(
            rich_tracebacks=True,
            tracebacks_show_locals=config.log_level == "DEBUG",
            markup=True
        )
        handler.setFormatter(logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            datefmt='[%X]'
        ))
    
    root_logger.addHandler(handler)
    
    # Optional file handler
    if config.log_file:
        config.log_file.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(config.log_file, mode='a', encoding='utf-8')
        file_handler.setFormatter(logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
        ))
        root_logger.addHandler(file_handler)
    
    return logging.getLogger("dataset_scraper")


# ============================================================================
# Download Manager with Retry Logic
# ============================================================================

class DownloadError(Exception):
    """Custom exception for download failures."""
    def __init__(self, message: str, retryable: bool = True, status_code: Optional[int] = None):
        super().__init__(message)
        self.retryable = retryable
        self.status_code = status_code


class DownloadManager:
    """Manages HTTP downloads with retry logic, rate limiting, and integrity checks."""
    
    def __init__(self, config: ScraperConfig, logger: logging.Logger):
        self.config = config
        self.logger = logger
        self._last_request_time: Optional[datetime] = None
        self._request_count: int = 0
        
    async def _respect_rate_limit(self) -> None:
        """Enforce rate limiting between requests."""
        if self._last_request_time:
            elapsed = datetime.now() - self._last_request_time
            min_interval = timedelta(seconds=60 / self.config.requests_per_minute)
            if elapsed < min_interval:
                wait_time = (min_interval - elapsed).total_seconds()
                self.logger.debug(f"Rate limiting: waiting {wait_time:.2f}s")
                await asyncio.sleep(wait_time)
        self._last_request_time = datetime.now()
        self._request_count += 1
        
    async def _fetch_with_retry(
        self,
        url: str,
        client: httpx.AsyncClient
    ) -> bytes:
        """Fetch URL content with exponential backoff retry logic."""
        
        last_exception: Optional[Exception] = None
        
        for attempt in range(self.config.max_retries + 1):
            try:
                await self._respect_rate_limit()
                
                self.logger.debug(f"Request attempt {attempt + 1}/{self.config.max_retries + 1} for {url}")
                
                response = await client.get(
                    url,
                    timeout=self.config.timeout_seconds,
                    headers={
                        'User-Agent': 'EducationalDatasetScraper/1.0 (Research; +https://github.com/your-repo)',
                        'Accept': '*/*',
                    }
                )
                response.raise_for_status()
                
                content = response.content
                self.logger.info(f"✓ Downloaded {len(content):,} bytes from {url}")
                return content
                
            except httpx.HTTPStatusError as e:
                last_exception = e
                status_code = e.response.status_code
                
                # Non-retryable errors
                if status_code in [400, 401, 403, 404, 410]:
                    raise DownloadError(
                        f"HTTP {status_code}: {e.response.text[:200]}",
                        retryable=False,
                        status_code=status_code
                    )
                
                self.logger.warning(f"⚠ HTTP {status_code} on attempt {attempt + 1}: {e}")
                
            except httpx.TimeoutException as e:
                last_exception = e
                self.logger.warning(f"⚠ Timeout on attempt {attempt + 1}: {e}")
                
            except httpx.RequestError as e:
                last_exception = e
                self.logger.warning(f"⚠ Request error on attempt {attempt + 1}: {e}")
                
            except Exception as e:
                last_exception = e
                self.logger.warning(f"⚠ Unexpected error on attempt {attempt + 1}: {type(e).__name__}: {e}")
            
            # Exponential backoff before retry
            if attempt < self.config.max_retries:
                delay = min(
                    self.config.retry_delay_base * (2 ** attempt),
                    self.config.retry_delay_max
                )
                # Add jitter to prevent thundering herd
                jitter = delay * 0.1 * (0.5 - asyncio.get_event_loop().time() % 1)
                total_delay = delay + jitter
                
                self.logger.info(f"⏳ Retrying in {total_delay:.2f}s (attempt {attempt + 2}/{self.config.max_retries + 1})")
                await asyncio.sleep(total_delay)
        
        # All retries exhausted
        error_msg = f"Failed after {self.config.max_retries + 1} attempts: {type(last_exception).__name__}: {last_exception}"
        raise DownloadError(error_msg, retryable=True)
    
    async def download_via_scrapedo(
        self,
        target_url: str,
        output_path: Path
    ) -> bool:
        """Download file using Scrape.do API with full error handling."""
        
        # Construct Scrape.do API URL
        api_url = f"{self.config.scrapedo_base_url}?token={self.config.scrapedo_token}&url={target_url}"
        
        self.logger.info(f"📥 Starting download: {target_url}")
        self.logger.debug(f"Via Scrape.do: {api_url[:100]}...")
        
        try:
            async with httpx.AsyncClient(
                follow_redirects=True,
                verify=True,
                http2=True
            ) as client:
                
                content = await self._fetch_with_retry(api_url, client)
                
                # Ensure output directory exists
                output_path.parent.mkdir(parents=True, exist_ok=True)
                
                # Write with atomic write pattern (write to temp, then rename)
                temp_path = output_path.with_suffix('.tmp')
                with open(temp_path, 'wb') as f:
                    f.write(content)
                temp_path.rename(output_path)
                
                # Calculate and log checksum
                if self.config.validate_checksums:
                    checksum = hashlib.sha256(content).hexdigest()
                    self.logger.info(f"🔐 SHA256: {checksum[:16]}...")
                    
                    # Store checksum in sidecar file
                    checksum_path = output_path.with_suffix('.sha256')
                    with open(checksum_path, 'w') as f:
                        f.write(f"{checksum}  {output_path.name}\n")
                
                self.logger.info(f"✅ Successfully saved to {output_path} ({len(content):,} bytes)")
                return True
                
        except DownloadError as e:
            if not e.retryable:
                self.logger.error(f"❌ Non-retryable error: {e}")
            else:
                self.logger.error(f"❌ Download failed after retries: {e}")
            return False
            
        except Exception as e:
            self.logger.exception(f"❌ Unexpected error during download: {e}")
            return False


# ============================================================================
# Data Validation
# ============================================================================

class DataValidator:
    """Validates downloaded dataset files."""
    
    @staticmethod
    def validate_csv(
        file_path: Path,
        expected_rows: Optional[int] = None,
        expected_columns: Optional[List[str]] = None,
        logger: Optional[logging.Logger] = None
    ) -> Dict[str, Union[bool, str, int, List[str]]]:
        """Validate a CSV file structure and content."""
        
        result = {
            "valid": True,
            "message": "Validation passed",
            "row_count": 0,
            "columns": [],
            "warnings": []
        }
        
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                reader = csv.reader(f)
                
                # Read and validate header
                try:
                    header = next(reader)
                    result["columns"] = header
                    
                    if expected_columns and header != expected_columns:
                        result["valid"] = False
                        result["message"] = f"Column mismatch. Expected: {expected_columns}, Got: {header}"
                        return result
                        
                except StopIteration:
                    result["valid"] = False
                    result["message"] = "CSV file is empty"
                    return result
                
                # Count data rows
                row_count = sum(1 for _ in reader)
                result["row_count"] = row_count
                
                if expected_rows and row_count != expected_rows:
                    result["warnings"].append(
                        f"Row count mismatch: expected {expected_rows}, got {row_count}"
                    )
                
                if row_count == 0:
                    result["warnings"].append("CSV contains only header, no data rows")
                    
        except UnicodeDecodeError as e:
            result["valid"] = False
            result["message"] = f"Encoding error: {e}. Try specifying encoding."
        except csv.Error as e:
            result["valid"] = False
            result["message"] = f"CSV parsing error: {e}"
        except FileNotFoundError:
            result["valid"] = False
            result["message"] = f"File not found: {file_path}"
        except Exception as e:
            result["valid"] = False
            result["message"] = f"Validation error: {type(e).__name__}: {e}"
        
        if logger:
            if result["valid"]:
                logger.info(f"✓ CSV validation passed: {result['row_count']} rows, {len(result['columns'])} columns")
                if result["warnings"]:
                    for warning in result["warnings"]:
                        logger.warning(f"⚠ {warning}")
            else:
                logger.error(f"✗ CSV validation failed: {result['message']}")
        
        return result
    
    @staticmethod
    def verify_checksum(file_path: Path, expected_checksum: str) -> bool:
        """Verify file integrity using SHA256 checksum."""
        try:
            sha256 = hashlib.sha256()
            with open(file_path, 'rb') as f:
                for chunk in iter(lambda: f.read(8192), b''):
                    sha256.update(chunk)
            
            actual = sha256.hexdigest()
            if actual.lower() == expected_checksum.lower():
                return True
            else:
                logging.getLogger("dataset_scraper").warning(
                    f"Checksum mismatch! Expected: {expected_checksum[:16]}..., Got: {actual[:16]}..."
                )
                return False
        except Exception as e:
            logging.getLogger("dataset_scraper").error(f"Checksum verification failed: {e}")
            return False


# ============================================================================
# Dataset Definitions
# ============================================================================

def get_target_datasets() -> List[DatasetTarget]:
    """Return list of datasets to download."""
    return [
        DatasetTarget(
            name="Monash EDM2022 Bloom's Taxonomy",
            url="https://raw.githubusercontent.com/SteveLEEEEE/EDM2022CLO/main/data/sample_full.csv",
            output_filename="monash_edm2022_bloom_taxonomy.csv",
            expected_rows=21380,
            expected_columns=["id", "course", "subject", "text", "labels", "mode", "timestamp", "generator", "grader"],
            content_type="csv"
        ),
        # Add more datasets here as needed
        # DatasetTarget(
        #     name="MOOC-Radar Dataset",
        #     url="https://example.com/mooc-radar-data.csv",
        #     output_filename="mooc_radar_dataset.csv",
        #     content_type="csv"
        # ),
    ]


# ============================================================================
# Main Execution
# ============================================================================

async def process_dataset(
    target: DatasetTarget,
    download_mgr: DownloadManager,
    config: ScraperConfig,
    logger: logging.Logger,
    console: Console
) -> bool:
    """Process a single dataset: download and validate."""
    
    output_path = config.output_dir / target.output_filename
    
    # Skip if file already exists and is valid
    if output_path.exists():
        logger.info(f"⏭ File exists: {output_path.name}")
        if config.validate_checksums and target.checksum_sha256:
            if DataValidator.verify_checksum(output_path, target.checksum_sha256):
                logger.info("✓ Checksum verified, skipping download")
                return True
            else:
                logger.warning("⚠ Checksum mismatch, re-downloading...")
        else:
            # Quick validation
            if target.content_type == "csv":
                validation = DataValidator.validate_csv(
                    output_path,
                    expected_rows=target.expected_rows,
                    expected_columns=target.expected_columns,
                    logger=logger
                )
                if validation["valid"]:
                    return True
    
    # Download
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
        console=console,
        transient=True
    ) as progress:
        task = progress.add_task(f"Downloading {target.name}...", total=None)
        success = await download_mgr.download_via_scrapedo(target.url, output_path)
    
    if not success:
        logger.error(f"✗ Failed to download: {target.name}")
        return False
    
    # Post-download validation
    if target.content_type == "csv":
        validation = DataValidator.validate_csv(
            output_path,
            expected_rows=target.expected_rows,
            expected_columns=target.expected_columns,
            logger=logger
        )
        if not validation["valid"]:
            logger.error(f"✗ Validation failed: {validation['message']}")
            return False
    
    logger.info(f"✅ Completed: {target.name}")
    return True


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Production-grade educational dataset scraper",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter
    )
    
    parser.add_argument(
        '--config',
        type=Path,
        default=Path('.env'),
        help='Path to configuration file'
    )
    parser.add_argument(
        '--output-dir',
        type=Path,
        help='Override output directory'
    )
    parser.add_argument(
        '--dataset',
        type=str,
        action='append',
        help='Download specific dataset by name (can be repeated)'
    )
    parser.add_argument(
        '--dry-run',
        action='store_true',
        help='Show what would be downloaded without actually downloading'
    )
    parser.add_argument(
        '--validate-only',
        action='store_true',
        help='Only validate existing files, do not download'
    )
    parser.add_argument(
        '--log-json',
        action='store_true',
        help='Output logs in JSON format'
    )
    parser.add_argument(
        '-v', '--verbose',
        action='store_true',
        help='Enable debug logging'
    )
    
    return parser.parse_args()


async def main_async(args: argparse.Namespace) -> int:
    """Async main entry point."""
    
    # Load configuration
    try:
        config = ScraperConfig(_env_file=args.config)
    except Exception as e:
        print(f"❌ Configuration error: {e}", file=sys.stderr)
        print("\nRequired environment variables:", file=sys.stderr)
        for field_name in ScraperConfig.model_fields:
            if ScraperConfig.model_fields[field_name].is_required():
                print(f"  - SCRAPER_{field_name.upper()}", file=sys.stderr)
        return 1
    
    # Apply CLI overrides
    if args.output_dir:
        config.output_dir = args.output_dir
    if args.log_json:
        config.log_json = True
    if args.verbose:
        config.log_level = "DEBUG"
    
    # Setup logging
    logger = setup_logging(config)
    console = Console()
    
    logger.info(f"🚀 Dataset Scraper v1.0 initialized")
    logger.debug(f"Config: {asdict(config)}")
    
    # Initialize components
    download_mgr = DownloadManager(config, logger)
    
    # Filter datasets if specified
    targets = get_target_datasets()
    if args.dataset:
        targets = [t for t in targets if t.name in args.dataset]
        if not targets:
            logger.error(f"No datasets found matching: {args.dataset}")
            return 1
    
    logger.info(f"📋 Processing {len(targets)} dataset(s)")
    
    if args.dry_run:
        logger.info("🔍 DRY RUN MODE - No files will be downloaded")
        for target in targets:
            logger.info(f"  • {target.name} → {target.output_filename}")
        return 0
    
    if args.validate_only:
        logger.info("🔍 VALIDATE ONLY MODE - Checking existing files")
        all_valid = True
        for target in targets:
            output_path = config.output_dir / target.output_filename
            if not output_path.exists():
                logger.warning(f"⚠ Not found: {output_path}")
                all_valid = False
                continue
            
            if target.content_type == "csv":
                validation = DataValidator.validate_csv(
                    output_path,
                    expected_rows=target.expected_rows,
                    expected_columns=target.expected_columns,
                    logger=logger
                )
                if not validation["valid"]:
                    all_valid = False
        
        return 0 if all_valid else 1
    
    # Process datasets
    results = []
    for target in targets:
        console.print(f"\n[bold blue]▶ Processing:[/bold blue] {target.name}")
        success = await process_dataset(target, download_mgr, config, logger, console)
        results.append((target.name, success))
    
    # Summary
    console.print("\n" + "="*60)
    console.print("[bold]Download Summary[/bold]")
    console.print("="*60)
    
    success_count = sum(1 for _, success in results if success)
    for name, success in results:
        status = "✅" if success else "❌"
        console.print(f"{status} {name}")
    
    console.print(f"\n[bold]Result:[/bold] {success_count}/{len(results)} successful")
    
    return 0 if success_count == len(results) else 1


def main() -> int:
    """Synchronous entry point."""
    args = parse_args()
    
    try:
        return asyncio.run(main_async(args))
    except KeyboardInterrupt:
        print("\n⚠ Interrupted by user", file=sys.stderr)
        return 130
    except Exception as e:
        print(f"\n❌ Fatal error: {e}", file=sys.stderr)
        if os.environ.get('DEBUG'):
            import traceback
            traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())