
import os
import sys
from pathlib import Path

# Add project root to path
sys.path.append(str(Path(__file__).parent.parent.parent))

from resoencoder.core.encoder import ResonanceEncoder, DocumentInput
from resoencoder.core.graph import ResonanceGraph

def test_v4_alignment():
    print("Starting Resonance v4.0 Validation...")
    
    # 1. Initialize Encoder (Should load SetFit model automatically)
    encoder = ResonanceEncoder()
    
    # 2. Test Concepts
    docs = [
        DocumentInput(text="A variable is a container for storing data values.", id="doc1"),
        DocumentInput(text="In Python, you create a variable by assigning a value to it.", id="doc2"),
        DocumentInput(text="Design an optimized B-Tree indexing system for a distributed database.", id="doc3")
    ]
    
    print("--- Phase 1: Encoding & Cognitive Classification ---")
    sigs = encoder.encode_documents(docs)
    
    for sig in sigs:
        print(f"ID: {sig.id} | Band: {sig.primary_concept} | Max Prob: {max(sig.concept_distribution.values()):.2f}")
    
    # 3. Test Graph Physics
    print("--- Phase 2: Band-Aware Graph Physics ---")
    graph = ResonanceGraph(resonance_dim=384) # MiniLM dim
    graph.add_nodes_batch(sigs)
    
    # Check connections
    for i in range(len(docs)):
        conns = graph.get_node_connections(i)
        print(f"Node {i} ('{docs[i].text[:20]}...') -> Connections: {conns}")
        
    print("Validation Complete. v4.0 Active Learning Architecture is LIVE.")

if __name__ == "__main__":
    test_v4_alignment()
