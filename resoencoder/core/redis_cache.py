"""
resoencoder/core/redis_cache.py
=================================
Thin async wrapper around the Redis client providing:
  1. LLM result caching  — keyed by SHA-256 of text, TTL 30 days.
  2. Per-tenant daily API call budget counters.
  3. General-purpose async cache get/set helpers.

Environment variables:
  REDIS_URL — e.g. redis://localhost:6379/0  or  rediss://... for TLS
"""

import hashlib
import json
import logging
import os
from typing import Any, Optional

logger = logging.getLogger("redis_cache")

try:
    import redis.asyncio as aioredis
    REDIS_AVAILABLE = True
except ImportError:
    REDIS_AVAILABLE = False
    logger.warning(
        "redis package not installed. Run: pip install redis\n"
        "RedisCache will run in no-op fallback mode."
    )

# ─────────────────────────────────────────────────────────────────────────────
# Constants
# ─────────────────────────────────────────────────────────────────────────────
LLM_CACHE_TTL_SECONDS   = 30 * 24 * 3600   # 30 days
BUDGET_RESET_TTL_SECONDS = 24 * 3600        # 24 hours (daily counter)
DEFAULT_DAILY_LLM_BUDGET = 100              # calls per tenant per day


class RedisCache:
    """
    Async Redis wrapper for the Resonance Engine.

    Usage:
        cache = RedisCache()
        await cache.connect()
        result = await cache.get_llm_cache("some text")
        await cache.set_llm_cache("some text", {"band": "analytical"})
        await cache.close()
    """

    def __init__(self, url: Optional[str] = None):
        self._url    = url or os.getenv("REDIS_URL", "redis://localhost:6379/0")
        self._client: Optional[Any] = None
        # Explicit opt-out: REDIS_DISABLED=1 (or empty REDIS_URL) → pure no-op mode.
        # Useful on TLS-intercepting / offline networks where Upstash is unreachable
        # and the per-request connect timeouts would otherwise stall every LLM call.
        self._disabled = (
            os.getenv("REDIS_DISABLED", "").lower() in ("1", "true", "yes")
            or not self._url.strip()
        )
        # Circuit breaker: after this many consecutive runtime failures we trip to
        # no-op mode so we stop paying the socket-timeout cost on every request.
        self._fail_count = 0
        self._fail_threshold = 3

    def _note_success(self) -> None:
        self._fail_count = 0

    def _note_failure(self, e: Exception) -> None:
        """Track a runtime failure; trip the breaker to no-op after the threshold."""
        self._fail_count += 1
        if self._client is not None and self._fail_count >= self._fail_threshold:
            logger.warning(
                f"RedisCache: {self._fail_count} consecutive failures ({e}). "
                f"Tripping circuit breaker → no-op mode for the rest of this run."
            )
            self._client = None

    # ─────────────────────────────────────────────────────────────────────────
    # Connection lifecycle
    # ─────────────────────────────────────────────────────────────────────────

    async def connect(self) -> None:
        """Open the Redis connection pool. Call once at startup."""
        if not REDIS_AVAILABLE:
            logger.warning("Redis not available — cache operating in no-op mode.")
            return
        if self._disabled:
            logger.info("RedisCache disabled (REDIS_DISABLED / empty REDIS_URL) — no-op mode.")
            return

        kwargs: dict = {
            "encoding": "utf-8",
            "decode_responses": True,
            "socket_connect_timeout": 2,
            "socket_timeout": 2,
        }

        # Upstash uses rediss:// (TLS). Windows CA stores often reject Upstash's
        # intermediate cert chain. Skip verification for the Upstash connection —
        # the connection is still encrypted, only the cert chain check is skipped.
        if self._url.startswith("rediss://"):
            kwargs["ssl_cert_reqs"] = "none"

        try:
            client = aioredis.from_url(self._url, **kwargs)
            await client.ping()  # type: ignore[misc]
            self._client = client
            logger.info(f"RedisCache connected to: {self._url}")
        except Exception as e:
            self._client = None
            logger.warning(f"RedisCache: connection failed ({e}). Operating in no-op mode.")

    async def close(self) -> None:
        """Close the Redis connection pool."""
        if self._client:
            await self._client.aclose()
            self._client = None
            logger.info("RedisCache: connection closed.")

    @property
    def available(self) -> bool:
        return self._client is not None

    # ─────────────────────────────────────────────────────────────────────────
    # LLM result cache (Tier-3 gating)
    # ─────────────────────────────────────────────────────────────────────────

    @staticmethod
    def _llm_cache_key(text: str) -> str:
        """Deterministic SHA-256 cache key for a text chunk."""
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
        return f"llm_cache:{digest}"

    async def get_llm_cache(self, text: str) -> Optional[dict]:
        """
        Return the cached LLM classification result for this text,
        or None if the cache is cold or unavailable.
        """
        if not self.available:
            return None
        key = self._llm_cache_key(text)
        try:
            raw = await self._client.get(key)
            self._note_success()
            if raw:
                logger.debug(f"LLM cache HIT: {key[:32]}...")
                return json.loads(raw)
            return None
        except Exception as e:
            logger.warning(f"Redis GET failed: {e}")
            self._note_failure(e)
            return None

    async def set_llm_cache(self, text: str, result: dict) -> None:
        """
        Store an LLM classification result with a 30-day TTL.
        result should be: {band, confidence, reasoning}
        """
        if not self.available:
            return
        key = self._llm_cache_key(text)
        try:
            await self._client.setex(
                name=key,
                time=LLM_CACHE_TTL_SECONDS,
                value=json.dumps(result),
            )
            self._note_success()
            logger.debug(f"LLM cache SET: {key[:32]}...")
        except Exception as e:
            logger.warning(f"Redis SET failed: {e}")
            self._note_failure(e)

    async def invalidate_llm_cache(self, text: str) -> None:
        """Explicitly evict a cached LLM result (e.g. after a teacher correction)."""
        if not self.available:
            return
        key = self._llm_cache_key(text)
        await self._client.delete(key)

    # ─────────────────────────────────────────────────────────────────────────
    # Per-tenant daily LLM budget (Tier-3 gating)
    # ─────────────────────────────────────────────────────────────────────────

    @staticmethod
    def _budget_key(tenant_id: str) -> str:
        return f"llm_budget:{tenant_id}"

    async def check_and_consume_budget(
        self,
        tenant_id: str,
        daily_limit: int = DEFAULT_DAILY_LLM_BUDGET,
    ) -> bool:
        """
        Attempt to consume 1 unit from the tenant's daily LLM budget.

        Returns True  → budget available, call consumed.
        Returns False → budget exhausted, caller must fall back to Tier-2.
        """
        if not self.available:
            # If Redis is down, fail open: allow the call
            logger.warning("Redis unavailable — LLM budget check skipped, allowing call.")
            return True

        key = self._budget_key(tenant_id)
        try:
            # Increment atomically
            current = await self._client.incr(key)
            if current == 1:
                # First call today — set expiry to end of day (24h TTL)
                await self._client.expire(key, BUDGET_RESET_TTL_SECONDS)

            self._note_success()
            if current > daily_limit:
                logger.warning(
                    f"Tenant {tenant_id} LLM budget exhausted "
                    f"({current}/{daily_limit}). Routing to Tier-2 fallback."
                )
                return False

            logger.debug(f"LLM budget: tenant {tenant_id} used {current}/{daily_limit}")
            return True

        except Exception as e:
            logger.warning(f"Budget check failed: {e} — allowing call (fail-open).")
            self._note_failure(e)
            return True

    async def get_budget_remaining(
        self,
        tenant_id: str,
        daily_limit: int = DEFAULT_DAILY_LLM_BUDGET,
    ) -> int:
        """Return how many LLM calls the tenant has left today."""
        if not self.available:
            return daily_limit
        key = self._budget_key(tenant_id)
        try:
            raw = await self._client.get(key)
            used = int(raw) if raw else 0
            return max(0, daily_limit - used)
        except Exception:
            return daily_limit

    # ─────────────────────────────────────────────────────────────────────────
    # General-purpose cache helpers
    # ─────────────────────────────────────────────────────────────────────────

    async def get(self, key: str) -> Optional[str]:
        """Get a raw string value by key."""
        if not self.available:
            return None
        try:
            return await self._client.get(key)
        except Exception as e:
            logger.warning(f"Redis GET({key}) failed: {e}")
            return None

    async def set(self, key: str, value: str, ttl_seconds: int = 3600) -> None:
        """Set a raw string value with TTL."""
        if not self.available:
            return
        try:
            await self._client.setex(name=key, time=ttl_seconds, value=value)
        except Exception as e:
            logger.warning(f"Redis SET({key}) failed: {e}")

    async def delete(self, key: str) -> None:
        """Delete a key."""
        if not self.available:
            return
        try:
            await self._client.delete(key)
        except Exception as e:
            logger.warning(f"Redis DELETE({key}) failed: {e}")

    async def health_check(self) -> dict:
        """Return Redis connection health status."""
        if not self.available:
            return {"status": "unavailable", "reason": "not_connected"}
        try:
            await self._client.ping()
            info = await self._client.info("server")
            return {
                "status": "healthy",
                "version": info.get("redis_version", "unknown"),
                "url": self._url.split("@")[-1],  # strip credentials
            }
        except Exception as e:
            return {"status": "unhealthy", "error": str(e)}
