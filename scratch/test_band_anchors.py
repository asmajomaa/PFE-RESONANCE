import os
from pprint import pprint
from resoencoder.core.engine import ResonanceEngine

def main():
    print("Initializing Resonance Engine with V3 Zero-Shot Anchors...")
    engine = ResonanceEngine()
    
    test_texts = [
        # Fundamental
        "A vector is a mathematical quantity that has both magnitude and direction.",
        
        # Procedural
        "To calculate the dot product of two vectors, multiply their corresponding components and sum the results.",
        
        # Analytical
        "While standard vectors represent linear magnitude, tensors generalize this to describe multidimensional arrays of numbers that transform according to specific rules under a change of coordinates.",
        
        # Creative / Application
        "Design a physics engine that utilizes vector mathematics to simulate the trajectory of a projectile affected by gravity and wind resistance."
    ]
    
    print("\n--- Ingesting Documents ---")
    node_ids = []
    for i, text in enumerate(test_texts):
        node_id = engine.ingest_text(text, metadata={"name": f"Doc_{i+1}", "content_type": "theory"})
        node_ids.append(node_id)
        
        # Retrieve the node to see the metadata
        node = engine.graph.get_node(node_id)
        print(f"\nDocument {i+1}:")
        print(f"Text: '{text[:60]}...'")
        print(f"Band: {node.metadata.get('resonance_band')}")
        print(f"Confidence: {node.metadata.get('band_confidence'):.4f}")
        print(f"Source: {node.metadata.get('band_source')}")

    print("\n--- Calculating Resonance Edge ---")
    # Compare Fundamental vs Procedural
    sig1 = engine.graph.get_node(node_ids[0])
    sig2 = engine.graph.get_node(node_ids[1])
    
    res = engine.encoder.calculate_resonance(sig1.__dict__, sig2.__dict__)
    print("\nResonance between Fundamental (Doc 1) and Procedural (Doc 2):")
    print(f"Total Strength: {res['strength']:.4f}")
    print(f"Band Proximity Score: {res['components'].get('band_proximity', 0.0):.4f}")
    
    # Compare Fundamental vs Creative (Should have lower band proximity)
    sig3 = engine.graph.get_node(node_ids[3])
    res2 = engine.encoder.calculate_resonance(sig1.__dict__, sig3.__dict__)
    print("\nResonance between Fundamental (Doc 1) and Creative (Doc 4):")
    print(f"Total Strength: {res2['strength']:.4f}")
    print(f"Band Proximity Score: {res2['components'].get('band_proximity', 0.0):.4f}")

if __name__ == "__main__":
    main()
