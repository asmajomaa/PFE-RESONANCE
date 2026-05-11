import lancedb
import pandas as pd
import numpy as np
import os
from typing import List, Dict, Any, Optional
from pathlib import Path

class ResonanceStorage:
    """Hardened binary storage for Resonance Engine v4.1 using LanceDB."""
    
    def __init__(self, db_path: str = ".resonance_vectors"):
        self.db_path = db_path
        self.db = lancedb.connect(db_path)
        self.table_name = "pedagogical_nodes"
        self._initialize_table()

    def _initialize_table(self):
        """Create table if not exists with correct schema."""
        if self.table_name not in self.db.table_names():
            # Schema definition via dummy data
            dummy_data = pd.DataFrame({
                "vector": [np.zeros(384, dtype=np.float32)],
                "id": ["dummy"],
                "text": ["dummy"],
                "primary_concept": ["dummy"],
                "difficulty": [0.0],
                "confidence": [0.0],
                "metadata": ["{}"]
            })
            self.db.create_table(self.table_name, data=dummy_data)
        self.table = self.db.open_table(self.table_name)

    def add_nodes(self, nodes: List[Dict[str, Any]]):
        """Add nodes to the binary store."""
        df_data = []
        for node in nodes:
            df_data.append({
                "vector": np.array(node["embedding"], dtype=np.float32),
                "id": node["id"],
                "text": node.get("text", ""),
                "primary_concept": node["primary_concept"],
                "difficulty": node["difficulty"],
                "confidence": node["confidence"],
                "metadata": str(node["metadata"])
            })
        
        self.table.add(pd.DataFrame(df_data))

    def search(self, query_vector: np.ndarray, top_k: int = 5):
        """Semantic search using LanceDB."""
        return self.table.search(query_vector).limit(top_k).to_list()

    def get_all_ids(self) -> List[str]:
        """Retrieve all node IDs."""
        return self.table.to_pandas()["id"].tolist()

# Singleton instance
storage = ResonanceStorage()
