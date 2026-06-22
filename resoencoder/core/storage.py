import lancedb
import pandas as pd
import numpy as np
import os
from typing import List, Dict, Any, Optional
from pathlib import Path

class ResonanceStorage:
    """Hardened binary storage for Resonance Engine v4.1 using LanceDB."""
    
    def __init__(self, db_path: str = ".resonance_vectors", dim: int = 768):
        self.db_path = db_path
        self.dim = dim
        self.db = lancedb.connect(db_path)
        self.table_name = "pedagogical_nodes"
        self._initialize_table()

    def _initialize_table(self):
        """Create table if not exists with correct schema, healing dimension
        mismatches AND corrupt/unopenable tables (drop + recreate)."""
        if self.table_name in self.db.table_names():
            # Verify the table opens and matches our model dimension. If it can't
            # be opened (corrupt/dangling) or the dim differs, drop and rebuild —
            # otherwise the later open_table() would crash server startup.
            try:
                table = self.db.open_table(self.table_name)
                vector_field = table.schema.field("vector")
                if hasattr(vector_field.type, "list_size"):
                    existing_dim = vector_field.type.list_size
                    if existing_dim != self.dim:
                        print(f"⚠️ ResonanceStorage: Dimension mismatch in {self.table_name} (DB: {existing_dim}d, Model: {self.dim}d). Rebuilding...")
                        self.db.drop_table(self.table_name)
            except Exception as e:
                print(f"⚠️ ResonanceStorage: Table '{self.table_name}' unopenable ({e}); rebuilding.")
                try:
                    self.db.drop_table(self.table_name)
                except Exception:
                    # Catalog entry is dangling — remove the stray table directory.
                    import shutil
                    shutil.rmtree(os.path.join(self.db_path, f"{self.table_name}.lance"), ignore_errors=True)

        if self.table_name not in self.db.table_names():
            # Schema definition via dummy data matching our active model dimension
            dummy_data = pd.DataFrame({
                "vector": [np.zeros(self.dim, dtype=np.float32)],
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
