"""
content_hasher.py

Enterprise-grade content deduplication with multiple hash strategies,
perceptual similarity detection, and collision resistance.
"""

import hashlib
import re
import struct
import logging
import warnings
from pathlib import Path
from typing import Any, Optional, Dict, List, Set, Tuple, Union, Callable
from dataclasses import dataclass, field
from enum import Enum, auto
from datetime import datetime
import json
import threading
from collections import defaultdict

import numpy as np
from pydantic import BaseModel, Field, validator

logger = logging.getLogger(__name__)


class HashAlgorithm(Enum):
    """Supported hash algorithms with different tradeoffs."""
    FAST = "xxhash64"      # 8 bytes, fastest, non-cryptographic
    BALANCED = "md5"       # 16 bytes, good balance
    SECURE = "sha256"      # 32 bytes, cryptographic (overkill for dedup)
    LEGACY = "sha1"        # 20 bytes, compatibility


class NormalizationLevel(Enum):
    """Granular control over text normalization aggressiveness."""
    NONE = auto()          # Raw text (whitespace preserved)
    LIGHT = auto()         # Trim whitespace, preserve case
    STANDARD = auto()      # Lowercase, normalize whitespace
    AGGRESSIVE = auto()    # Remove punctuation, normalize numbers
    SEMANTIC = auto()      # Stemming, stopword removal (requires nltk)


@dataclass(frozen=True)
class HashConfig:
    """
    Immutable configuration for hash generation.
    Versioned for backward compatibility.
    """
    algorithm: HashAlgorithm = HashAlgorithm.BALANCED
    normalization: NormalizationLevel = NormalizationLevel.STANDARD
    version: str = "2.0.0"  # Schema version for migration tracking
    include_metadata: bool = False  # Whether to hash metadata alongside content
    salt: Optional[str] = None  # Prevent rainbow table attacks if hashes exposed
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'algorithm': self.algorithm.value,
            'normalization': self.normalization.name,
            'version': self.version,
            'include_metadata': self.include_metadata,
            'salt': self.salt is not None  # Don't expose actual salt
        }


@dataclass
class HashResult:
    """Structured hash output with provenance metadata."""
    hash_value: str
    algorithm: str
    normalization: str
    content_length: int
    normalized_length: int
    generation_time_ms: float
    config_version: str
    collision_checked: bool = False
    is_near_duplicate: bool = False  # Set by perceptual comparison
    
    def to_short_hash(self, length: int = 16) -> str:
        """Truncate for display/URL-friendly IDs."""
        return self.hash_value[:length]
    
    def to_int64(self) -> int:
        """Convert first 8 bytes to signed int for database indexing."""
        if len(self.hash_value) < 16:
            raise ValueError("Hash too short for int64 conversion")
        bytes_data = bytes.fromhex(self.hash_value[:16])
        return struct.unpack('>q', bytes_data)[0]


class PerceptualHash:
    """
    Locality-sensitive hashing for near-duplicate detection.
    Uses SimHash algorithm: similar content → similar hashes.
    """
    
    def __init__(self, hash_bits: int = 64):
        self.hash_bits = hash_bits
        self._token_pattern = re.compile(r'\b\w+\b')
    
    def compute(self, text: str) -> str:
        """
        Compute SimHash of text.
        Returns hex string of specified bit length.
        """
        tokens = self._token_pattern.findall(text.lower())
        if not tokens:
            return '0' * (self.hash_bits // 4)
        
        # Weight by frequency (TF-like weighting)
        weights = defaultdict(int)
        for token in tokens:
            weights[token] += 1
        
        # Build vector
        vector = np.zeros(self.hash_bits)
        for token, weight in weights.items():
            # Hash token to bit vector
            token_hash = int(hashlib.md5(token.encode()).hexdigest(), 16)
            for i in range(self.hash_bits):
                bit = (token_hash >> i) & 1
                vector[i] += weight if bit else -weight
        
        # Build final hash from vector signs
        simhash = 0
        for i, val in enumerate(vector):
            if val > 0:
                simhash |= (1 << i)
        
        # Format as hex
        hex_length = self.hash_bits // 4
        return format(simhash, f'0{hex_length}x')
    
    def similarity(self, hash1: str, hash2: str) -> float:
        """
        Calculate similarity between two SimHashes (0.0 to 1.0).
        """
        if len(hash1) != len(hash2):
            raise ValueError("Hash length mismatch")
        
        # Hamming distance
        x = int(hash1, 16) ^ int(hash2, 16)
        distance = bin(x).count('1')
        max_distance = self.hash_bits
        
        return 1.0 - (distance / max_distance)


class CollisionResolver:
    """
    Handles hash collisions through content comparison.
    Maintains lookup table of hash → content mappings.
    """
    
    def __init__(self, storage_path: Optional[Path] = None):
        self.storage_path = storage_path
        self._collisions: Dict[str, List[Dict]] = defaultdict(list)
        self._lock = threading.RLock()
        self._load_collisions()
    
    def _load_collisions(self):
        """Load collision registry from disk."""
        if self.storage_path and self.storage_path.exists():
            try:
                with open(self.storage_path, 'r') as f:
                    data = json.load(f)
                    self._collisions = defaultdict(list, data)
            except Exception as e:
                logger.warning(f"Failed to load collision registry: {e}")
    
    def _save_collisions(self):
        """Persist collision registry."""
        if self.storage_path:
            with self._lock:
                with open(self.storage_path, 'w') as f:
                    json.dump(dict(self._collisions), f, indent=2)
    
    def check_collision(self, hash_value: str, content: str, metadata: Optional[Dict] = None) -> Tuple[bool, Optional[str]]:
        """
        Check if hash collision is real (different content) or false positive.
        
        Returns:
            (is_collision, existing_id_if_collision)
        """
        with self._lock:
            entries = self._collisions.get(hash_value, [])
            
            for entry in entries:
                if entry['content'] != content:
                    # Real collision detected
                    logger.warning(
                        f"Hash collision detected! Hash: {hash_value[:16]}... "
                        f"Existing: {entry['id']}, New: {metadata.get('id', 'unknown')}"
                    )
                    return True, entry['id']
            
            # No collision - register this content
            if metadata:
                self._collisions[hash_value].append({
                    'id': metadata.get('id', 'unknown'),
                    'content': content[:1000],  # Store preview for debugging
                    'timestamp': datetime.now().isoformat()
                })
                
                # Persist periodically
                if len(self._collisions) % 100 == 0:
                    self._save_collisions()
            
            return False, None
    
    def get_collision_stats(self) -> Dict[str, Any]:
        """Report collision statistics."""
        total_hashes = len(self._collisions)
        collision_hashes = sum(1 for v in self._collisions.values() if len(v) > 1)
        
        return {
            'total_unique_hashes': total_hashes,
            'hashes_with_collisions': collision_hashes,
            'collision_rate': collision_hashes / total_hashes if total_hashes > 0 else 0.0,
            'total_registered_entries': sum(len(v) for v in self._collisions.values())
        }


class ContentHasher:
    """
    Enterprise-grade content hashing with multiple strategies,
    collision resistance, and near-duplicate detection.
    """
    
    # Class-level cache for normalized content (LRU via dict ordering in Py3.7+)
    _normalization_cache: Dict[str, Tuple[str, int]] = {}
    _cache_lock = threading.RLock()
    _max_cache_size = 10_000
    
    def __init__(
        self,
        config: Optional[HashConfig] = None,
        collision_resolver: Optional[CollisionResolver] = None,
        enable_perceptual: bool = False
    ):
        self.config = config or HashConfig()
        self.collision_resolver = collision_resolver
        self.perceptual = PerceptualHash() if enable_perceptual else None
        
        # Compile regex patterns once
        self._patterns = {
            'whitespace': re.compile(r'\s+'),
            'punctuation': re.compile(r'[^\w\s]'),
            'numbers': re.compile(r'\d+'),
        }
        
        # Statistics
        self._stats = {
            'hashes_generated': 0,
            'cache_hits': 0,
            'collisions_detected': 0,
            'near_duplicates_found': 0,
            'total_normalization_time_ms': 0.0
        }
    
    # =====================================================================
    # NORMALIZATION STRATEGIES
    # =====================================================================
    
    def normalize(self, text: str, level: Optional[NormalizationLevel] = None) -> str:
        """
        Multi-level text normalization with caching.
        """
        if not text:
            return ""
        
        level = level or self.config.normalization
        
        # Check cache for STANDARD level (most common)
        if level == NormalizationLevel.STANDARD:
            cache_key = f"{hash(text)}:{level.name}"
            with self._cache_lock:
                if cache_key in self._normalization_cache:
                    self._stats['cache_hits'] += 1
                    return self._normalization_cache[cache_key][0]
        
        start_time = datetime.now().timestamp()
        
        # Apply normalization pipeline
        normalized = text
        
        if level == NormalizationLevel.NONE:
            pass  # Raw
        
        elif level == NormalizationLevel.LIGHT:
            normalized = normalized.strip()
        
        elif level == NormalizationLevel.STANDARD:
            normalized = normalized.lower()
            normalized = self._patterns['whitespace'].sub(' ', normalized).strip()
        
        elif level == NormalizationLevel.AGGRESSIVE:
            normalized = normalized.lower()
            normalized = self._patterns['punctuation'].sub('', normalized)
            normalized = self._patterns['numbers'].sub('0', normalized)  # Normalize all numbers
            normalized = self._patterns['whitespace'].sub(' ', normalized).strip()
        
        elif level == NormalizationLevel.SEMANTIC:
            # Requires NLTK - fallback to aggressive if unavailable
            try:
                normalized = self._semantic_normalize(normalized)
            except ImportError:
                warnings.warn("NLTK not available, falling back to AGGRESSIVE normalization")
                normalized = self.normalize(text, NormalizationLevel.AGGRESSIVE)
        
        # Update cache
        if level == NormalizationLevel.STANDARD:
            with self._cache_lock:
                if len(self._normalization_cache) >= self._max_cache_size:
                    # Simple LRU: clear half the cache
                    self._normalization_cache = dict(
                        list(self._normalization_cache.items())[self._max_cache_size//2:]
                    )
                self._normalization_cache[cache_key] = (normalized, len(text))
        
        elapsed_ms = (datetime.now().timestamp() - start_time) * 1000
        self._stats['total_normalization_time_ms'] += elapsed_ms
        
        return normalized
    
    def _semantic_normalize(self, text: str) -> str:
        """
        Advanced normalization with stemming and stopword removal.
        Requires: pip install nltk
        """
        import nltk
        from nltk.corpus import stopwords
        from nltk.stem import PorterStemmer
        
        # Download if needed (cache in production)
        try:
            nltk.data.find('tokenizers/punkt')
        except LookupError:
            nltk.download('punkt', quiet=True)
        try:
            nltk.data.find('corpora/stopwords')
        except LookupError:
            nltk.download('stopwords', quiet=True)
        
        stemmer = PorterStemmer()
        stops = set(stopwords.words('english'))
        
        words = nltk.word_tokenize(text.lower())
        filtered = [stemmer.stem(w) for w in words if w.isalpha() and w not in stops]
        
        return ' '.join(filtered)
    
    # =====================================================================
    # HASH GENERATION
    # =====================================================================
    
    def hash(
        self,
        content: str,
        metadata: Optional[Dict[str, Any]] = None,
        check_collision: bool = True
    ) -> HashResult:
        """
        Generate content hash with full provenance.
        
        Args:
            content: Text content to hash
            metadata: Optional metadata to include in hash
            check_collision: Whether to verify against collision registry
        
        Returns:
            HashResult with metadata and collision status
        """
        start_time = datetime.now().timestamp()
        
        # Normalize
        normalized = self.normalize(content)
        normalized_length = len(normalized)
        
        # Prepare hash input
        hash_input = normalized
        if self.config.include_metadata and metadata:
            # Deterministic metadata serialization
            meta_str = json.dumps(metadata, sort_keys=True, default=str)
            hash_input = f"{normalized}||{meta_str}"
        
        if self.config.salt:
            hash_input = f"{self.config.salt}:{hash_input}"
        
        # Generate hash based on algorithm
        hash_value = self._compute_hash(hash_input)
        
        # Check for collisions
        collision_checked = False
        if check_collision and self.collision_resolver:
            is_collision, existing_id = self.collision_resolver.check_collision(
                hash_value, content, metadata
            )
            collision_checked = True
            if is_collision:
                self._stats['collisions_detected'] += 1
                # Append nonce to make unique while preserving traceability
                hash_value = self._compute_hash(f"{hash_input}:{datetime.now().isoformat()}")
        
        # Compute perceptual hash if enabled
        if self.perceptual:
            simhash = self.perceptual.compute(content)
            # Store in result metadata
            metadata = metadata or {}
            metadata['_simhash'] = simhash
        
        elapsed_ms = (datetime.now().timestamp() - start_time) * 1000
        self._stats['hashes_generated'] += 1
        
        return HashResult(
            hash_value=hash_value,
            algorithm=self.config.algorithm.value,
            normalization=self.config.normalization.name,
            content_length=len(content),
            normalized_length=normalized_length,
            generation_time_ms=elapsed_ms,
            config_version=self.config.version,
            collision_checked=collision_checked
        )
    
    def _compute_hash(self, data: str) -> str:
        """Execute hash algorithm."""
        encoded = data.encode('utf-8')
        
        if self.config.algorithm == HashAlgorithm.FAST:
            try:
                import xxhash
                return xxhash.xxh64(encoded).hexdigest()
            except ImportError:
                warnings.warn("xxhash not installed, falling back to md5")
                return hashlib.md5(encoded).hexdigest()
        
        elif self.config.algorithm == HashAlgorithm.BALANCED:
            return hashlib.md5(encoded).hexdigest()
        
        elif self.config.algorithm == HashAlgorithm.SECURE:
            return hashlib.sha256(encoded).hexdigest()
        
        elif self.config.algorithm == HashAlgorithm.LEGACY:
            return hashlib.sha1(encoded).hexdigest()
        
        else:
            raise ValueError(f"Unknown algorithm: {self.config.algorithm}")
    
    # =====================================================================
    # PERCEPTUAL / NEAR-DUPLICATE DETECTION
    # =====================================================================
    
    def find_near_duplicates(
        self,
        contents: List[str],
        threshold: float = 0.9
    ) -> List[Tuple[int, int, float]]:
        """
        Find near-duplicate pairs in a collection using SimHash.
        
        Returns:
            List of (index1, index2, similarity) tuples
        """
        if not self.perceptual:
            raise RuntimeError("Perceptual hashing not enabled")
        
        # Compute all hashes
        hashes = [self.perceptual.compute(c) for c in contents]
        
        # Find similar pairs (O(n²) - optimize with LSH for large collections)
        duplicates = []
        for i in range(len(hashes)):
            for j in range(i + 1, len(hashes)):
                sim = self.perceptual.similarity(hashes[i], hashes[j])
                if sim >= threshold:
                    duplicates.append((i, j, sim))
                    self._stats['near_duplicates_found'] += 1
        
        return duplicates
    
    def is_near_duplicate(self, content1: str, content2: str, threshold: float = 0.9) -> bool:
        """Check if two contents are near-duplicates."""
        if not self.perceptual:
            return False
        
        hash1 = self.perceptual.compute(content1)
        hash2 = self.perceptual.compute(content2)
        return self.perceptual.similarity(hash1, hash2) >= threshold
    
    # =====================================================================
    # UTILITY METHODS
    # =====================================================================
    
    def get_stats(self) -> Dict[str, Any]:
        """Return operational statistics."""
        return {
            **self._stats,
            'cache_size': len(self._normalization_cache),
            'cache_hit_rate': (
                self._stats['cache_hits'] / 
                (self._stats['cache_hits'] + self._stats['hashes_generated'])
                if self._stats['hashes_generated'] > 0 else 0.0
            ),
            'config': self.config.to_dict()
        }
    
    def verify_integrity(self, content: str, hash_result: HashResult) -> bool:
        """
        Verify that content matches hash (detects corruption).
        """
        recomputed = self.hash(content, check_collision=False)
        return recomputed.hash_value == hash_result.hash_value
    
    @classmethod
    def quick_hash(cls, text: str, algorithm: HashAlgorithm = HashAlgorithm.BALANCED) -> str:
        """
        Static method for simple use cases (backward compatible).
        """
        hasher = cls(config=HashConfig(algorithm=algorithm))
        return hasher.hash(text).hash_value


# ============================================================================
# BACKWARD COMPATIBILITY
# ============================================================================

# Maintain original API for drop-in replacement
def normalize_text(text: str) -> str:
    """Legacy compatibility."""
    return ContentHasher().normalize(text)

def get_hash(text: str) -> str:
    """Legacy compatibility."""
    return ContentHasher.quick_hash(text)