import sys
import os
import argparse
import numpy as np
from pathlib import Path
from dotenv import load_dotenv

# Add parent directory to path to import resoencoder
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from resoencoder.core.engine import ResonanceEngine
from resoencoder.core.supabase_db import SupabaseDB

def migrate():
    load_dotenv()
    
    parser = argparse.ArgumentParser(description="Migrate local Resonance data to Supabase")
    parser.add_argument("--dry-run", action="store_true", help="Show what would be migrated without doing it")
    args = parser.parse_args()

    print("🚀 Starting Resonance Data Migration...")
    
    # 1. Initialize local engine (without Supabase for source)
    print("\n📦 Loading local data sources...")
    local_engine = ResonanceEngine(use_supabase=False)
    
    # 2. Check if local data exists
    num_nodes = local_engine.graph.graph.number_of_nodes()
    num_edges = local_engine.graph.graph.number_of_edges()
    
    if num_nodes == 0:
        print("❌ No local nodes found in graph. Check your .resonance_vectors or graph.pkl path.")
        return

    print(f"✅ Found {num_nodes} nodes and {num_edges} edges locally.")

    # 3. Initialize Supabase (for destination)
    url = os.getenv("SUPABASE_URL")
    key = os.getenv("SUPABASE_ANON_KEY")
    if not url or not key:
        print("❌ Supabase credentials missing from .env")
        return
    
    dest_db = SupabaseDB(url, key)
    
    if args.dry_run:
        print("\n[DRY RUN] Would migrate:")
        print(f"  - {num_nodes} Nodes to 'nodes' table")
        print(f"  - {num_edges} Edges to 'edges' table")
        return

    print("\n📤 Migrating Nodes...")
    # We iterate through the graph nodes and fetch matching records from VectorDB
    for node_id, node_data in local_engine.graph.graph.nodes(data=True):
        # Fetch full record from VectorDB to get embedding and text
        # (Assuming the vector_db search or get method works with str(node_id))
        
        # For migration, we'll construct the record from the node data
        # In a real scenario, we might want to query the LanceDB table directly
        # But we can reconstruct much from the signature
        
        sig = node_data.get('signature', {})
        embedding = sig.get('embedding')
        
        # If embedding is missing in signature, try to get from vector_db
        # This is a bit complex depending on how LanceDB stores it
        # Let's assume we can get it or just migrate the graph structure first
        
        # Actually, let's use the internal _table if it's LanceDB
        if hasattr(local_engine.vector_db, 'table') and local_engine.vector_db.table is not None:
            import lancedb
            # Query LanceDB for this specific ID
            res = local_engine.vector_db.table.search().where(f"id = '{node_id}'").to_pandas()
            if not res.empty:
                row = res.iloc[0]
                embedding = row['vector'].tolist()
                text = row['text']
                metadata = node_data.get('metadata', {})
                
                # Upsert to Supabase
                node_payload = {
                    "id": int(node_id),
                    "content": text,
                    "metadata": metadata,
                    "embedding": embedding,
                    "content_type": node_data.get('type', 'theory'),
                    "resonance_signature": {k: v for k, v in sig.items() if k != 'embedding'}
                }
                dest_db.upsert_node(node_payload)
                print(f"  ✓ Node {node_id} migrated")

    print("\n📤 Migrating Edges...")
    for u, v, data in local_engine.graph.graph.edges(data=True):
        edge_payload = {
            "source_id": int(u),
            "target_id": int(v),
            "weight": float(data.get('strength', 0.5)),
            "resonance_type": str(data.get('resonance_type', 'semantic'))
        }
        dest_db.upsert_edge(edge_payload)
        print(f"  ✓ Edge {u} -> {v} migrated")

    print("\n✨ Migration Complete!")
    print(f"Verify results at: {url}/project/qyhvcwzfjwerqelrqkhj/editor")

if __name__ == "__main__":
    migrate()
