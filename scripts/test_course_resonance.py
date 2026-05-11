import asyncio
import logging
import sys
from pathlib import Path
import numpy as np

# Add project root to path
sys.path.append(str(Path(__file__).parent.parent))

from resoencoder.core.encoder import ResonanceEncoder, EncoderConfig
from resoencoder.core.graph import ResonanceGraph, ResonanceGraphConfig
from resoencoder.core.labeling import ActorCriticLabeler

# Mock Critic for testing (since I can't call real Gemini in this script without setup)
class MockCritic:
    async def generate_json(self, prompt: str):
        # Always approves for testing
        return {"is_correct": True, "corrected_category": None, "reasoning": "Mock consensus achieved."}

async def test_multi_course_resonance():
    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("test_workflow")
    
    # 1. Setup Components
    logger.info("Initializing Hardened Resonance Components...")
    encoder = ResonanceEncoder(EncoderConfig(model_name="all-MiniLM-L6-v2"))
    graph = ResonanceGraph(ResonanceGraphConfig(embedding_dim=384))
    labeler = ActorCriticLabeler(actor=encoder, critic=MockCritic())
    
    # 2. Define Multi-Course Data
    course_data = {
        "Data Structures": [
            "A Linked List consists of nodes where each node contains data and a pointer to the next node.",
            "Explain the difference between a stack and a queue in terms of LIFO and FIFO.",
            "Analyze the time complexity of QuickSort in the worst-case scenario."
        ],
        "AI Ethics": [
            "Algorithmic bias occurs when an algorithm produces results that are systematically prejudiced.",
            "Discuss the ethical implications of using facial recognition in public surveillance.",
            "Evaluate the trade-off between model accuracy and interpretability in healthcare AI."
        ]
    }
    
    # 3. Process & Ingest via Actor-Critic v2
    logger.info("Ingesting courses via Actor-Critic v2 Consensus...")
    all_signatures = []
    
    for course, docs in course_data.items():
        logger.info(f"Processing course: {course}")
        for doc in docs:
            # consensus labelling
            consensus = await labeler.label_document(doc)
            logger.info(f"  [{consensus.final_label}] {doc[:50]}... (Conf: {consensus.confidence:.2f})")
            
            # Encode with final label
            from resoencoder.core.encoder import DocumentInput
            sigs = encoder.encode_documents([DocumentInput(text=doc)])
            sig = sigs[0]
            sig.primary_concept = consensus.final_label
            sig.metadata = {"course": course}
            sig.confidence = consensus.confidence
            all_signatures.append(sig)
            
    # Add to Graph
    graph.add_nodes_batch(all_signatures)
    
    # 4. Analyze Results
    logger.info("Analyzing Cross-Course Resonance...")
    
    # Find path between "Linked List" (DS) and "AI Ethics" (Ethics)
    # ids are 0 to 5
    path = graph.find_path(0, 5) # From 1st DS doc to 3rd Ethics doc
    
    logger.info(f"Pedagogical Path (DS -> Ethics): {path}")
    
    # Check resonance strengths
    if len(path) >= 2:
        for i in range(len(path)-1):
            u, v = path[i], path[i+1]
            # Find edge weight
            weight = next((e["weight"] for e in graph.edges[u] if e["target"] == v), 0.0)
            logger.info(f"  Step {i}: Node {u} -> Node {v} | Resonance: {weight:.4f}")

    logger.info("Workflow test complete.")

if __name__ == "__main__":
    asyncio.run(test_multi_course_resonance())
