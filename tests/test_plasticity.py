
import sys
import os
from pathlib import Path
import numpy as np

# Add project root to path
sys.path.append(str(Path(__file__).parent.parent))

from resoencoder.core.resonance_calculator import ResonanceCalculator

def test_brain_plasticity():
    print("="*60)
    print("TESTING BRAIN PLASTICITY (ADAPTIVE WEIGHTS)")
    print("="*60)

    # 1. Initialize Calculator
    calc = ResonanceCalculator()
    print("\n[1] Initial Weights:")
    for k, v in calc.get_weights().items():
        print(f"  - {k}: {v:.4f}")

    # 2. Create Dummy Data
    # Item 1: "History of Rome"
    # Item 2: "History of Greece"
    # High Semantic Similarity, Low Temporal (different eras), High Content Compatibility
    
    # Mock embeddings (random but similar)
    emb1 = np.random.rand(128).astype(np.float32)
    emb2 = emb1 + np.random.normal(0, 0.1, 128).astype(np.float32) # Similar
    
    # Mock frequencies (random)
    freq1 = np.random.rand(64).astype(np.float32)
    freq2 = np.random.rand(64).astype(np.float32)
    
    sig1 = {
        'embedding': emb1,
        'frequency_profile': freq1,
        'metadata': {'timestamp': '2023-01-01T10:00:00', 'content_type': 'theory'}
    }
    sig2 = {
        'embedding': emb2,
        'frequency_profile': freq2,
        'metadata': {'timestamp': '2023-06-01T10:00:00', 'content_type': 'theory'}
    }

    # 3. Initial Resonance Calculation
    res_initial = calc.calculate_resonance(sig1, sig2)
    print(f"\n[2] Initial Resonance Strength: {res_initial['strength']:.4f}")
    print("    Component Scores:")
    for k, v in res_initial['components'].items():
        print(f"      - {k}: {v:.4f}")

    # 4. User Feedback
    # Let's say the user thinks these are VERY related (Strength should be 1.0)
    # But currently it might be lower because of temporal difference or random frequency match.
    print("\n[3] User Feedback: 'These are strongly connected!' (Target: 1.0)")
    
    # Train for a few steps to simulate "learning"
    print("    Adjusting weights...")
    for _ in range(5):
        calc.adjust_weights(sig1, sig2, user_feedback=1.0)

    # 5. Check New Weights
    print("\n[4] New Weights:")
    for k, v in calc.get_weights().items():
        print(f"  - {k}: {v:.4f}")

    # 6. New Resonance Calculation
    res_final = calc.calculate_resonance(sig1, sig2)
    print(f"\n[5] Final Resonance Strength: {res_final['strength']:.4f}")
    
    # Verification
    improvement = res_final['strength'] - res_initial['strength']
    print(f"\n[6] Result: Score improved by {improvement:.4f}")
    
    if improvement > 0:
        print("[SUCCESS] The engine learned to value the components that made these items similar.")
    else:
        print("[FAILURE] The engine did not adapt.")

if __name__ == "__main__":
    test_brain_plasticity()
