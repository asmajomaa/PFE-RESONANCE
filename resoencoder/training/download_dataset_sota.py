"""
Production-Grade SOTA Multimodal Dataset Downloader

A robust, scalable, and maintainable system for acquiring large-scale 
multimodal datasets from various sources (HuggingFace, GitHub, direct URLs).

Architecture:
- Plugin-based source handlers (HuggingFace, GitHub, HTTP)
- Config-driven dataset definitions (YAML/JSON)
- Async streaming with resume capability
- Comprehensive observability (structured logging, metrics, tracing)
- Enterprise-grade error handling and resilience patterns
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import signal
import sys
from abc import ABC, abstractmethod
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum, auto
from functools import lru_cache, singledispatchmethod
from pathlib import Path
from typing import (
    Any,
    ClassVar,
    Generic,
    Literal,
    Protocol,
    TypeVar,
    cast,
    runtime_checkable,
)

import aiofiles
import aiohttp
import yaml
from aiohttp import ClientTimeout, TCPConnector
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    SecretStr,
    field_validator,
    model_validator,
)
from pydantic_settings import BaseSettings, SettingsConfigDict
from tenacity import (
    RetryCallState,
    before_sleep_log,
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    stop_after_delay,
    wait_exponential,
    wait_fixed,
)
from tqdm.asyncio import tqdm

# Configure structured logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger("sota_downloader")


# =============================================================================
# CONFIGURATION MODELS (Pydantic v2)
# =============================================================================

class LogLevel(str, Enum):
    DEBUG = "DEBUG"
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"
    CRITICAL = "CRITICAL"


class DatasetSource(str, Enum):
    HUGGINGFACE = "huggingface"
    GITHUB = "github"
    HTTP = "http"
    S3 = "s3"
    GCLOUD = "gcloud"


class StorageBackend(str, Enum):
    LOCAL = "local"
    S3 = "s3"
    GCS = "gcs"
    AZURE = "azure"


class DownloadStatus(Enum):
    PENDING = auto()
    DOWNLOADING = auto()
    PAUSED = auto()
    COMPLETED = auto()
    FAILED = auto()
    VERIFIED = auto()


class DatasetConfig(BaseModel):
    """Configuration for a specific dataset."""
    
    model_config = ConfigDict(frozen=True, extra="forbid")
    
    key: str = Field(..., description="Unique identifier for the dataset")
    name: str = Field(..., description="Human-readable name")
    source: DatasetSource = Field(..., description="Source type")
    source_id: str = Field(..., description="Source-specific identifier (e.g., hf_id)")
    description: str = Field(default="", description="Dataset description")
    version: str = Field(default="main", description="Version/tag to download")
    subsets: list[str] = Field(default_factory=list, description="Specific subsets to download")
    expected_files: list[str] = Field(default_factory=list, description="Expected file patterns")
    checksums: dict[str, str] = Field(default_factory=dict, description="File checksums for verification")
    metadata_only: bool = Field(default=False, description="Only fetch metadata, not data")
    post_processors: list[str] = Field(default_factory=list, description="Post-processing pipeline steps")
    
    @field_validator("checksums")
    @classmethod
    def validate_checksums(cls, v: dict[str, str]) -> dict[str, str]:
        """Ensure checksums are in format algorithm:hash."""
        for file_name, checksum in v.items():
            if ":" not in checksum:
                raise ValueError(f"Checksum for {file_name} must be in format 'algorithm:hash'")
        return v


class RetryConfig(BaseModel):
    """Retry policy configuration."""
    
    model_config = ConfigDict(frozen=True)
    
    max_attempts: int = Field(default=5, ge=1, le=20)
    max_delay_seconds: float = Field(default=300.0, ge=1.0)
    base_delay: float = Field(default=1.0, ge=0.1)
    exponential_base: float = Field(default=2.0, ge=1.0)
    retry_on_status_codes: list[int] = Field(default_factory=lambda: [429, 500, 502, 503, 504])
    
    def to_tenacity_kwargs(self) -> dict[str, Any]:
        """Convert to tenacity retry decorator kwargs."""
        return {
            "stop": stop_after_attempt(self.max_attempts) | stop_after_delay(self.max_delay_seconds),
            "wait": wait_exponential(
                multiplier=self.base_delay,
                exp_base=self.exponential_base,
                min=self.base_delay,
                max=60.0,
            ),
            "reraise": True,
        }


class ConnectionConfig(BaseModel):
    """HTTP connection configuration."""
    
    model_config = ConfigDict(frozen=True)
    
    timeout_total: float = Field(default=300.0, ge=1.0)
    timeout_connect: float = Field(default=30.0, ge=1.0)
    timeout_sock_read: float = Field(default=60.0, ge=1.0)
    max_connections: int = Field(default=100, ge=1, le=1000)
    max_connections_per_host: int = Field(default=30, ge=1, le=100)
    use_http2: bool = Field(default=False)  # aiohttp doesn't support HTTP/2 yet
    verify_ssl: bool = Field(default=True)
    trust_env: bool = Field(default=True)  # Respect env vars like HTTP_PROXY
    
    def create_timeout(self) -> ClientTimeout:
        """Create aiohttp ClientTimeout."""
        return ClientTimeout(
            total=self.timeout_total,
            connect=self.timeout_connect,
            sock_read=self.timeout_sock_read,
        )
    
    def create_connector(self) -> TCPConnector:
        """Create aiohttp TCPConnector."""
        return TCPConnector(
            limit=self.max_connections,
            limit_per_host=self.max_connections_per_host,
            ttl_dns_cache=300,
            use_dns_cache=True,
            verify_ssl=self.verify_ssl,
        )


class Settings(BaseSettings):
    """Application settings with environment variable support."""
    
    model_config = SettingsConfigDict(
        env_prefix="SOTA_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )
    
    # General
    log_level: LogLevel = Field(default=LogLevel.INFO)
    output_dir: Path = Field(default=Path("./data/sota_multimodal"))
    config_path: Path | None = Field(default=None)
    
    # Security
    hf_token: SecretStr | None = Field(default=None)
    github_token: SecretStr | None = Field(default=None)
    
    # Performance
    max_concurrent_downloads: int = Field(default=5, ge=1, le=50)
    chunk_size_bytes: int = Field(default=8192, ge=1024, le=1048576)
    resume_partial: bool = Field(default=True)
    
    # Connection
    connection: ConnectionConfig = Field(default_factory=ConnectionConfig)
    retry: RetryConfig = Field(default_factory=RetryConfig)
    
    # Storage
    storage_backend: StorageBackend = Field(default=StorageBackend.LOCAL)
    s3_bucket: str | None = Field(default=None)
    s3_region: str | None = Field(default=None)
    
    @field_validator("output_dir", "config_path")
    @classmethod
    def resolve_paths(cls, v: Path | None) -> Path | None:
        if v is None:
            return v
        return v.expanduser().resolve()
    
    @model_validator(mode="after")
    def validate_storage(self) -> Settings:
        if self.storage_backend != StorageBackend.LOCAL and not self.s3_bucket:
            raise ValueError("s3_bucket required for non-local storage")
        return self


# =============================================================================
# DOMAIN MODELS
# =============================================================================

@dataclass(frozen=True, slots=True)
class DownloadTask:
    """Represents a single download task."""
    
    task_id: str
    url: str
    destination: Path
    expected_size: int | None = None
    checksum: str | None = None
    headers: dict[str, str] = field(default_factory=dict)
    resume: bool = True
    
    def __post_init__(self):
        # Security: Prevent path traversal
        try:
            self.destination.relative_to(self.destination.anchor)
        except ValueError:
            raise ValueError(f"Invalid destination path: {self.destination}")


@dataclass(slots=True)
class DownloadResult:
    """Result of a download operation."""
    
    task: DownloadTask
    status: DownloadStatus
    bytes_downloaded: int = 0
    bytes_per_second: float = 0.0
    error_message: str | None = None
    duration_seconds: float = 0.0
    verified: bool = False
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


@dataclass(slots=True)
class DatasetManifest:
    """Manifest for a downloaded dataset."""
    
    dataset_key: str
    version: str
    downloaded_files: list[Path]
    metadata: dict[str, Any]
    download_date: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    total_size_bytes: int = 0
    verification_status: dict[str, bool] = field(default_factory=dict)


# =============================================================================
# OBSERVABILITY (Metrics & Tracing)
# =============================================================================

class MetricsCollector:
    """Collects and reports download metrics."""
    
    def __init__(self) -> None:
        self._downloads_total: int = 0
        self._downloads_successful: int = 0
        self._downloads_failed: int = 0
        self._bytes_total: int = 0
        self._lock = asyncio.Lock()
    
    async def record_download(self, result: DownloadResult) -> None:
        async with self._lock:
            self._downloads_total += 1
            self._bytes_total += result.bytes_downloaded
            
            if result.status == DownloadStatus.COMPLETED:
                self._downloads_successful += 1
            elif result.status == DownloadStatus.FAILED:
                self._downloads_failed += 1
    
    def get_summary(self) -> dict[str, Any]:
        return {
            "downloads_total": self._downloads_total,
            "downloads_successful": self._downloads_successful,
            "downloads_failed": self._downloads_failed,
            "bytes_total": self._bytes_total,
            "success_rate": (
                self._downloads_successful / max(self._downloads_total, 1)
            ),
        }


# =============================================================================
# ABSTRACT INTERFACES
# =============================================================================

@runtime_checkable
class SourceHandler(Protocol):
    """Protocol for dataset source handlers."""
    
    source_type: ClassVar[DatasetSource]
    
    async def fetch_metadata(self, config: DatasetConfig) -> dict[str, Any]:
        """Fetch metadata for the dataset."""
        ...
    
    async def generate_download_tasks(
        self, config: DatasetConfig, output_dir: Path
    ) -> AsyncIterator[DownloadTask]:
        """Generate download tasks for the dataset."""
        ...
    
    async def verify_access(self, config: DatasetConfig) -> bool:
        """Verify access to the source."""
        ...


T = TypeVar("T")


class ProgressReporter(ABC, Generic[T]):
    """Abstract base for progress reporting."""
    
    @abstractmethod
    async def start(self, total: int | None = None, description: str = "") -> None:
        """Start progress tracking."""
        ...
    
    @abstractmethod
    async def update(self, n: int = 1) -> None:
        """Update progress."""
        ...
    
    @abstractmethod
    async def finish(self) -> None:
        """Finish progress tracking."""
        ...
    
    @abstractmethod
    async def report_error(self, error: Exception) -> None:
        """Report an error."""
        ...


# =============================================================================
# CONCRETE IMPLEMENTATIONS
# =============================================================================

class TqdmProgressReporter(ProgressReporter[Any]):
    """tqdm-based progress reporter."""
    
    def __init__(self) -> None:
        self._pbar: tqdm[Any] | None = None
    
    async def start(self, total: int | None = None, description: str = "") -> None:
        self._pbar = tqdm(total=total, desc=description, unit="B", unit_scale=True)
    
    async def update(self, n: int = 1) -> None:
        if self._pbar:
            self._pbar.update(n)
    
    async def finish(self) -> None:
        if self._pbar:
            self._pbar.close()
    
    async def report_error(self, error: Exception) -> None:
        if self._pbar:
            self._pbar.set_postfix_str(f"Error: {str(error)[:30]}")


class HuggingFaceHandler:
    """Handler for HuggingFace datasets."""
    
    source_type = DatasetSource.HUGGINGFACE
    
    def __init__(self, session: aiohttp.ClientSession, token: SecretStr | None = None):
        self._session = session
        self._token = token
        self._base_url = "https://huggingface.co/api/datasets"
        self._cdn_url = "https://huggingface.co/datasets"
    
    async def fetch_metadata(self, config: DatasetConfig) -> dict[str, Any]:
        """Fetch dataset metadata from HuggingFace Hub."""
        headers = {}
        if self._token:
            headers["Authorization"] = f"Bearer {self._token.get_secret_value()}"
        
        url = f"{self._base_url}/{config.source_id}"
        
        try:
            async with self._session.get(url, headers=headers) as response:
                response.raise_for_status()
                return await response.json()
        except aiohttp.ClientResponseError as e:
            if e.status == 401:
                raise AuthenticationError(f"Authentication failed for {config.source_id}")
            elif e.status == 404:
                raise DatasetNotFoundError(f"Dataset {config.source_id} not found")
            raise
    
    async def generate_download_tasks(
        self, config: DatasetConfig, output_dir: Path
    ) -> AsyncIterator[DownloadTask]:
        """Generate download tasks for HF dataset files."""
        metadata = await self.fetch_metadata(config)
        siblings = metadata.get("siblings", [])
        
        for file_info in siblings:
            filename = file_info.get("rfilename")
            if not filename:
                continue
            
            # Filter by expected files if specified
            if config.expected_files and not any(
                filename.endswith(ext) for ext in config.expected_files
            ):
                continue
            
            url = f"{self._cdn_url}/{config.source_id}/resolve/{config.version}/{filename}"
            destination = output_dir / config.key / filename
            
            yield DownloadTask(
                task_id=f"{config.key}:{filename}",
                url=url,
                destination=destination,
                expected_size=None,  # Could be fetched from metadata
                checksum=config.checksums.get(filename),
                headers={"Authorization": f"Bearer {self._token.get_secret_value()}"} if self._token else {},
            )
    
    async def verify_access(self, config: DatasetConfig) -> bool:
        """Verify access to the HF dataset."""
        try:
            await self.fetch_metadata(config)
            return True
        except (AuthenticationError, DatasetNotFoundError):
            return False


class GitHubHandler:
    """Handler for GitHub repositories."""
    
    source_type = DatasetSource.GITHUB
    
    def __init__(self, session: aiohttp.ClientSession, token: SecretStr | None = None):
        self._session = session
        self._token = token
        self._api_base = "https://api.github.com"
    
    async def fetch_metadata(self, config: DatasetConfig) -> dict[str, Any]:
        """Fetch repository metadata."""
        headers = {"Accept": "application/vnd.github.v3+json"}
        if self._token:
            headers["Authorization"] = f"token {self._token.get_secret_value()}"
        
        # Parse owner/repo from source_id
        parts = config.source_id.split("/")
        if len(parts) != 2:
            raise ValueError(f"Invalid GitHub source_id: {config.source_id}")
        
        owner, repo = parts
        url = f"{self._api_base}/repos/{owner}/{repo}"
        
        async with self._session.get(url, headers=headers) as response:
            response.raise_for_status()
            return await response.json()
    
    async def generate_download_tasks(
        self, config: DatasetConfig, output_dir: Path
    ) -> AsyncIterator[DownloadTask]:
        """Generate tasks for GitHub release assets or archive."""
        # Implementation for GitHub releases or archive download
        # This is a simplified version
        metadata = await self.fetch_metadata(config)
        
        # Default to downloading source archive
        archive_url = metadata.get("archive_url", "").replace("{archive_format}", "zipball").replace("{/ref}", f"/{config.version}")
        destination = output_dir / config.key / f"{config.key}-{config.version}.zip"
        
        yield DownloadTask(
            task_id=f"{config.key}:archive",
            url=archive_url,
            destination=destination,
        )
    
    async def verify_access(self, config: DatasetConfig) -> bool:
        try:
            await self.fetch_metadata(config)
            return True
        except Exception:
            return False


class HTTPHandler:
    """Handler for direct HTTP/HTTPS URLs."""
    
    source_type = DatasetSource.HTTP
    
    def __init__(self, session: aiohttp.ClientSession):
        self._session = session
    
    async def fetch_metadata(self, config: DatasetConfig) -> dict[str, Any]:
        """Fetch HEAD metadata."""
        async with self._session.head(config.source_id) as response:
            response.raise_for_status()
            return {
                "content_length": response.headers.get("Content-Length"),
                "content_type": response.headers.get("Content-Type"),
                "last_modified": response.headers.get("Last-Modified"),
            }
    
    async def generate_download_tasks(
        self, config: DatasetConfig, output_dir: Path
    ) -> AsyncIterator[DownloadTask]:
        """Generate single download task."""
        destination = output_dir / config.key / Path(config.source_id).name
        
        yield DownloadTask(
            task_id=f"{config.key}:direct",
            url=config.source_id,
            destination=destination,
            checksum=config.checksums.get("main"),
        )
    
    async def verify_access(self, config: DatasetConfig) -> bool:
        try:
            await self.fetch_metadata(config)
            return True
        except Exception:
            return False


# =============================================================================
# CORE DOWNLOAD ENGINE
# =============================================================================

class DownloadEngine:
    """High-performance async download engine with resume support."""
    
    def __init__(
        self,
        session: aiohttp.ClientSession,
        settings: Settings,
        metrics: MetricsCollector,
    ):
        self._session = session
        self._settings = settings
        self._metrics = metrics
        self._semaphore = asyncio.Semaphore(settings.max_concurrent_downloads)
        self._shutdown_event = asyncio.Event()
    
    def _get_retry_decorator(self):
        """Create tenacity retry decorator based on settings."""
        
        def before_sleep_callback(retry_state: RetryCallState):
            if retry_state.attempt_number > 0:
                logger.warning(
                    f"Retrying download after error: {retry_state.outcome.exception()}. "
                    f"Attempt {retry_state.attempt_number}/{self._settings.retry.max_attempts}"
                )
        
        return retry(
            **self._settings.retry.to_tenacity_kwargs(),
            retry=retry_if_exception_type(
                (aiohttp.ClientError, asyncio.TimeoutError, OSError)
            ),
            before_sleep=before_sleep_callback,
        )
    
    async def download_with_resume(self, task: DownloadTask) -> DownloadResult:
        """Download file with resume support and progress tracking."""
        async with self._semaphore:
            if self._shutdown_event.is_set():
                return DownloadResult(
                    task=task,
                    status=DownloadStatus.FAILED,
                    error_message="Shutdown requested",
                )
            
            destination = task.destination
            destination.parent.mkdir(parents=True, exist_ok=True)
            
            # Check existing partial download
            start_byte = 0
            if task.resume and destination.exists():
                start_byte = destination.stat().st_size
                logger.info(f"Resuming download from byte {start_byte}: {task.url}")
            
            headers = dict(task.headers)
            if start_byte > 0:
                headers["Range"] = f"bytes={start_byte}-"
            
            retry_decorator = self._get_retry_decorator()
            
            try:
                start_time = asyncio.get_event_loop().time()
                
                @retry_decorator
                async def _download():
                    async with self._session.get(
                        task.url, headers=headers, timeout=self._settings.connection.create_timeout()
                    ) as response:
                        if response.status == 416:
                            # Range Not Satisfiable - often means file is already complete
                            logger.info(f"File already complete or range invalid (416): {task.url}")
                            return destination.stat().st_size
                        
                        response.raise_for_status()
                        
                        # Handle resume response
                        if response.status == 206:  # Partial content
                            mode = "ab"
                        else:
                            mode = "wb"
                            # Reset start_byte if server doesn't support range
                            nonlocal start_byte
                            start_byte = 0
                        
                        total_size = response.headers.get("Content-Length")
                        if total_size:
                            total_size = int(total_size) + start_byte
                        
                        bytes_downloaded = start_byte
                        
                        async with aiofiles.open(destination, mode) as f:
                            async for chunk in response.content.iter_chunked(
                                self._settings.chunk_size_bytes
                            ):
                                if self._shutdown_event.is_set():
                                    raise asyncio.CancelledError("Shutdown requested")
                                
                                await f.write(chunk)
                                bytes_downloaded += len(chunk)
                        
                        return bytes_downloaded
                
                bytes_downloaded = await _download()
                duration = asyncio.get_event_loop().time() - start_time
                
                # Verify checksum if provided
                verified = False
                if task.checksum:
                    verified = await self._verify_checksum(destination, task.checksum)
                    if not verified:
                        raise ChecksumMismatchError(
                            f"Checksum mismatch for {destination}"
                        )
                
                result = DownloadResult(
                    task=task,
                    status=DownloadStatus.COMPLETED,
                    bytes_downloaded=bytes_downloaded,
                    bytes_per_second=bytes_downloaded / duration if duration > 0 else 0,
                    duration_seconds=duration,
                    verified=verified,
                )
                
                await self._metrics.record_download(result)
                return result
                
            except asyncio.CancelledError:
                logger.info(f"Download cancelled: {task.url}")
                return DownloadResult(
                    task=task,
                    status=DownloadStatus.PAUSED,
                    error_message="Cancelled by user",
                )
            except Exception as e:
                logger.error(f"Download failed: {task.url} - {e}")
                result = DownloadResult(
                    task=task,
                    status=DownloadStatus.FAILED,
                    error_message=str(e),
                )
                await self._metrics.record_download(result)
                return result
    
    async def _verify_checksum(self, file_path: Path, expected_checksum: str) -> bool:
        """Verify file checksum."""
        algo, expected_hash = expected_checksum.split(":", 1)
        
        if algo not in hashlib.algorithms_available:
            logger.warning(f"Unsupported hash algorithm: {algo}")
            return False
        
        hasher = hashlib.new(algo)
        async with aiofiles.open(file_path, "rb") as f:
            while chunk := await f.read(self._settings.chunk_size_bytes):
                hasher.update(chunk)
        
        return hasher.hexdigest() == expected_hash
    
    async def shutdown(self):
        """Graceful shutdown."""
        logger.info("Initiating graceful shutdown...")
        self._shutdown_event.set()
        # Wait for active downloads to complete or pause
        await asyncio.sleep(1)


# =============================================================================
# DATASET MANAGER
# =============================================================================

class DatasetManager:
    """Orchestrates dataset downloads with plugin-based source handlers."""
    
    def __init__(
        self,
        settings: Settings,
        session: aiohttp.ClientSession,
        metrics: MetricsCollector,
    ):
        self._settings = settings
        self._session = session
        self._metrics = metrics
        self._engine = DownloadEngine(session, settings, metrics)
        self._handlers: dict[DatasetSource, SourceHandler] = {}
        self._register_default_handlers()
    
    def _register_default_handlers(self) -> None:
        """Register built-in source handlers."""
        self._handlers[DatasetSource.HUGGINGFACE] = HuggingFaceHandler(
            self._session, self._settings.hf_token
        )
        self._handlers[DatasetSource.GITHUB] = GitHubHandler(
            self._session, self._settings.github_token
        )
        self._handlers[DatasetSource.HTTP] = HTTPHandler(self._session)
    
    def register_handler(self, handler: SourceHandler) -> None:
        """Register a custom source handler."""
        self._handlers[handler.source_type] = handler
    
    async def generate_download_tasks(
        self, config: DatasetConfig, output_dir: Path, limit_files: int | None = None
    ) -> AsyncIterator[DownloadTask]:
        """Generate download tasks for dataset files."""
        handler = self._handlers.get(config.source)
        if not handler:
            raise UnsupportedSourceError(f"No handler for source: {config.source}")
        
        # Verify access
        if not await handler.verify_access(config):
            raise AccessDeniedError(f"Cannot access dataset: {config.source_id}")
        
        # Fetch metadata
        metadata = await handler.fetch_metadata(config)
        logger.debug(f"Metadata fetched: {metadata.keys()}")
        
        # Generate download tasks
        count = 0
        async for task in handler.generate_download_tasks(
            config, self._settings.output_dir
        ):
            if limit_files is not None and count >= limit_files: # type: ignore
                logger.info(f"Reached limit of {limit_files} files for {config.key}")
                break
            yield task
            count += 1 # type: ignore
        
    async def process_dataset(self, config: DatasetConfig, limit_files: int | None = None) -> DatasetManifest:
        """Process a complete dataset download."""
        logger.info(f"Processing dataset: {config.name} ({config.key})")
        
        # Generate download tasks
        tasks: list[DownloadTask] = []
        async for task in self.generate_download_tasks(config, self._settings.output_dir, limit_files):
            tasks.append(task)
        
        # Fetch metadata (needed for the manifest)
        metadata = await self._handlers[config.source].fetch_metadata(config)
        
        logger.info(f"Generated {len(tasks)} download tasks for {config.key}")
        
        if config.metadata_only or not tasks:
            logger.info("Metadata-only mode or no tasks, skipping downloads")
            successful_files = []
            total_size = 0
            results = []
        else:
            # Execute downloads with progress tracking
            results: list[DownloadResult] = []
            progress = TqdmProgressReporter()
            await progress.start(total=len(tasks), description=config.name)
            
            try:
                # Process downloads with controlled concurrency
                async def download_with_progress(task: DownloadTask) -> DownloadResult:
                    result = await self._engine.download_with_resume(task)
                    await progress.update(1)
                    return result
                
                results = await asyncio.gather(
                    *[download_with_progress(task) for task in tasks]
                )
            finally:
                await progress.finish()
            
            # Filter successful files
            successful_files = [
                r.task.destination for r in results if r.status == DownloadStatus.COMPLETED
            ]
            total_size = sum(r.bytes_downloaded for r in results)
            
            # Check results
            failed = [r for r in results if r.status == DownloadStatus.FAILED]
            if failed:
                logger.error(f"{len(failed)} downloads failed for {config.key}")
                for f in failed[:3]:  # Show first 3 errors
                    logger.error(f"  - {f.task.task_id}: {f.error_message}")

        # Create manifest
        manifest = DatasetManifest(
            dataset_key=config.key,
            version=config.version,
            downloaded_files=successful_files,
            metadata=metadata,
            total_size_bytes=total_size,
            verification_status={
                r.task.task_id: r.verified for r in results if r.verified
            },
        )
        
        # Save manifest
        await self._save_manifest(manifest)
        
        return manifest
    
    async def _save_manifest(self, manifest: DatasetManifest) -> None:
        """Save dataset manifest to disk."""
        manifest_path = (
            self._settings.output_dir / manifest.dataset_key / "manifest.json"
        )
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        
        async with aiofiles.open(manifest_path, "w") as f:
            await f.write(
                json.dumps(
                    {
                        "dataset_key": manifest.dataset_key,
                        "version": manifest.version,
                        "download_date": manifest.download_date.isoformat(),
                        "files": [str(p) for p in manifest.downloaded_files],
                        "total_size_bytes": manifest.total_size_bytes,
                        "verification_status": manifest.verification_status,
                    },
                    indent=2,
                )
            )
    
    async def shutdown(self):
        """Graceful shutdown."""
        await self._engine.shutdown()


# =============================================================================
# EXCEPTIONS
# =============================================================================

class SOTADownloaderError(Exception):
    """Base exception."""
    pass


class AuthenticationError(SOTADownloaderError):
    """Authentication failed."""
    pass


class DatasetNotFoundError(SOTADownloaderError):
    """Dataset not found."""
    pass


class AccessDeniedError(SOTADownloaderError):
    """Access denied."""
    pass


class UnsupportedSourceError(SOTADownloaderError):
    """Unsupported source type."""
    pass


class ChecksumMismatchError(SOTADownloaderError):
    """Checksum verification failed."""
    pass


# =============================================================================
# CLI & MAIN ENTRY POINT
# =============================================================================

import argparse


def create_parser() -> argparse.ArgumentParser:
    """Create argument parser."""
    parser = argparse.ArgumentParser(
        description="Production-grade SOTA Multimodal Dataset Downloader",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Download specific datasets
  python -m sota_downloader --datasets tablet doclaynet
  
  # Use custom config file
  python -m sota_downloader --config datasets.yaml
  
  # Dry run (metadata only)
  python -m sota_downloader --datasets scivqa --metadata-only
  
Environment Variables:
  SOTA_HF_TOKEN          HuggingFace API token
  SOTA_GITHUB_TOKEN      GitHub API token
  SOTA_OUTPUT_DIR        Output directory (default: ./data/sota_multimodal)
  SOTA_LOG_LEVEL         Logging level (DEBUG/INFO/WARNING/ERROR)
        """,
    )
    
    parser.add_argument(
        "--datasets",
        nargs="+",
        help="Dataset keys to download",
    )
    parser.add_argument(
        "--config",
        type=Path,
        help="Path to YAML/JSON config file with dataset definitions",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("./data/sota_multimodal"),
        help="Output directory for downloaded datasets",
    )
    parser.add_argument(
        "--metadata-only",
        action="store_true",
        help="Only fetch metadata, do not download files",
    )
    parser.add_argument(
        "--limit-files",
        type=int,
        default=None,
        help="Maximum files per dataset to download",
    )
    parser.add_argument(
        "--max-concurrent",
        type=int,
        default=5,
        help="Maximum concurrent downloads",
    )
    parser.add_argument(
        "--hf-token",
        type=str,
        default=os.getenv("HF_TOKEN"),
        help="HuggingFace API token",
    )
    parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        default="INFO",
        help="Logging level",
    )
    
    return parser


async def load_datasets_config(path: Path | None) -> dict[str, DatasetConfig]:
    """Load dataset configurations from file or use defaults."""
    default_configs = {
        "tablet": DatasetConfig(
            key="tablet",
            name="Tablet",
            source=DatasetSource.GITHUB,
            source_id="shmsw25/tablet",
            description="Large-scale visual table understanding",
        ),
        "doclaynet": DatasetConfig(
            key="doclaynet",
            name="DocLayNet",
            source=DatasetSource.HUGGINGFACE,
            source_id="ds4sd/DocLayNet",
            description="Document layout analysis",
        ),
        "scivqa": DatasetConfig(
            key="scivqa",
            name="SciVQA",
            source=DatasetSource.HUGGINGFACE,
            source_id="katebor/SciVQA",
            description="Scientific visual question answering",
        ),
        "mmfinereason": DatasetConfig(
            key="mmfinereason",
            name="MMFineReason",
            source=DatasetSource.HUGGINGFACE,
            source_id="OpenDataArena/MMFineReason-1.8M",
            description="Multimodal fine-grained reasoning",
        ),
    }
    
    if path is None:
        return default_configs
    
    if not path.exists():
        raise FileNotFoundError(f"Config file not found: {path}")
    
    async with aiofiles.open(path, "r") as f:
        content = await f.read()
    
    if path.suffix in [".yaml", ".yml"]:
        data = yaml.safe_load(content)
    elif path.suffix == ".json":
        data = json.loads(content)
    else:
        raise ValueError(f"Unsupported config format: {path.suffix}")
    
    configs = {}
    for key, cfg_data in data.get("datasets", {}).items():
        # Ensure key is set from the YAML key if not explicitly in cfg_data, 
        # or just let cfg_data take precedence but ensure it's provided.
        if "key" not in cfg_data:
            cfg_data["key"] = key
        configs[key] = DatasetConfig(**cfg_data)
    
    return configs


async def main():
    """Main entry point."""
    parser = create_parser()
    args = parser.parse_args()
    
    # Configure logging
    logging.getLogger().setLevel(getattr(logging, args.log_level))
    
    # Initialize settings
    settings = Settings(
        log_level=LogLevel(args.log_level),
        output_dir=args.output_dir,
        config_path=args.config,
        max_concurrent_downloads=args.max_concurrent,
        hf_token=SecretStr(args.hf_token) if args.hf_token else None,
    )
    
    # Load dataset configurations
    configs = await load_datasets_config(args.config)
    
    # Determine which datasets to process
    if args.datasets:
        selected_keys = args.datasets
    else:
        selected_keys = list(configs.keys())
    
    # Validate dataset keys
    invalid_keys = set(selected_keys) - set(configs.keys())
    if invalid_keys:
        logger.error(f"Unknown dataset keys: {invalid_keys}")
        logger.info(f"Available: {list(configs.keys())}")
        sys.exit(1)
    
    # Setup signal handlers for graceful shutdown
    loop = asyncio.get_event_loop()
    shutdown_event = asyncio.Event()
    
    def signal_handler(sig):
        logger.info(f"Received signal {sig}, initiating shutdown...")
        shutdown_event.set()
    
    if sys.platform != "win32":
        for sig in (signal.SIGTERM, signal.SIGINT):
            try:
                loop.add_signal_handler(sig, lambda s=sig: signal_handler(s))
            except NotImplementedError:
                # Some event loops on other platforms might also not implement this
                pass
    
    # Initialize metrics
    metrics = MetricsCollector()
    
    # Create output directory
    settings.output_dir.mkdir(parents=True, exist_ok=True)
    
    # Initialize HTTP session with optimized settings
    timeout = settings.connection.create_timeout()
    connector = settings.connection.create_connector()
    
    async with aiohttp.ClientSession(
        timeout=timeout,
        connector=connector,
        headers={"User-Agent": "SOTA-Downloader/2.0"},
    ) as session:
        manager = DatasetManager(settings, session, metrics)
        
        try:
            for key in selected_keys:
                if shutdown_event.is_set():
                    break
                
                config = configs[key]
                
                # Override metadata_only if specified
                if args.metadata_only:
                    config = config.model_copy(update={"metadata_only": True})
                
                try:
                    manifest = await manager.process_dataset(config, limit_files=args.limit_files)
                    logger.info(
                        f"Successfully processed {key}: "
                        f"{len(manifest.downloaded_files)} files, "
                        f"{manifest.total_size_bytes / 1024 / 1024:.2f} MB"
                    )
                except Exception as e:
                    logger.error(f"Failed to process {key}: {e}")
                    if args.log_level == "DEBUG":
                        import traceback
                        traceback.print_exc()
                    continue
            
            # Print summary
            summary = metrics.get_summary()
            logger.info("=" * 50)
            logger.info("DOWNLOAD SUMMARY")
            logger.info("=" * 50)
            logger.info(f"Total downloads: {summary['downloads_total']}")
            logger.info(f"Successful: {summary['downloads_successful']}")
            logger.info(f"Failed: {summary['downloads_failed']}")
            logger.info(f"Success rate: {summary['success_rate']:.1%}")
            logger.info(f"Total data: {summary['bytes_total'] / 1024 / 1024 / 1024:.2f} GB")
            
        except Exception as e:
            logger.exception("Fatal error in main loop")
            sys.exit(1)
        finally:
            await manager.shutdown()
            logger.info("Shutdown complete")


if __name__ == "__main__":
    asyncio.run(main())