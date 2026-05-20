import os
import sys
import unittest
import tempfile
import hashlib
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch
import numpy as np
import torch

# Ensure project root is on Python path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from resoencoder.tasks.ingest_task import ingest_document
from resoencoder.core.encoder import ResonanceEncoder, NodeSignature, DocumentInput
from resoencoder.core.neo4j_adapter import Neo4jAdapter

class TestIngestionStitching(unittest.TestCase):
    def setUp(self):
        # Create a sample multi-paragraph document
        self.temp_dir = tempfile.TemporaryDirectory()
        self.test_file = Path(self.temp_dir.name) / "test_course.txt"
        
        self.paragraphs = [
            "This is chunk number one fundamental concept. " * 80,
            "This is chunk number two procedural execution. " * 80,
            "This is chunk number three analytical strategy. " * 80,
            "This is chunk number four applicative postgres. " * 80,
            "This is chunk number five creative consensus. " * 80
        ]
        
        with open(self.test_file, "w", encoding="utf-8") as f:
            f.write("\n\n".join(self.paragraphs))
            
        self.tenant_id = "tenant-123"
        self.course_id = "course-456"
        self.taxonomy = "database_systems"

    def tearDown(self):
        self.temp_dir.cleanup()

    @patch("resoencoder.tasks.ingest_task.Neo4jAdapter")
    @patch("resoencoder.tasks.ingest_task.create_client")
    def test_optimized_ingestion_pipeline(self, mock_create_client, mock_neo4j_adapter_cls):
        # Disable Supabase Client
        mock_create_client.return_value = None
        
        # Setup mock adapter instance
        mock_adapter = MagicMock()
        mock_neo4j_adapter_cls.return_value = mock_adapter
        
        # Setup async mock methods
        mock_adapter.connect = AsyncMock()
        mock_adapter.create_indexes = AsyncMock()
        mock_adapter.close = AsyncMock()
        mock_adapter.upsert_concept_node = AsyncMock(return_value="node_id")
        mock_adapter.get_concept_node = AsyncMock() # We expect 0 calls to this!
        mock_adapter.batch_create_edges = AsyncMock(return_value=0)
        
        # Mock tenant graph summary
        mock_adapter.get_tenant_graph_summary = AsyncMock(return_value={
            "node_count": len(self.paragraphs),
            "edge_count": 4,
            "taxonomies": ["database_systems"]
        })
        
        # Setup projector inside the test to generate the correct projection
        from resoencoder.tasks.ingest_task import load_projector
        device = "cuda" if torch.cuda.is_available() else "cpu"
        test_projector = load_projector(device)

        async def dynamic_semantic_search(query_vector, tenant_id, top_k=200, vector_index="semantic_vector_idx"):
            proj_v = test_projector.project_batch([query_vector], device=device)[0]
            return [
                {
                    "node_id": "cand-999",
                    "text": "Similar database indexing concept",
                    "label": "analytical",
                    "taxonomy": "database_systems",
                    "semantic_vector": query_vector,
                    "projected_vector": proj_v,
                    "score": 0.95
                }
            ]

        mock_adapter.semantic_search = AsyncMock(side_effect=dynamic_semantic_search)
        
        # ── Run the Ingestion Task ──
        result = ingest_document(
            self=MagicMock(),  # task self mock
            file_path_str=str(self.test_file),
            tenant_id=self.tenant_id,
            course_id=self.course_id,
            taxonomy=self.taxonomy
        )
        
        # Assert basic success
        self.assertTrue(result["success"])
        self.assertEqual(result["processed_chunks"], len(self.paragraphs))
        
        # ─ Assert Database Call Count Optimization ─
        # 1. We expect upsert_concept_node to be called exactly once per chunk (N times)
        self.assertEqual(mock_adapter.upsert_concept_node.call_count, len(self.paragraphs))
        
        # 2. We expect semantic_search to be called exactly once per chunk (N times)
        self.assertEqual(mock_adapter.semantic_search.call_count, len(self.paragraphs))
        
        # 3. CRITICAL OPTIMIZATION: get_concept_node must NOT be called at all!
        # Because we extract the semantic and projected vectors directly from semantic_search results.
        self.assertEqual(mock_adapter.get_concept_node.call_count, 0)
        
        # 4. We expect batch_create_edges to be called once
        self.assertEqual(mock_adapter.batch_create_edges.call_count, 1)
        
        # Verify the edges created
        # Retrieve the edges arguments from mock calls
        call_args = mock_adapter.batch_create_edges.call_args[0]
        edges_to_create = call_args[0]
        tenant_arg = call_args[1]
        
        self.assertEqual(tenant_arg, self.tenant_id)
        self.assertTrue(len(edges_to_create) > 0)
        
        # Print edge sample to verify calculations
        print("\nStitched Edges:")
        for src, tgt, w in edges_to_create:
            print(f"  Edge: {src} -> {tgt} (weight={w:.4f})")
            self.assertTrue(w >= 0.55)
            self.assertTrue(w <= 1.0)
            
        print("\nAll database call count assertions passed successfully!")
        print(f"  - get_concept_node calls: {mock_adapter.get_concept_node.call_count} (Goal: 0)")
        print(f"  - upsert_concept_node calls: {mock_adapter.upsert_concept_node.call_count}")
        print(f"  - semantic_search calls: {mock_adapter.semantic_search.call_count}")
        print(f"  - batch_create_edges calls: {mock_adapter.batch_create_edges.call_count}")

if __name__ == "__main__":
    unittest.main()
