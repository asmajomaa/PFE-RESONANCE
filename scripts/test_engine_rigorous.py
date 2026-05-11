import asyncio
import logging
import sys
import json
from pathlib import Path
import numpy as np

# Add project root to path
sys.path.append(str(Path(__file__).parent.parent))

from resoencoder.core.encoder import ResonanceEncoder, EncoderConfig
from resoencoder.core.vectordb_manager import VectorDBManager

async def test_engine_rigorous():
    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("rigorous_test")
    
    # 1. Setup Components
    logger.info("Initializing Resonance Engine Components...")
    
    encoder = ResonanceEncoder(EncoderConfig(
        model_name="all-MiniLM-L6-v2",
        device="cuda"
    ))
    
    db_mgr = VectorDBManager(
        db_path=Path("data/vector_db"),
        table_name="gold_rag_index",
        embedding_dim=384,
        batch_flush_size=100
    )
    
    # Verify index state
    await db_mgr.initialize()
    stats = await db_mgr.stats()
    logger.info(f"Database Stats: {stats}")
    if stats.get("rows", 0) == 0:
        logger.error("The 'gold_rag_index' is empty. Run build_rag_index.py first.")
        return

    # 2. Define Pedagogical Queries
    queries = [
        "What is the time complexity of binary search in worst case scenario?",
        "Explain how abstract data types like stacks and queues are used.",
        "How do you design a database schema for an e-commerce platform?",
        "Discuss the pedagogical implications of Bloom's Taxonomy in computer science."
    ]
    
    logger.info("Executing Semantic Pedagogical Searches...\n")
    
    for idx, query in enumerate(queries):
        logger.info(f"--- Query {idx+1}: {query} ---")
        
        # Encode Query
        # _generate_embeddings_batch equivalent
        from resoencoder.core.encoder import DocumentInput
        sigs = encoder.encode_documents([DocumentInput(text=query)])
        emb = sigs[0].embedding
        query_vector = emb.tolist() if hasattr(emb, 'tolist') else list(emb)
        
        # Search Database
        results = await db_mgr._search_async(
            query_vector=query_vector,
            top_k=3
        )
        
        # Display Results
        for rank, res in enumerate(results):
            score = res.get("_distance", res.get("score", 0.0))
            text = res.get("text", "Unknown Text")[:120] + "..."
            
            # Extract pedagogical data
            diff = res.get("difficulty", "N/A")
            fund = res.get("fundamental", "N/A")
            proc = res.get("procedural", "N/A")
            anal = res.get("analytical", "N/A")
            
            logger.info(f"Rank {rank+1} (Dist: {score:.4f})")
            logger.info(f"   Text: {text}")
            logger.info(f"   Stats: Diff: {diff} | Fund: {fund} | Proc: {proc} | Anal: {anal}")
            
            try:
                metadata = res.get("metadata", "{}")
                if isinstance(metadata, str):
                    meta_dict = json.loads(metadata)
                    logger.info(f"   Meta: {meta_dict.get('course_code')} | Year: {meta_dict.get('year')}")
            except Exception:
                pass
        print("\n")

    logger.info("Rigorous Test Complete.")

if __name__ == "__main__":
    asyncio.run(test_engine_rigorous())
