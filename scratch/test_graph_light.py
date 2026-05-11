
import sys
import os
import threading
import numpy as np

# Add project root to path
sys.path.append(os.getcwd())

from resoencoder.core.graph import ResonanceGraph
from resoencoder.core.resonance_calculator import ResonanceConfig

print("🔹 Initializing Lightweight ResonanceGraph...")
config = ResonanceConfig()
graph = ResonanceGraph(config=config)

print("🧪 Testing Batch Addition...")
# Create dummy signatures
class MockSig:
    def __init__(self, id, text):
        self.id = id
        self.text = text
        self.embedding = np.random.rand(768).tolist()
        self.frequency_profile = np.random.rand(64).tolist()
        self.metadata = {"text": text}
    
    def to_dict(self):
        return {
            "id": self.id,
            "embedding": self.embedding,
            "frequency_profile": self.frequency_profile,
            "metadata": self.metadata
        }

sigs = [MockSig(f"node_{i}", f"Sample text {i}") for i in range(5)]

try:
    graph.add_nodes_batch(sigs)
    print(f"✅ Batch addition successful. Nodes: {len(graph.embeddings)}")
    
    print("🔍 Testing Graph Property Access...")
    G = graph.graph
    print(f"✅ Graph property successful. Nodes in NetworkX: {G.number_of_nodes()}")
    print(f"✅ Edges in NetworkX: {G.number_of_edges()}")
    
    # Check edge data
    for u, v, data in G.edges(data=True):
        print(f"   Edge {u} -> {v}: {data}")
        break

except Exception as e:
    print("\n❌ CRASH DETECTED:")
    import traceback
    traceback.print_exc()
