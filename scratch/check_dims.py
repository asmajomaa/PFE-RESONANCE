from resoencoder.core.engine import ResonanceEngine
import numpy as np

def main():
    engine = ResonanceEngine()
    print(f"Engine resonance_dim: {engine.resonance_dim}")
    print(f"Encoder resonance_dim: {engine.encoder.resonance_dim}")
    print(f"Graph embedding_dim: {engine.graph.config.embedding_dim}")
    print(f"VectorDB dim: {engine.vector_db.dim}")
    
    test_emb = engine.encoder.encode_batch(["test"])[0]["embedding"]
    print(f"Actual encoding dim: {test_emb.shape[0]}")

if __name__ == "__main__":
    main()
