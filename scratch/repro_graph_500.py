
import sys
import os

# Add project root to path
sys.path.append(os.getcwd())

try:
    from resoencoder.core.engine import create_resonance_engine
    print("🚀 Initializing Engine...")
    engine = create_resonance_engine()
    
    # Try to access the graph property (which is causing the 500 error)
    print("🔍 Accessing Graph Property...")
    G = engine.graph.graph
    print(f"✅ Success! Graph has {G.number_of_nodes()} nodes.")
    
except Exception as e:
    print("\n❌ CRASH DETECTED:")
    import traceback
    traceback.print_exc()
