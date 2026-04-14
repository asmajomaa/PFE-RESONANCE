import os
import sys
import torch
import numpy as np
from dotenv import load_dotenv

# Add parent directory to path to import resoencoder
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from resoencoder.core.engine import ResonanceEngine
from resoencoder.core.supabase_db import SupabaseDB

def run_diagnostics():
    print("=" * 60)
    print("  RESONANCE ENGINE - SYSTEM DIAGNOSTICS")
    print("=" * 60)
    
    # 1. Environment Check
    print("\n[1/5] Checking Environment...")
    load_dotenv()
    url = os.getenv("SUPABASE_URL")
    key = os.getenv("SUPABASE_ANON_KEY")
    
    if not url or not key:
        print("   [ERROR] ERROR: SUPABASE_URL or SUPABASE_ANON_KEY missing in .env")
        return False
    print(f"   [OK] Supabase URL: {url[:30]}...")
    
    # 2. Hardware / GPU Check
    print("\n[2/5] Checking Hardware...")
    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"   [OK] Device identified: {device}")
    if device == "cuda":
        print(f"   [OK] GPU: {torch.cuda.get_device_name(0)}")
    
    # 3. Supabase Direct Connectivity Check
    print("\n[3/5] Checking Supabase Direct Connectivity...")
    try:
        db = SupabaseDB(use_test_tables=True)
        # Check if we can fetch from test_nodes
        nodes = db.get_all_nodes()
        print(f"   [OK] Successfully connected to '{db.nodes_table}' table.")
        print(f"   [OK] Current row count: {len(nodes)}")
    except Exception as e:
        print(f"   [ERROR] ERROR: Supabase connection failed: {e}")
        return False
        
    # 4. Vector RPC Check
    print("\n[4/4] Checking pgvector match_nodes RPC...")
    try:
        # Create a dummy embedding (1024 dim for Multilingual-E5)
        dummy_vector = np.random.randn(1024).tolist()
        results = db.search_nodes(dummy_vector, match_threshold=0.0, match_count=1)
        print(f"   [OK] RPC '{db.match_rpc}' is callable (Results: {len(results)})")
    except Exception as e:
        print(f"   [ERROR] ERROR: Vector matching RPC failed. Check if 'match_nodes' is defined in Supabase.")
        print(f"   Details: {e}")
        # Note: If this fails, it might be because the function signature or return type is wrong
        return False

    # 5. Engine Initialization Check
    print("\n[5/5] Re-initializing ResonanceEngine (Test Mode)...")
    try:
        engine = ResonanceEngine(use_supabase=True, use_test_tables=True)
        print("   [OK] Engine initialized successfully in Test Mode.")
    except Exception as e:
        print(f"   [ERROR] ERROR: Engine initialization failed: {e}")
        return False

    print("\n" + "=" * 60)
    print("  DIAGNOSTICS COMPLETE - SYSTEM READY")
    print("=" * 60)
    return True

if __name__ == "__main__":
    success = run_diagnostics()
    sys.exit(0 if success else 1)
