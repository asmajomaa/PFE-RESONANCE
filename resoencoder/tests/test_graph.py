"""
tests/test_graph.py

Unit tests for ResonanceGraph.
Tests graph operations, node management, and pattern discovery.
"""

import sys
from pathlib import Path
sys.path.append(str(Path(__file__).parent.parent))

import unittest
import numpy as np

from core.graph import ResonanceGraph
from core.resonance_calculator import ResonanceCalculatorV2 as ResonanceCalculator


class TestResonanceGraph(unittest.TestCase):
    """Test ResonanceGraph functionality."""
    
    @classmethod
    def setUpClass(cls):
        """Set up for all tests."""
        print("\n" + "="*70)
        print("  TESTING RESONANCE GRAPH")
        print("="*70)
        cls.calculator = ResonanceCalculator()
    
    def setUp(self):
        """Create fresh graph for each test."""
        self.graph = ResonanceGraph(threshold=0.6)
    
    def _create_dummy_signature(self, seed=None):
        """Create a dummy signature for testing (matches current NodeSignature schema)."""
        import uuid
        if seed is not None:
            np.random.seed(seed)

        return {
            'id': str(uuid.uuid4())[:16],           # always unique, regardless of seed
            'embedding': np.random.randn(768).tolist(),
            'primary_concept': f'concept_{seed or 0}',
            'difficulty': float(np.random.rand()),
            'confidence': float(np.random.rand()),
            'frequency_profile': np.random.rand(5).tolist(),
            'concept_distribution': {'fundamental': 0.5, 'procedural': 0.5},
            'projected_embedding': None,
            'metadata': {'title': f'Test Material {seed or ""}', 'type': 'chapter'},
        }
    
    def test_01_graph_initialization(self):
        """Test graph initializes correctly."""
        print("\nTest 1: Graph Initialization")
        
        self.assertIsNotNone(self.graph)
        self.assertEqual(self.graph.threshold, 0.6)
        self.assertTrue(self.graph.directed)
        self.assertEqual(self.graph.graph.number_of_nodes(), 0)
        
        print(f"  [OK] Graph initialized")
        print(f"    Threshold: {self.graph.threshold}")
        print(f"    Directed: {self.graph.directed}")
    
    def test_02_add_single_node(self):
        """Test adding a single node."""
        print("\nTest 2: Adding Single Node")
        
        signature = self._create_dummy_signature(seed=1)
        node_id = self.graph.add_node(signature, self.calculator, auto_connect=False)
        
        self.assertEqual(node_id, 0)
        self.assertEqual(self.graph.graph.number_of_nodes(), 1)
        self.assertEqual(self.graph.graph.number_of_edges(), 0)
        
        # Check node data
        node_data = self.graph.get_node(node_id)
        self.assertIn('embedding', node_data)
        self.assertIn('metadata', node_data)
        
        print(f"  [OK] Node added (ID: {node_id})")
        print(f"    Nodes: {self.graph.graph.number_of_nodes()}")
    
    def test_03_add_multiple_nodes_with_autoconnect(self):
        """Test adding multiple nodes with auto-connection."""
        print("\nTest 3: Auto-Connection")
        
        # Add first node
        sig1 = self._create_dummy_signature(seed=1)
        id1 = self.graph.add_node(sig1, self.calculator)
        
        # Add similar node (should connect)
        sig2 = self._create_dummy_signature(seed=1)  # Same seed = similar
        sig2['embedding'] = (np.array(sig1['embedding']) + np.random.randn(768) * 0.5).tolist()
        id2 = self.graph.add_node(sig2, self.calculator)
        
        # Add dissimilar node (may not connect)
        sig3 = self._create_dummy_signature(seed=999)
        id3 = self.graph.add_node(sig3, self.calculator)
        
        self.assertEqual(self.graph.graph.number_of_nodes(), 3)
        
        print(f"  [OK] Added {self.graph.graph.number_of_nodes()} nodes")
        print(f"    Edges created: {self.graph.graph.number_of_edges()}")
    
    def test_04_get_resonant_nodes(self):
        """Test finding resonant nodes."""
        print("\nTest 4: Finding Resonant Nodes")
        
        # Create and add nodes
        for i in range(5):
            sig = self._create_dummy_signature(seed=i)
            self.graph.add_node(sig, self.calculator)
        
        # Get resonant nodes for node 0
        resonant = self.graph.get_resonant_nodes(0, min_strength=0.0, top_k=3)
        
        self.assertIsInstance(resonant, list)
        
        # Check structure
        if resonant:
            for node_id, strength in resonant:
                self.assertIsInstance(node_id, int)
                self.assertIsInstance(strength, float)
                self.assertGreaterEqual(strength, 0.0)
                self.assertLessEqual(strength, 1.0)
        
        print(f"  [OK] Found {len(resonant)} resonant nodes")
        for node_id, strength in resonant:
            print(f"    Node {node_id}: {strength:.3f}")
    
    def test_05_get_field(self):
        """Test getting field (neighborhood)."""
        print("\nTest 5: Field Retrieval")
        
        # Create connected nodes
        for i in range(5):
            sig = self._create_dummy_signature(seed=i)
            self.graph.add_node(sig, self.calculator)
        
        # Get field around node 0
        field = self.graph.get_field(0, hops=2)
        
        self.assertIsInstance(field, set)
        self.assertIn(0, field)  # Should include center node
        
        print(f"  [OK] Field retrieved")
        print(f"    Center: Node 0")
        print(f"    Field size: {len(field)} nodes")
        print(f"    Nodes in field: {sorted(field)}")
    
    def test_06_get_path(self):
        """Test finding path between nodes."""
        print("\nTest 6: Path Finding")
        
        # Create chain of similar nodes
        prev_sig = self._create_dummy_signature(seed=1)
        id1 = self.graph.add_node(prev_sig, self.calculator)
        
        for i in range(2, 5):
            # Make each node similar to previous
            new_sig = self._create_dummy_signature(seed=i)
            new_sig['embedding'] = (np.array(prev_sig['embedding']) + np.random.randn(768) * 0.2).tolist()
            new_id = self.graph.add_node(new_sig, self.calculator)
            prev_sig = new_sig
        
        # Try to find path
        path = self.graph.get_path(0, 3)
        
        if path:
            self.assertIsInstance(path, list)
            self.assertEqual(path[0], 0)
            self.assertEqual(path[-1], 3)
            print(f"  [OK] Path found: {path}")
        else:
            print(f"  [WARN] No path found (nodes not connected)")
    
    def test_07_query_by_metadata(self):
        """Test querying nodes by metadata."""
        print("\nTest 7: Metadata Query")
        
        # Add nodes with different metadata
        for i in range(3):
            sig = self._create_dummy_signature(seed=i)
            sig['metadata'] = {
                'title': f'Material {i}',
                'type': 'chapter' if i % 2 == 0 else 'tp',
                'subject': 'Data Structures'
            }
            self.graph.add_node(sig, self.calculator)
        
        # Query for chapters
        chapters = self.graph.query_by_metadata(type='chapter')
        self.assertIsInstance(chapters, list)
        
        # Query for subject
        ds_materials = self.graph.query_by_metadata(subject='Data Structures')
        self.assertEqual(len(ds_materials), 3)
        
        print(f"  [OK] Query executed")
        print(f"    Chapters found: {len(chapters)}")
        print(f"    DS materials: {len(ds_materials)}")
    
    def test_08_get_central_nodes(self):
        """Test finding central nodes."""
        print("\nTest 8: Central Nodes")
        
        # Create nodes
        for i in range(5):
            sig = self._create_dummy_signature(seed=i)
            self.graph.add_node(sig, self.calculator)
        
        # Get central nodes
        central = self.graph.get_central_nodes(top_k=3)
        
        self.assertIsInstance(central, list)
        self.assertLessEqual(len(central), 3)
        
        # Check structure
        if central:
            for node_id, centrality in central:
                self.assertIsInstance(node_id, int)
                self.assertIsInstance(centrality, float)
        
        print(f"  [OK] Found {len(central)} central nodes")
        for node_id, centrality in central:
            print(f"    Node {node_id}: centrality={centrality:.3f}")
    
    def test_09_graph_statistics(self):
        """Test graph statistics."""
        print("\nTest 9: Graph Statistics")
        
        # Add nodes
        for i in range(5):
            sig = self._create_dummy_signature(seed=i)
            self.graph.add_node(sig, self.calculator)
        
        stats = self.graph.get_statistics()
        
        self.assertIn('nodes', stats)
        self.assertIn('edges', stats)
        self.assertIn('density', stats)
        self.assertIn('avg_degree', stats)

        self.assertEqual(stats['nodes'], 5)
        
        print(f"  [OK] Statistics generated")
        for key, value in stats.items():
            print(f"    {key}: {value}")
    
    def test_10_graph_persistence(self):
        """Test saving and loading graph."""
        print("\nTest 10: Graph Persistence")
        
        import tempfile
        
        # Add nodes
        for i in range(3):
            sig = self._create_dummy_signature(seed=i)
            self.graph.add_node(sig, self.calculator)
        
        original_nodes = self.graph.graph.number_of_nodes()
        original_edges = self.graph.graph.number_of_edges()

        # Save to a temp directory
        with tempfile.TemporaryDirectory() as save_dir:
            self.graph.save(Path(save_dir))

            # Load into a new graph instance
            new_graph = ResonanceGraph.load(save_dir)

            # Compare
            self.assertEqual(new_graph.graph.number_of_nodes(), original_nodes)
            self.assertEqual(new_graph.graph.number_of_edges(), original_edges)
        
        print(f"  [OK] Graph saved and loaded")
        print(f"    Nodes: {original_nodes}")
        print(f"    Edges: {original_edges}")


def run_tests():
    """Run all graph tests."""
    suite = unittest.TestLoader().loadTestsFromTestCase(TestResonanceGraph)
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    
    print("\n" + "="*70)
    if result.wasSuccessful():
        print("  [PASS] ALL GRAPH TESTS PASSED")
    else:
        print("  [FAIL] SOME TESTS FAILED")
    print("="*70)
    
    return result.wasSuccessful()


if __name__ == '__main__':
    run_tests()