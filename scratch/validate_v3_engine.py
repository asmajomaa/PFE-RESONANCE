import os
import sys
import asyncio
import numpy as np
from pathlib import Path

# Add project root to path
sys.path.append(os.getcwd())

from resoencoder.core.engine import ResonanceEngine, create_resonance_engine
from resoencoder.core.encoder import DocumentInput

async def validate_engine():
    print("Initializing Resonance Engine V3 Validation...")
    
    # 1. Setup Engine
    engine = create_resonance_engine(
        text_model="nomic-ai/nomic-embed-text-v1.5",
        resonance_dim=768
    )
    
    # 2. Test Ingestion
    print("\nTesting Ingestion...")
    theory_text = """
    Quantum Resonance Theory (QRT) posits that pedagogical information can be mapped 
    to specific frequency bands within a latent space. By analyzing the harmonic 
    relationships between concepts, we can optimize the learning pathway for 
    maximum information retention.
    """
    doc = DocumentInput(
        id="node_qrt_001",
        text=theory_text,
        metadata={"type": "theory", "subject": "physics"}
    )
    
    node_id = engine.ingest_text(doc.text, metadata=doc.metadata)
    print(f"Ingested theory as node: {node_id}")
    
    # 3. Test Graph Retrieval
    print("\nTesting Graph State...")
    graph = engine.get_graph_data()
    print(f"Nodes: {len(graph['nodes'])}, Edges: {len(graph['links'])}")
    if len(graph['nodes']) == 0:
        raise Exception("Graph is empty after ingestion!")
    
    # 4. Test Mastery Persistence
    print("\nTesting Mastery EMA (Exponential Moving Average)...")
    student_id = "00000000-0000-0000-0000-000000000000" # Dummy UUID for test
    
    # Initial update
    # Initial update
    engine.mastery.update_student_progress(student_id, node_id, 0.9)
    roadmap = engine.mastery.get_student_roadmap(student_id)
    mastery_data = {item['node_id']: item['mastery_score'] for item in roadmap.get('mastery', [])}
    score1 = mastery_data.get(node_id, 0)
    print(f"Update 1 (Score 0.9) -> Mastery: {score1:.4f}")
    
    # Second update
    engine.mastery.update_student_progress(student_id, node_id, 0.5)
    roadmap2 = engine.mastery.get_student_roadmap(student_id)
    mastery_data2 = {item['node_id']: item['mastery_score'] for item in roadmap2.get('mastery', [])}
    score2 = mastery_data2.get(node_id, 0)
    print(f"Update 2 (Score 0.5) -> Mastery: {score2:.4f}")
    
    # EMA check: 0.7*0.9 + 0.3*0.5 = 0.63 + 0.15 = 0.78
    expected = 0.78
    if abs(score2 - expected) > 0.01:
         print(f"⚠️ EMA Calculation mismatch! Expected ~{expected}, got {score2}")
    else:
         print(f"EMA Calculation validated: {score2}")

    print("\nResonance Engine V3 Validation Complete!")

if __name__ == "__main__":
    asyncio.run(validate_engine())
