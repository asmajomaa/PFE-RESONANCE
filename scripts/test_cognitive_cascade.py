import asyncio
import logging
import sys
import os
from pathlib import Path
import numpy as np

# Add project root to path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.append(str(PROJECT_ROOT))

from resoencoder.core.encoder import ResonanceEncoder, EncoderConfig, DocumentInput
from resoencoder.core.redis_cache import RedisCache

async def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(name)s | %(message)s")
    logger = logging.getLogger("test_cognitive_cascade")
    
    logger.info("Initializing ResonanceEncoder config...")
    # Using nomic-embed-text-v1.5 to match the projector's 768d input
    config = EncoderConfig(
        model_name="nomic-ai/nomic-embed-text-v1.5",
        device="cpu",
        enable_cache=False
    )
    
    logger.info("Initializing ResonanceEncoder...")
    encoder = ResonanceEncoder(config)
    
    # ── Test 1: Batch Projection ───────────────────────────────────────────
    logger.info("--- TEST 1: Batch Projection & NodeSignature Verification ---")
    docs = [
        DocumentInput(id="doc1", text="An introduction to python variables and basic loops.", metadata={"tenant_id": "tenant_1", "daily_limit": 10}),
        DocumentInput(id="doc2", text="Implementing a red-black tree with self-balancing insertion operations.", metadata={"tenant_id": "tenant_1", "daily_limit": 10})
    ]
    
    sigs = encoder.encode_documents(docs)
    logger.info(f"Successfully encoded {len(sigs)} documents.")
    for sig in sigs:
        logger.info(f"Doc ID: {sig.id}")
        logger.info(f"  Primary concept: {sig.primary_concept} (confidence: {sig.confidence:.4f})")
        logger.info(f"  Routing tier: {sig.metadata.get('routing_tier')}")
        logger.info(f"  Projected embedding present: {sig.projected_embedding is not None}")
        if sig.projected_embedding is not None:
            logger.info(f"  Projected embedding dim: {len(sig.projected_embedding)}")
            # Confirm length is 256
            assert len(sig.projected_embedding) == 256, f"Expected 256d, got {len(sig.projected_embedding)}"
            
    # ── Test 2: Budgeting and Fallback ──────────────────────────────────────
    logger.info("--- TEST 2: Tenant Budgeting & Fallback ---")
    
    # Let's clear any existing budget keys in Redis first to ensure clean test
    if encoder.redis_cache is not None and encoder.redis_cache.available:
        try:
            logger.info("Clearing budget cache for budget_test_tenant...")
            await encoder.redis_cache.redis.delete("budget:budget_test_tenant:limit")
            await encoder.redis_cache.redis.delete("budget:budget_test_tenant:used")
            # Clear cache for the test texts
            text_a = "Highly complex pedagogical content designed to trigger Tier 3 analysis A."
            text_b = "Highly complex pedagogical content designed to trigger Tier 3 analysis B."
            # We want to clear cache so they don't hit cache
            import hashlib
            key_a = f"llm_cache:{hashlib.sha256(text_a.encode()).hexdigest()}"
            key_b = f"llm_cache:{hashlib.sha256(text_b.encode()).hexdigest()}"
            await encoder.redis_cache.redis.delete(key_a)
            await encoder.redis_cache.redis.delete(key_b)
        except Exception as e:
            logger.warning(f"Failed to clear redis test keys: {e}")
            
    # Set limit to 1
    doc_budget_1 = DocumentInput(
        id="budget_1",
        text="Highly complex pedagogical content designed to trigger Tier 3 analysis A.",
        metadata={"tenant_id": "budget_test_tenant", "daily_limit": 1}
    )
    doc_budget_2 = DocumentInput(
        id="budget_2",
        text="Highly complex pedagogical content designed to trigger Tier 3 analysis B.",
        metadata={"tenant_id": "budget_test_tenant", "daily_limit": 1}
    )
    
    logger.info("Sending first document (should consume budget)...")
    sigs_budget_1 = encoder.encode_documents([doc_budget_1])
    sig1 = sigs_budget_1[0]
    logger.info(f"Budget 1 Routing Tier: {sig1.metadata.get('routing_tier')}")
    logger.info(f"Budget 1 Manual Review: {sig1.metadata.get('manual_review')}")
    logger.info(f"Budget 1 Budget Exhausted: {sig1.metadata.get('budget_exhausted')}")
    
    logger.info("Sending second document (should trigger fallback/manual review because budget=1)...")
    sigs_budget_2 = encoder.encode_documents([doc_budget_2])
    sig2 = sigs_budget_2[0]
    logger.info(f"Budget 2 Routing Tier: {sig2.metadata.get('routing_tier')}")
    logger.info(f"Budget 2 Manual Review: {sig2.metadata.get('manual_review')}")
    logger.info(f"Budget 2 Budget Exhausted: {sig2.metadata.get('budget_exhausted')}")
    
    if encoder.redis_cache is not None and encoder.redis_cache.available:
        assert sig2.metadata.get("budget_exhausted") is True, "Budget fallback did not trigger."
        assert sig2.metadata.get("manual_review") is True, "Manual review flag not set."
        logger.info("SUCCESS: Budget limit and manual review fallback verified!")
    else:
        logger.info("Redis not available, budget test skipped or passed gracefully.")

    # ── Test 3: Redis Cache Hits ───────────────────────────────────────────
    logger.info("--- TEST 3: Redis LLM Cache ---")
    if encoder.redis_cache is not None and encoder.redis_cache.available:
        # Re-clear cache first
        text_cache_test = "Completely unique text for cache testing."
        import hashlib
        key_cache = f"llm_cache:{hashlib.sha256(text_cache_test.encode()).hexdigest()}"
        await encoder.redis_cache.redis.delete(key_cache)
        await encoder.redis_cache.redis.delete("budget:cache_test_tenant:used")
        
        doc_cache_1 = DocumentInput(
            id="cache_1",
            text=text_cache_test,
            metadata={"tenant_id": "cache_test_tenant", "daily_limit": 10}
        )
        
        logger.info("Encoding first time (cache miss/populating)...")
        sigs_cache_1 = encoder.encode_documents([doc_cache_1])
        sig_c1 = sigs_cache_1[0]
        logger.info(f"First encoding routing: {sig_c1.metadata.get('routing_tier')} | Cache hit: {sig_c1.metadata.get('cache_hit')}")
        
        logger.info("Encoding second time (should cache hit)...")
        sigs_cache_2 = encoder.encode_documents([doc_cache_1])
        sig_c2 = sigs_cache_2[0]
        logger.info(f"Second encoding routing: {sig_c2.metadata.get('routing_tier')} | Cache hit: {sig_c2.metadata.get('cache_hit')}")
        
        assert sig_c2.metadata.get("cache_hit") is True, "Cache hit did not trigger."
        logger.info("SUCCESS: Redis LLM caching verified!")
    else:
        logger.info("Redis not available, cache test skipped.")

    logger.info("All tests completed successfully!")

if __name__ == "__main__":
    asyncio.run(main())
