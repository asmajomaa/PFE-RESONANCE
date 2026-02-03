"""
Production-Grade Multimodal Dataset Enricher
Security Hardened, Scalable, and Robust Implementation
"""

import json
import logging
import asyncio
import aiohttp
import tarfile
import io
import re
import shutil
import hashlib
import mimetypes
import sys
import signal
from pathlib import Path
from typing import List, Dict, Optional, Set, Tuple, AsyncGenerator
from dataclasses import dataclass, field
from enum import Enum
from datetime import datetime, UTC
import argparse
import yaml
from PIL import Image, UnidentifiedImageError
import backoff
import aiofiles
from prometheus_client import Counter, Histogram, start_http_server
from redis import asyncio as aioredis
from tenacity import retry, stop_after_attempt, wait_exponential
import structlog
from contextlib import asynccontextmanager
import warnings
warnings.filterwarnings('ignore', category=UserWarning)

# Configure structured logging
structlog.configure(
    processors=[
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.JSONRenderer()
    ],
    context_class=dict,
    logger_factory=structlog.PrintLoggerFactory(),
    wrapper_class=structlog.BoundLogger,
    cache_logger_on_first_use=True,
)
logger = structlog.get_logger()

# Metrics for monitoring
METRICS_ENABLED = True
if METRICS_ENABLED:
    # Prometheus metrics
    REQUESTS_TOTAL = Counter('arxiv_requests_total', 'Total arXiv API requests')
    IMAGES_EXTRACTED = Counter('images_extracted_total', 'Total images extracted')
    ERRORS_TOTAL = Counter('processing_errors_total', 'Total processing errors', ['type'])
    PROCESSING_TIME = Histogram('document_processing_seconds', 'Document processing time')
    MEMORY_USAGE = Histogram('memory_usage_bytes', 'Memory usage during processing')

class ProcessingStatus(Enum):
    """Processing status enum for tracking"""
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"

class EnrichmentStrategy(Enum):
    """Image enrichment strategies"""
    ALL_IMAGES = "all"
    FIRST_ONLY = "first"
    LARGEST_ONLY = "largest"

@dataclass
class DocumentMetrics:
    """Metrics for document processing"""
    arxiv_id: str
    status: ProcessingStatus
    images_found: int = 0
    images_extracted: int = 0
    bytes_processed: int = 0
    processing_time_ms: float = 0
    error_message: Optional[str] = None

@dataclass
class Config:
    """Configuration dataclass"""
    input_path: Path
    output_path: Path
    images_dir: Path
    cache_dir: Path
    max_concurrent: int = 10
    request_timeout: int = 30
    max_file_size_mb: int = 100
    retry_attempts: int = 3
    image_min_size_kb: int = 10
    image_max_size_mb: int = 10
    supported_formats: Set[str] = field(default_factory=lambda: {
        '.png', '.jpg', '.jpeg', '.gif', '.svg', '.bmp', '.tiff', '.webp'
    })
    extraction_strategy: EnrichmentStrategy = EnrichmentStrategy.ALL_IMAGES
    enable_cache: bool = True
    validate_images: bool = True
    save_metadata: bool = True
    log_level: str = "INFO"

class SecurityError(Exception):
    """Security-related exceptions"""
    pass

class ValidationError(Exception):
    """Validation-related exceptions"""
    pass

class RateLimitExceeded(Exception):
    """Rate limit exceptions"""
    pass

class SafePath:
    """Secure path handling to prevent directory traversal attacks"""
    
    @staticmethod
    def sanitize_filename(filename: str) -> str:
        """Sanitize filename to prevent path traversal"""
        # Remove null bytes
        filename = filename.replace('\x00', '')
        
        # Normalize path
        filename = os.path.normpath(filename)
        
        # Only keep the basename to prevent directory traversal
        safe_name = Path(filename).name
        
        # Remove dangerous characters
        safe_name = re.sub(r'[<>:"|?*]', '_', safe_name)
        safe_name = re.sub(r'\.\.+', '', safe_name)
        
        # Limit length
        if len(safe_name) > 255:
            name, ext = os.path.splitext(safe_name)
            safe_name = name[:255-len(ext)] + ext
        
        return safe_name
    
    @staticmethod
    def is_safe_path(base_path: Path, target_path: Path) -> bool:
        """Check if target path is within base path"""
        try:
            base_path = base_path.resolve()
            target_path = target_path.resolve()
            return base_path in target_path.parents or base_path == target_path
        except Exception:
            return False

class ImageValidator:
    """Validate and process images"""
    
    @staticmethod
    def is_valid_image(file_path: Path, min_size_kb: int = 10, max_size_mb: int = 10) -> bool:
        """Validate image file"""
        try:
            # Check file size
            file_size = file_path.stat().st_size
            if file_size < min_size_kb * 1024:
                logger.warning("Image too small", path=str(file_path), size=file_size)
                return False
            if file_size > max_size_mb * 1024 * 1024:
                logger.warning("Image too large", path=str(file_path), size=file_size)
                return False
            
            # Check file magic bytes
            with open(file_path, 'rb') as f:
                header = f.read(100)
            
            # Basic image validation
            if b'\x00\x00\x00\x00\x00\x00\x00\x00' in header[:20]:
                return False  # Suspicious null bytes
            
            # Try to open with PIL for comprehensive validation
            with Image.open(file_path) as img:
                img.verify()
                # Check dimensions
                if img.width == 0 or img.height == 0:
                    return False
                # Check for reasonable aspect ratio
                if img.width / img.height > 100 or img.height / img.width > 100:
                    return False
            
            return True
            
        except (UnidentifiedImageError, IOError, OSError) as e:
            logger.warning("Invalid image file", path=str(file_path), error=str(e))
            return False
        except Exception as e:
            logger.error("Image validation error", path=str(file_path), error=str(e))
            return False
    
    @staticmethod
    def compress_image(input_path: Path, output_path: Path, quality: int = 85) -> bool:
        """Compress image to save space"""
        try:
            with Image.open(input_path) as img:
                # Convert RGBA to RGB for JPEG
                if img.mode in ('RGBA', 'LA', 'P'):
                    img = img.convert('RGB')
                
                # Resize if too large
                max_dimension = 4096
                if max(img.size) > max_dimension:
                    ratio = max_dimension / max(img.size)
                    new_size = tuple(int(dim * ratio) for dim in img.size)
                    img = img.resize(new_size, Image.Resampling.LANCZOS)
                
                # Save with compression
                img.save(output_path, optimize=True, quality=quality)
                return True
        except Exception as e:
            logger.error("Image compression failed", path=str(input_path), error=str(e))
            return False

class ArxivDownloader:
    """Handles arXiv downloads with rate limiting and caching"""
    
    def __init__(self, config: Config, session: aiohttp.ClientSession, cache=None):
        self.config = config
        self.session = session
        self.cache = cache
        self.semaphore = asyncio.Semaphore(config.max_concurrent)
        self.rate_limit_semaphore = asyncio.Semaphore(5)  # arXiv rate limit
        self.last_request_time = 0
    
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=4, max=10),
        reraise=True
    )
    async def download(self, arxiv_id: str) -> Optional[bytes]:
        """Download arXiv source with retries and rate limiting"""
        clean_id = re.sub(r'v\d+$', '', arxiv_id)
        
        # Check cache first
        cache_key = f"arxiv:{clean_id}"
        if self.config.enable_cache and self.cache:
            cached = await self.cache.get(cache_key)
            if cached:
                logger.info("Cache hit", arxiv_id=clean_id)
                return cached
        
        # Rate limiting
        async with self.rate_limit_semaphore:
            # Respect arXiv's rate limits
            await self._respect_rate_limit()
            
            url = f"https://arxiv.org/e-print/{clean_id}"
            
            try:
                async with self.session.get(
                    url,
                    timeout=aiohttp.ClientTimeout(total=self.config.request_timeout),
                    headers={'User-Agent': 'AcademicResearchBot/1.0'}
                ) as response:
                    if response.status == 429:
                        raise RateLimitExceeded(f"Rate limited for {clean_id}")
                    elif response.status != 200:
                        logger.warning("Download failed", 
                                     arxiv_id=clean_id, 
                                     status=response.status)
                        return None
                    
                    # Check content length
                    content_length = int(response.headers.get('Content-Length', 0))
                    if content_length > self.config.max_file_size_mb * 1024 * 1024:
                        logger.warning("File too large", 
                                     arxiv_id=clean_id, 
                                     size=content_length)
                        return None
                    
                    # Stream content in chunks
                    content = bytearray()
                    async for chunk in response.content.iter_chunked(8192):
                        content.extend(chunk)
                        if len(content) > self.config.max_file_size_mb * 1024 * 1024:
                            logger.warning("File exceeds size limit during download", 
                                         arxiv_id=clean_id)
                            return None
                    
                    # Update metrics
                    if METRICS_ENABLED:
                        REQUESTS_TOTAL.inc()
                    
                    # Cache the result
                    if self.config.enable_cache and self.cache:
                        await self.cache.setex(cache_key, 86400, bytes(content))  # 24h cache
                    
                    return bytes(content)
                    
            except asyncio.TimeoutError:
                logger.error("Download timeout", arxiv_id=clean_id)
                raise
            except aiohttp.ClientError as e:
                logger.error("Download error", arxiv_id=clean_id, error=str(e))
                raise
    
    async def _respect_rate_limit(self):
        """Respect arXiv rate limits (1 request per 3 seconds recommended)"""
        now = asyncio.get_event_loop().time()
        elapsed = now - self.last_request_time
        if elapsed < 3.0:  # 3 second gap between requests
            await asyncio.sleep(3.0 - elapsed)
        self.last_request_time = asyncio.get_event_loop().time()

class SourceProcessor:
    """Process different source types (tar, PDF, etc.)"""
    
    def __init__(self, config: Config):
        self.config = config
        self.validator = ImageValidator()
    
    async def process_source(self, content: bytes, output_dir: Path) -> List[Path]:
        """Process source content and extract images"""
        # Try to detect file type
        file_type = self._detect_file_type(content)
        
        if file_type == 'tar':
            return await self._extract_from_tar(content, output_dir)
        elif file_type == 'pdf':
            return await self._extract_from_pdf(content, output_dir)
        elif file_type == 'zip':
            return await self._extract_from_zip(content, output_dir)
        else:
            logger.warning("Unsupported file type", type=file_type)
            return []
    
    def _detect_file_type(self, content: bytes) -> str:
        """Detect file type from magic bytes"""
        if len(content) < 4:
            return 'unknown'
        
        magic = content[:4]
        if magic.startswith(b'%PDF'):
            return 'pdf'
        elif magic.startswith(b'\x1f\x8b') or tarfile.is_tarfile(io.BytesIO(content)):
            return 'tar'
        elif magic.startswith(b'PK\x03\x04'):
            return 'zip'
        else:
            # Try to identify by extension in tar header if present
            try:
                with tarfile.open(fileobj=io.BytesIO(content), mode='r:*') as tar:
                    return 'tar'
            except:
                return 'unknown'
    
    async def _extract_from_tar(self, content: bytes, output_dir: Path) -> List[Path]:
        """Extract images from tar archive"""
        extracted_images = []
        
        try:
            with tarfile.open(fileobj=io.BytesIO(content), mode="r:*") as tar:
                # Get all members
                members = tar.getmembers()
                
                # Filter and process images
                for member in members:
                    if not member.isfile():
                        continue
                    
                    # Check extension
                    ext = Path(member.name).suffix.lower()
                    if ext not in self.config.supported_formats:
                        continue
                    
                    # Sanitize filename
                    safe_name = SafePath.sanitize_filename(member.name)
                    target_path = output_dir / safe_name
                    
                    # Security check
                    if not SafePath.is_safe_path(output_dir, target_path):
                        logger.warning("Path traversal attempt blocked", 
                                     original=member.name, safe=safe_name)
                        continue
                    
                    # Skip if already exists (with validation)
                    if target_path.exists():
                        if self.config.validate_images:
                            if self.validator.is_valid_image(target_path):
                                extracted_images.append(target_path)
                                continue
                        else:
                            extracted_images.append(target_path)
                            continue
                    
                    # Extract file
                    try:
                        f = tar.extractfile(member)
                        if f is None:
                            continue
                        
                        # Read file data
                        file_data = f.read()
                        
                        # Validate before writing
                        if self.config.validate_images:
                            # Write to temp file for validation
                            temp_path = target_path.with_suffix('.tmp')
                            with open(temp_path, 'wb') as out:
                                out.write(file_data)
                            
                            # Validate and optionally compress
                            if self.validator.is_valid_image(temp_path):
                                if self._should_compress(ext):
                                    compressed_path = target_path.with_suffix('.jpg')
                                    if self.validator.compress_image(temp_path, compressed_path):
                                        extracted_images.append(compressed_path)
                                    else:
                                        # Fallback to original
                                        os.rename(temp_path, target_path)
                                        extracted_images.append(target_path)
                                else:
                                    os.rename(temp_path, target_path)
                                    extracted_images.append(target_path)
                            else:
                                os.remove(temp_path)
                        else:
                            # Write without validation
                            with open(target_path, 'wb') as out:
                                out.write(file_data)
                            extracted_images.append(target_path)
                            
                    except Exception as e:
                        logger.error("File extraction failed", 
                                   file=member.name, error=str(e))
                        continue
                        
        except tarfile.ReadError:
            logger.debug("Not a tar file")
            return []
        except Exception as e:
            logger.error("Tar extraction error", error=str(e))
            return []
        
        return self._apply_extraction_strategy(extracted_images)
    
    async def _extract_from_pdf(self, content: bytes, output_dir: Path) -> List[Path]:
        """Extract images from PDF (requires pdf2image and poppler)"""
        # This is a placeholder - implement with pdf2image if available
        logger.info("PDF extraction not implemented in this version")
        return []
    
    async def _extract_from_zip(self, content: bytes, output_dir: Path) -> List[Path]:
        """Extract images from zip archive"""
        # Similar to tar extraction but with zipfile
        logger.info("ZIP extraction not implemented in this version")
        return []
    
    def _should_compress(self, extension: str) -> bool:
        """Determine if image should be compressed"""
        compressible = {'.png', '.bmp', '.tiff'}
        return extension.lower() in compressible
    
    def _apply_extraction_strategy(self, images: List[Path]) -> List[Path]:
        """Apply extraction strategy (all, first, largest)"""
        if not images:
            return []
        
        if self.config.extraction_strategy == EnrichmentStrategy.ALL_IMAGES:
            return images
        elif self.config.extraction_strategy == EnrichmentStrategy.FIRST_ONLY:
            return images[:1]
        elif self.config.extraction_strategy == EnrichmentStrategy.LARGEST_ONLY:
            # Find largest image by file size
            try:
                largest = max(images, key=lambda p: p.stat().st_size)
                return [largest]
            except Exception:
                return images[:1]
        return images

class ProgressTracker:
    """Track processing progress with persistence"""
    
    def __init__(self, state_file: Path):
        self.state_file = state_file
        self.state = self._load_state()
    
    def _load_state(self) -> Dict:
        """Load processing state from file"""
        try:
            if self.state_file.exists():
                with open(self.state_file, 'r') as f:
                    return json.load(f)
        except Exception as e:
            logger.error("Failed to load state", error=str(e))
        return {'processed': [], 'failed': []}
    
    def save_state(self):
        """Save processing state to file"""
        try:
            with open(self.state_file, 'w') as f:
                json.dump(self.state, f, indent=2)
        except Exception as e:
            logger.error("Failed to save state", error=str(e))
    
    def is_processed(self, arxiv_id: str) -> bool:
        """Check if document is already processed"""
        return arxiv_id in self.state['processed']
    
    def mark_processed(self, arxiv_id: str, success: bool = True):
        """Mark document as processed"""
        if success:
            self.state['processed'].append(arxiv_id)
            if arxiv_id in self.state['failed']:
                self.state['failed'].remove(arxiv_id)
        else:
            if arxiv_id not in self.state['failed']:
                self.state['failed'].append(arxiv_id)
        self.save_state()
    
    def get_progress(self) -> Tuple[int, int, int]:
        """Get progress statistics"""
        total_processed = len(self.state['processed'])
        total_failed = len(self.state['failed'])
        total = total_processed + total_failed
        return total_processed, total_failed, total

class MultimodalEnricher:
    """Production-grade multimodal dataset enricher"""
    
    def __init__(self, config: Config):
        self.config = config
        self.progress_tracker = ProgressTracker(config.cache_dir / 'progress_state.json')
        self.metrics: List[DocumentMetrics] = []
        
        # Ensure directories exist
        self.config.images_dir.mkdir(parents=True, exist_ok=True)
        self.config.cache_dir.mkdir(parents=True, exist_ok=True)
        
        # Set up Redis cache if enabled
        self.redis = None
        if config.enable_cache:
            self._setup_cache()
    
    def _setup_cache(self):
        """Set up Redis cache connection"""
        try:
            # In production, use real Redis connection
            # self.redis = await aioredis.from_url("redis://localhost:6379")
            pass
        except Exception as e:
            logger.warning("Cache setup failed, continuing without cache", error=str(e))
            self.config.enable_cache = False
    
    async def enrich_dataset(self, limit: int = 0, resume: bool = True) -> Dict:
        """Main enrichment process with resume capability"""
        logger.info("Starting enrichment process", config=self.config.__dict__)
        
        # Start metrics server if enabled
        if METRICS_ENABLED:
            start_http_server(8000)
        
        # Load dataset
        dataset = self._load_dataset()
        if not dataset:
            return {"error": "Failed to load dataset"}
        
        # Filter and prepare documents
        documents = self._prepare_documents(dataset.get('documents', []), limit, resume)
        
        if not documents:
            logger.info("No documents to process")
            return {"processed": 0, "skipped": 0}
        
        logger.info(f"Processing {len(documents)} documents")
        
        # Process documents concurrently
        results = await self._process_batch(documents)
        
        # Update dataset with results
        self._update_dataset(dataset, results)
        
        # Save enriched dataset
        self._save_dataset(dataset)
        
        # Generate report
        report = self._generate_report(results)
        
        logger.info("Enrichment complete", report=report)
        return report
    
    def _load_dataset(self) -> Dict:
        """Load and validate dataset"""
        try:
            if not self.config.input_path.exists():
                logger.error("Input file not found", path=str(self.config.input_path))
                raise FileNotFoundError(f"Input file not found: {self.config.input_path}")
            
            with open(self.config.input_path, 'r', encoding='utf-8') as f:
                dataset = json.load(f)
            
            # Validate dataset structure
            required_fields = ['documents']
            for field in required_fields:
                if field not in dataset:
                    raise ValidationError(f"Missing required field: {field}")
            
            return dataset
            
        except json.JSONDecodeError as e:
            logger.error("Invalid JSON in dataset", error=str(e))
            raise
        except Exception as e:
            logger.error("Failed to load dataset", error=str(e))
            raise
    
    def _prepare_documents(self, documents: List[Dict], limit: int, resume: bool) -> List[Dict]:
        """Prepare documents for processing"""
        # Filter arXiv documents
        arxiv_docs = [
            d for d in documents 
            if d.get('source') == 'arxiv' and d.get('source_id')
        ]
        
        # Filter out already processed if resuming
        if resume:
            arxiv_docs = [
                d for d in arxiv_docs 
                if not self.progress_tracker.is_processed(d.get('source_id'))
            ]
        
        # Apply limit
        if limit > 0:
            arxiv_docs = arxiv_docs[:limit]
        
        return arxiv_docs
    
    async def _process_batch(self, documents: List[Dict]) -> List[DocumentMetrics]:
        """Process batch of documents concurrently"""
        results = []
        
        # Create shared resources
        connector = aiohttp.TCPConnector(
            limit=self.config.max_concurrent,
            ttl_dns_cache=300
        )
        
        async with aiohttp.ClientSession(connector=connector) as session:
            downloader = ArxivDownloader(self.config, session, self.redis)
            processor = SourceProcessor(self.config)
            
            # Create tasks
            tasks = []
            for doc in documents:
                task = self._process_document(doc, downloader, processor)
                tasks.append(task)
            
            # Process with bounded concurrency
            batch_size = self.config.max_concurrent
            for i in range(0, len(tasks), batch_size):
                batch = tasks[i:i + batch_size]
                batch_results = await asyncio.gather(*batch, return_exceptions=True)
                
                for result in batch_results:
                    if isinstance(result, Exception):
                        logger.error("Task failed with exception", error=str(result))
                        if METRICS_ENABLED:
                            ERRORS_TOTAL.labels(type=type(result).__name__).inc()
                    elif result:
                        results.append(result)
                
                # Small delay between batches to prevent rate limiting
                if i + batch_size < len(tasks):
                    await asyncio.sleep(1)
        
        return results
    
    @PROCESSING_TIME.time() if METRICS_ENABLED else lambda f: f
    async def _process_document(self, doc: Dict, 
                               downloader: ArxivDownloader,
                               processor: SourceProcessor) -> Optional[DocumentMetrics]:
        """Process a single document with comprehensive metrics"""
        arxiv_id = doc.get('source_id', '').strip()
        clean_id = re.sub(r'v\d+$', '', arxiv_id)
        
        metrics = DocumentMetrics(
            arxiv_id=clean_id,
            status=ProcessingStatus.PROCESSING
        )
        
        start_time = datetime.now(UTC)
        
        try:
            # Check if already enriched
            if doc.get('enriched', False):
                metrics.status = ProcessingStatus.SKIPPED
                self.progress_tracker.mark_processed(clean_id, True)
                return metrics
            
            # Create document-specific directory
            doc_images_dir = self.config.images_dir / clean_id
            doc_images_dir.mkdir(exist_ok=True)
            
            # Download source
            content = await downloader.download(clean_id)
            if not content:
                metrics.status = ProcessingStatus.FAILED
                metrics.error_message = "Download failed"
                self.progress_tracker.mark_processed(clean_id, False)
                return metrics
            
            metrics.bytes_processed = len(content)
            
            # Extract images
            images = await processor.process_source(content, doc_images_dir)
            
            if images:
                # Update document
                doc['images'] = [
                    str(p.relative_to(self.config.images_dir))
                    for p in images
                ]
                doc['enriched'] = True
                doc['enriched_at'] = datetime.now(UTC).isoformat()
                
                # Add metadata if enabled
                if self.config.save_metadata:
                    self._add_image_metadata(doc, images)
                
                metrics.images_found = len(images)
                metrics.images_extracted = len(images)
                metrics.status = ProcessingStatus.COMPLETED
                
                # Update metrics
                if METRICS_ENABLED:
                    IMAGES_EXTRACTED.inc(len(images))
                
                self.progress_tracker.mark_processed(clean_id, True)
            else:
                metrics.status = ProcessingStatus.COMPLETED  # No images is still completion
                doc['enriched'] = False
                doc['enrichment_note'] = "No images found in source"
                self.progress_tracker.mark_processed(clean_id, True)
            
        except RateLimitExceeded as e:
            metrics.status = ProcessingStatus.FAILED
            metrics.error_message = str(e)
            logger.error("Rate limit exceeded", arxiv_id=clean_id)
            # Don't mark as processed, allow retry
            raise  # Re-raise to trigger backoff
        except Exception as e:
            metrics.status = ProcessingStatus.FAILED
            metrics.error_message = str(e)
            logger.error("Document processing failed", 
                       arxiv_id=clean_id, error=str(e))
            if METRICS_ENABLED:
                ERRORS_TOTAL.labels(type=type(e).__name__).inc()
            self.progress_tracker.mark_processed(clean_id, False)
        
        finally:
            # Calculate processing time
            end_time = datetime.now(UTC)
            metrics.processing_time_ms = (end_time - start_time).total_seconds() * 1000
        
        return metrics
    
    def _add_image_metadata(self, doc: Dict, images: List[Path]):
        """Add metadata about extracted images"""
        doc['image_metadata'] = []
        for img_path in images:
            try:
                with Image.open(img_path) as img:
                    metadata = {
                        'path': str(img_path.relative_to(self.config.images_dir)),
                        'format': img.format,
                        'dimensions': f"{img.width}x{img.height}",
                        'mode': img.mode,
                        'size_bytes': img_path.stat().st_size
                    }
                    doc['image_metadata'].append(metadata)
            except Exception as e:
                logger.warning("Failed to read image metadata", 
                             path=str(img_path), error=str(e))
    
    def _update_dataset(self, dataset: Dict, results: List[DocumentMetrics]):
        """Update dataset with processing results"""
        # Update version and metadata
        dataset['version'] = dataset.get('version', '1.0.0') + '-multimodal-enriched'
        dataset['enriched_at'] = datetime.now(UTC).isoformat()
        
        # Add processing statistics
        completed = [r for r in results if r.status == ProcessingStatus.COMPLETED]
        failed = [r for r in results if r.status == ProcessingStatus.FAILED]
        
        dataset['enrichment_stats'] = {
            'total_documents': len(results),
            'successful': len(completed),
            'failed': len(failed),
            'total_images': sum(r.images_extracted for r in completed),
            'total_bytes_processed': sum(r.bytes_processed for r in results),
            'average_processing_time_ms': (
                sum(r.processing_time_ms for r in results) / len(results)
                if results else 0
            )
        }
        
        # Add detailed metrics if requested
        if self.config.save_metadata:
            dataset['detailed_metrics'] = [
                {
                    'arxiv_id': m.arxiv_id,
                    'status': m.status.value,
                    'images_found': m.images_found,
                    'processing_time_ms': m.processing_time_ms
                }
                for m in results
            ]
    
    def _save_dataset(self, dataset: Dict):
        """Save enriched dataset with atomic write"""
        # Create backup of original file
        if self.config.input_path.exists():
            backup_path = self.config.input_path.with_suffix('.json.bak')
            shutil.copy2(self.config.input_path, backup_path)
        
        # Write atomically using temporary file
        temp_path = self.config.output_path.with_suffix('.tmp')
        
        try:
            with open(temp_path, 'w', encoding='utf-8') as f:
                json.dump(dataset, f, indent=2, ensure_ascii=False)
            
            # Atomically replace original file
            os.replace(temp_path, self.config.output_path)
            
            logger.info("Dataset saved successfully", 
                       path=str(self.config.output_path),
                       size=os.path.getsize(self.config.output_path))
            
        except Exception as e:
            logger.error("Failed to save dataset", error=str(e))
            if temp_path.exists():
                os.remove(temp_path)
            raise
    
    def _generate_report(self, results: List[DocumentMetrics]) -> Dict:
        """Generate detailed processing report"""
        total = len(results)
        completed = sum(1 for r in results if r.status == ProcessingStatus.COMPLETED)
        failed = sum(1 for r in results if r.status == ProcessingStatus.FAILED)
        skipped = sum(1 for r in results if r.status == ProcessingStatus.SKIPPED)
        
        total_images = sum(r.images_extracted for r in results)
        total_bytes = sum(r.bytes_processed for r in results)
        
        avg_time = sum(r.processing_time_ms for r in results) / total if total > 0 else 0
        
        report = {
            'summary': {
                'total_documents': total,
                'completed': completed,
                'failed': failed,
                'skipped': skipped,
                'success_rate': f"{(completed/total*100):.1f}%" if total > 0 else "0%",
                'total_images_extracted': total_images,
                'total_data_processed_mb': total_bytes / (1024 * 1024),
                'average_processing_time_ms': avg_time
            },
            'timestamp': datetime.now(UTC).isoformat(),
            'config': {
                'extraction_strategy': self.config.extraction_strategy.value,
                'max_concurrent': self.config.max_concurrent,
                'image_formats': list(self.config.supported_formats)
            }
        }
        
        # Add top 5 slowest documents
        if results:
            slowest = sorted(results, 
                           key=lambda x: x.processing_time_ms, 
                           reverse=True)[:5]
            report['performance_insights'] = {
                'slowest_documents': [
                    {
                        'arxiv_id': m.arxiv_id,
                        'time_ms': m.processing_time_ms,
                        'images_found': m.images_found
                    }
                    for m in slowest
                ]
            }
        
        return report

def load_config(config_path: Optional[Path] = None) -> Config:
    """Load configuration from file or environment"""
    default_config = {
        'max_concurrent': 10,
        'request_timeout': 30,
        'max_file_size_mb': 100,
        'retry_attempts': 3,
        'image_min_size_kb': 10,
        'image_max_size_mb': 10,
        'extraction_strategy': 'all',
        'enable_cache': True,
        'validate_images': True,
        'save_metadata': True,
        'log_level': 'INFO'
    }
    
    if config_path and config_path.exists():
        with open(config_path, 'r') as f:
            file_config = yaml.safe_load(f) or {}
        default_config.update(file_config)
    
    # Override with environment variables
    import os
    env_config = {}
    for key in default_config.keys():
        env_key = f"ENRICHER_{key.upper()}"
        if env_key in os.environ:
            env_config[key] = os.environ[env_key]
    
    default_config.update(env_config)
    
    return Config(
        input_path=Path(default_config.get('input_path', 'input.json')),
        output_path=Path(default_config.get('output_path', 'output.json')),
        images_dir=Path(default_config.get('images_dir', 'images')),
        cache_dir=Path(default_config.get('cache_dir', '.cache')),
        max_concurrent=int(default_config['max_concurrent']),
        request_timeout=int(default_config['request_timeout']),
        max_file_size_mb=int(default_config['max_file_size_mb']),
        retry_attempts=int(default_config['retry_attempts']),
        image_min_size_kb=int(default_config['image_min_size_kb']),
        image_max_size_mb=int(default_config['image_max_size_mb']),
        extraction_strategy=EnrichmentStrategy(default_config['extraction_strategy']),
        enable_cache=bool(default_config['enable_cache']),
        validate_images=bool(default_config['validate_images']),
        save_metadata=bool(default_config['save_metadata']),
        log_level=default_config['log_level']
    )

@asynccontextmanager
async def shutdown_handler(enricher: MultimodalEnricher):
    """Handle graceful shutdown"""
    loop = asyncio.get_event_loop()
    shutdown_event = asyncio.Event()
    
    def signal_handler():
        logger.warning("Received shutdown signal")
        shutdown_event.set()
    
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, signal_handler)
    
    try:
        yield shutdown_event
    finally:
        # Cleanup
        if enricher.redis:
            await enricher.redis.close()
        logger.info("Cleanup completed")

def main():
    """Main entry point with CLI"""
    parser = argparse.ArgumentParser(
        description="Production-Grade Multimodal Dataset Enricher",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Basic usage
  python enricher.py --input data.json --output enriched.json
  
  # With custom config
  python enricher.py --config config.yaml --limit 100
  
  # Resume interrupted job
  python enricher.py --resume --workers 20
  
  # Extract only first image per document
  python enricher.py --strategy first
        """
    )
    
    parser.add_argument('--input', default='input.json',
                       help='Input dataset JSON file')
    parser.add_argument('--output', default='output.json',
                       help='Output dataset JSON file')
    parser.add_argument('--images-dir', default='images',
                       help='Directory to save images')
    parser.add_argument('--cache-dir', default='.cache',
                       help='Cache directory')
    parser.add_argument('--config', type=Path,
                       help='YAML configuration file')
    parser.add_argument('--limit', type=int, default=0,
                       help='Limit number of documents to process (0 for all)')
    parser.add_argument('--workers', type=int, default=10,
                       help='Maximum concurrent workers')
    parser.add_argument('--strategy', 
                       choices=['all', 'first', 'largest'],
                       default='all',
                       help='Image extraction strategy')
    parser.add_argument('--resume', action='store_true',
                       help='Resume from previous run')
    parser.add_argument('--no-cache', action='store_true',
                       help='Disable caching')
    parser.add_argument('--no-validate', action='store_true',
                       help='Disable image validation')
    parser.add_argument('--dry-run', action='store_true',
                       help='Simulate processing without downloading')
    parser.add_argument('--verbose', '-v', action='count', default=0,
                       help='Increase verbosity')
    
    args = parser.parse_args()
    
    # Load configuration
    config = load_config(args.config)
    
    # Override with CLI arguments
    config.input_path = Path(args.input)
    config.output_path = Path(args.output)
    config.images_dir = Path(args.images_dir)
    config.cache_dir = Path(args.cache_dir)
    config.max_concurrent = args.workers
    config.extraction_strategy = EnrichmentStrategy(args.strategy)
    config.enable_cache = not args.no_cache
    config.validate_images = not args.no_validate
    
    # Set log level based on verbosity
    if args.verbose >= 2:
        config.log_level = 'DEBUG'
    elif args.verbose >= 1:
        config.log_level = 'INFO'
    
    # Initialize enricher
    enricher = MultimodalEnricher(config)
    
    # Run enrichment
    try:
        if args.dry_run:
            logger.info("Dry run mode - no actual processing will occur")
            print("Dry run configuration:")
            print(f"  Input: {config.input_path}")
            print(f"  Output: {config.output_path}")
            print(f"  Workers: {config.max_concurrent}")
            print(f"  Strategy: {config.extraction_strategy.value}")
            return
        
        # Run with graceful shutdown
        async def run():
            async with shutdown_handler(enricher):
                report = await enricher.enrich_dataset(
                    limit=args.limit,
                    resume=args.resume
                )
                return report
        
        report = asyncio.run(run())
        
        # Print summary
        if report and 'summary' in report:
            summary = report['summary']
            print("\n" + "="*60)
            print("ENRICHMENT COMPLETE")
            print("="*60)
            print(f"Documents processed: {summary['total_documents']}")
            print(f"Success rate: {summary['success_rate']}")
            print(f"Images extracted: {summary['total_images_extracted']}")
            print(f"Data processed: {summary['total_data_processed_mb']:.2f} MB")
            print(f"Average time per document: {summary['average_processing_time_ms']:.0f} ms")
            print("="*60)
        
    except KeyboardInterrupt:
        logger.info("Interrupted by user")
        sys.exit(130)
    except Exception as e:
        logger.error("Fatal error", error=str(e), exc_info=True)
        sys.exit(1)

if __name__ == "__main__":
    main()