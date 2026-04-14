import os
from typing import List, Dict, Any, Optional
from supabase import create_client, Client
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

class SupabaseDB:
    """
    Utility class for handling direct Supabase PostgreSQL and Vector operations.
    Supports switching between production and test tables.
    """
    def __init__(self, use_test_tables: bool = False):
        url = os.getenv("SUPABASE_URL")
        key = os.getenv("SUPABASE_ANON_KEY")
        if not url or not key:
            # Fallback for localized testing if .env isn't loaded properly
            print("Warning: SUPABASE_URL or SUPABASE_ANON_KEY not found in environment.")
            
        self.client: Client = create_client(url, key) if url and key else None
        
        # Configure table names
        prefix = "test_" if use_test_tables else ""
        self.nodes_table = f"{prefix}nodes"
        self.edges_table = f"{prefix}edges"
        self.progress_table = f"{prefix}student_progress"
        self.match_rpc = f"match_{prefix}nodes" if use_test_tables else "match_nodes"

    def upsert_node(self, node_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Upsert a node into the configured nodes table.
        """
        if not self.client: return {}
        try:
            response = self.client.table(self.nodes_table).upsert(node_data).execute()
            return response.data[0] if response.data else {}
        except Exception as e:
            print(f"Error upserting node to {self.nodes_table}: {e}")
            return {}

    def upsert_edge(self, edge_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Upsert an edge into the configured edges table.
        """
        if not self.client: return {}
        try:
            response = self.client.table(self.edges_table).upsert(edge_data).execute()
            return response.data[0] if response.data else {}
        except Exception as e:
            print(f"Error upserting edge to {self.edges_table}: {e}")
            return {}

    def search_nodes(self, query_embedding: List[float], match_threshold: float = 0.5, match_count: int = 5, metadata_filter: Dict[str, Any] = None) -> List[Dict[str, Any]]:
        """
        Search for nodes using vector similarity (match_nodes or match_test_nodes RPC).
        """
        if not self.client: return []
        params = {
            "query_embedding": query_embedding,
            "match_threshold": match_threshold,
            "match_count": match_count,
        }
        if metadata_filter:
            # Note: The RPC match_nodes needs to be updated to support metadata_filter if not already
            params["metadata_filter"] = metadata_filter

        try:
            response = self.client.rpc(self.match_rpc, params).execute()
            return response.data
        except Exception as e:
            print(f"Error searching nodes via {self.match_rpc}: {e}")
            return []

    def get_all_nodes(self) -> List[Dict[str, Any]]:
        if not self.client: return []
        try:
            response = self.client.table(self.nodes_table).select("*").execute()
            return response.data
        except Exception as e:
            print(f"Error fetching from {self.nodes_table}: {e}")
            return []

    def get_all_edges(self) -> List[Dict[str, Any]]:
        if not self.client: return []
        try:
            response = self.client.table(self.edges_table).select("*").execute()
            return response.data
        except Exception as e:
            print(f"Error fetching from {self.edges_table}: {e}")
            return []

    def get_user_progress(self, user_id: str) -> List[Dict[str, Any]]:
        if not self.client: return []
        try:
            # Note: Join uses the actual table name
            join_str = f"*, {self.nodes_table}(*)"
            response = self.client.table(self.progress_table).select(join_str).eq("student_id", user_id).execute()
            return response.data
        except Exception as e:
            print(f"Error fetching progress from {self.progress_table}: {e}")
            return []
