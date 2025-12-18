
import sys
import os
from pathlib import Path
import shutil

# Add project root to path
sys.path.append(str(Path(__file__).parent.parent))

from resoencoder.core.engine import create_resonance_engine

def test_engine_plasticity():
    print("="*60)
    print("TESTING ENGINE-LEVEL BRAIN PLASTICITY")
    print("="*60)

    # 1. Initialize Engine
    print("\n[1] Initializing Engine...")
    engine = create_resonance_engine()
    
    # 2. Ingest Content
    print("\n[2] Ingesting Content...")
    # Two items that are conceptually similar (Physics) but might have different other attributes
    text1 = "Newton's laws of motion describe the relationship between a body and the forces acting upon it."
    text2 = "Classical mechanics is a physical theory describing the motion of macroscopic objects."
    
    node1 = engine.ingest_text(text1, metadata={'title': "Newton's Laws", 'content_type': 'theory'})
    node2 = engine.ingest_text(text2, metadata={'title': "Classical Mechanics", 'content_type': 'theory'})
    
    print(f"    Ingested Node {node1} and Node {node2}")

    # 3. Check Initial Connection
    print("\n[3] Checking Initial Connection...")
    # Force a check even if not automatically connected (though they likely are)
    sig1 = engine.graph.get_node(node1)['signature']
    sig2 = engine.graph.get_node(node2)['signature']
    initial_res = engine.encoder.resonance_calculator.calculate_resonance(sig1, sig2)
    print(f"    Initial Resonance Strength: {initial_res['strength']:.4f}")
    
    initial_weights = engine.encoder.resonance_calculator.get_weights()
    print("    Initial Weights:", initial_weights)

    # 4. Provide Feedback
    print("\n[4] Providing Feedback (User says: 'These are 100% related')...")
    feedback_result = engine.provide_feedback(node1, node2, feedback_score=1.0)
    
    if feedback_result['success']:
        print("    Feedback processed successfully.")
        print("    New Weights:", feedback_result['new_weights'])
    else:
        print("    [FAILURE] Feedback processing failed:", feedback_result.get('error'))
        return

    # 5. Verify Improvement
    print("\n[5] Verifying Improvement...")
    final_res = engine.encoder.resonance_calculator.calculate_resonance(sig1, sig2)
    print(f"    Final Resonance Strength: {final_res['strength']:.4f}")
    
    improvement = final_res['strength'] - initial_res['strength']
    print(f"    Improvement: {improvement:.4f}")
    
    if improvement > 0:
        print("[SUCCESS] Engine adapted successfully.")
    else:
        print("[FAILURE] No improvement detected.")

if __name__ == "__main__":
    test_engine_plasticity()
