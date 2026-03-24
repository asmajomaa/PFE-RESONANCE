"""
tests/test_engine.py

Unit tests for ResonanceEngine (Main Orchestrator).
Tests high-level API and component integration.
"""

import sys
from pathlib import Path
sys.path.append(str(Path(__file__).parent.parent))

import unittest
import tempfile

from core.engine import ResonanceEngine


class TestResonanceEngine(unittest.TestCase):
    """Test ResonanceEngine functionality."""
    
    @classmethod
    def setUpClass(cls):
        """Set up engine once for all tests."""
        print("\n" + "="*70)
        print("  TESTING RESONANCE ENGINE")
        print("="*70)
        cls.engine = ResonanceEngine()
    
    def test_01_engine_initialization(self):
        """Test engine initializes all components."""
        print("\nTest 1: Engine Initialization")
        
        self.assertIsNotNone(self.engine.encoder)
        self.assertIsNotNone(self.engine.graph)
        self.assertIsNotNone(self.engine.tuner)
        
        print(f"  [OK] Engine initialized")
        print(f"    Encoder: Ready")
        print(f"    Graph: Ready")
        print(f"    Tuner: Ready")
    
    def test_02_ingest_text(self):
        """Test ingesting text material."""
        print("\nTest 2: Text Ingestion")
        
        text = """
        Graph algorithms are fundamental in computer science.
        BFS explores vertices level by level using a queue.
        """
        
        node_id = self.engine.ingest_text(text, {
            'title': 'Test Chapter',
            'type': 'chapter',
            'subject': 'Algorithms'
        })
        
        self.assertIsInstance(node_id, int)
        self.assertGreaterEqual(node_id, 0)
        
        # Verify node exists
        material = self.engine.get_material(node_id)
        self.assertEqual(material['metadata']['title'], 'Test Chapter')
        
        print(f"  [OK] Text ingested (Node ID: {node_id})")
    
    def test_03_ingest_batch(self):
        """Test batch ingestion."""
        print("\nTest 3: Batch Ingestion")
        
        materials = [
            {
                'text': 'BFS algorithm uses a queue.',
                'metadata': {'title': 'BFS', 'type': 'chapter'}
            },
            {
                'text': 'DFS algorithm uses a stack.',
                'metadata': {'title': 'DFS', 'type': 'chapter'}
            },
            {
                'text': 'Implement BFS in Python.',
                'metadata': {'title': 'TP BFS', 'type': 'tp'}
            }
        ]
        
        node_ids = self.engine.ingest_batch(materials)
        
        self.assertEqual(len(node_ids), 3)
        self.assertTrue(all(isinstance(nid, int) for nid in node_ids))
        
        print(f"  [OK] Batch ingested: {len(node_ids)} materials")
    
    def test_04_query_materials(self):
        """Test querying for resonant materials."""
        print("\nTest 4: Material Query")
        
        # Query for graph-related materials
        results = self.engine.query(
            "breadth first search algorithm",
            top_k=3,
            threshold=0.3
        )
        
        self.assertIsInstance(results, list)
        
        if results:
            result = results[0]
            self.assertIn('node_id', result)
            self.assertIn('metadata', result)
            self.assertIn('resonance_strength', result)
            self.assertIn('resonance_type', result)
        
        print(f"  [OK] Query executed")
        print(f"    Results: {len(results)} materials")
        if results:
            print(f"    Top result: {results[0]['metadata']['title']}")
            print(f"    Strength: {results[0]['resonance_strength']:.3f}")
    
    def test_05_find_materials_by_metadata(self):
        """Test finding materials by metadata."""
        print("\nTest 5: Metadata Search")
        
        # Find all chapters
        chapters = self.engine.find_materials(type='chapter')
        
        self.assertIsInstance(chapters, list)
        
        if chapters:
            self.assertEqual(chapters[0]['metadata']['type'], 'chapter')
        
        print(f"  [OK] Metadata search completed")
        print(f"    Chapters found: {len(chapters)}")
    
    def test_06_generate_summary(self):
        """Test summary generation via engine."""
        print("\nTest 6: Summary Generation")
        
        # Get a node ID
        materials = self.engine.find_materials(type='chapter')
        if not materials:
            self.skipTest("No chapters available")
        
        node_id = materials[0]['metadata'].get('node_id')
        if node_id is None:
            # Extract from graph
            node_id = list(self.engine.graph.graph.nodes())[0]
        
        # Generate summary
        summary = self.engine.generate_summary(node_id, num_sentences=3)
        
        self.assertIn('summary', summary)
        self.assertIsInstance(summary['summary'], str)
        
        print(f"  [OK] Summary generated")
        print(f"    Length: {len(summary['summary'])} chars")
    
    def test_07_generate_quiz(self):
        """Test quiz generation via engine."""
        print("\nTest 7: Quiz Generation")
        
        # Get a node ID
        node_id = list(self.engine.graph.graph.nodes())[0]
        
        # Generate quiz
        quiz = self.engine.generate_quiz(node_id, num_questions=3)
        
        self.assertIn('material_title', quiz)
        self.assertIn('questions', quiz)
        self.assertIn('num_questions', quiz)
        
        print(f"  [OK] Quiz generated")
        print(f"    Material: {quiz['material_title']}")
        print(f"    Questions: {quiz['num_questions']}")
    
    def test_08_generate_exercises(self):
        """Test exercise recommendations via engine."""
        print("\nTest 8: Exercise Recommendations")
        
        node_id = list(self.engine.graph.graph.nodes())[0]
        
        exercises = self.engine.generate_exercises(node_id, num_exercises=2)
        
        self.assertIsInstance(exercises, list)
        
        print(f"  [OK] Exercises generated")
        print(f"    Count: {len(exercises)}")
    
    def test_09_generate_learning_roadmap(self):
        """Test learning roadmap generation."""
        print("\nTest 9: Learning Roadmap")
        
        node_ids = list(self.engine.graph.graph.nodes())
        if len(node_ids) < 2:
            self.skipTest("Need at least 2 nodes")
        
        roadmap = self.engine.generate_learning_roadmap(
            start_node_id=node_ids[0],
            max_steps=3
        )
        
        self.assertIn('steps', roadmap)
        self.assertIn('total_steps', roadmap)
        
        print(f"  [OK] Roadmap generated")
        print(f"    Steps: {roadmap['total_steps']}")
    
    def test_10_analyze_student(self):
        """Test student analysis."""
        print("\nTest 10: Student Analysis")
        
        node_id = list(self.engine.graph.graph.nodes())[0]
        
        # Simulate quiz results
        quiz_results = [
            {'node_id': node_id, 'score': 0.55}
        ]
        
        analysis = self.engine.analyze_student(quiz_results)
        
        self.assertIn('average_score', analysis)
        self.assertIn('recommendations', analysis)
        
        print(f"  [OK] Student analyzed")
        print(f"    Avg score: {analysis['average_score']:.2f}")
    
    def test_11_generate_teacher_insights(self):
        """Test teacher insights generation."""
        print("\nTest 11: Teacher Insights")
        
        node_id = list(self.engine.graph.graph.nodes())[0]
        
        # Simulate class results
        all_results = [
            {'node_id': node_id, 'score': 0.6 + (i * 0.05)}
            for i in range(5)
        ]
        
        insights = self.engine.generate_teacher_insights(all_results)
        
        self.assertIn('total_quizzes', insights)
        self.assertIn('overall_pass_rate', insights)
        
        print(f"  [OK] Insights generated")
        print(f"    Pass rate: {insights['overall_pass_rate']:.1%}")
    
    def test_12_get_graph_statistics(self):
        """Test graph statistics retrieval."""
        print("\nTest 12: Graph Statistics")
        
        stats = self.engine.get_graph_statistics()
        
        self.assertIn('num_nodes', stats)
        self.assertIn('num_edges', stats)
        
        print(f"  [OK] Statistics retrieved")
        print(f"    Nodes: {stats['num_nodes']}")
        print(f"    Edges: {stats['num_edges']}")
    
    def test_13_get_central_materials(self):
        """Test finding central materials."""
        print("\nTest 13: Central Materials")
        
        central = self.engine.get_central_materials(top_k=3)
        
        self.assertIsInstance(central, list)
        
        if central:
            mat = central[0]
            self.assertIn('node_id', mat)
            self.assertIn('metadata', mat)
            self.assertIn('centrality_score', mat)
        
        print(f"  [OK] Central materials found: {len(central)}")
    
    def test_14_get_status(self):
        """Test engine status retrieval."""
        print("\nTest 14: Engine Status")
        
        status = self.engine.get_status()
        
        self.assertIn('status', status)
        self.assertIn('components', status)
        self.assertIn('configuration', status)
        self.assertIn('statistics', status)
        
        self.assertEqual(status['status'], 'running')
        self.assertEqual(status['components']['encoder'], 'ready')
        
        print(f"  [OK] Status retrieved")
        print(f"    Status: {status['status']}")
        print(f"    Materials: {status['statistics']['num_nodes']}")
    
    def test_15_save_and_load(self):
        """Test engine persistence."""
        print("\nTest 15: Engine Persistence")
        
        # Create temp directory
        with tempfile.TemporaryDirectory() as tmpdir:
            # Save engine
            self.engine.save(tmpdir)
            
            original_nodes = self.engine.graph.graph.number_of_nodes()
            
            # Create new engine and load
            new_engine = ResonanceEngine()
            new_engine.load(tmpdir)
            
            # Compare
            self.assertEqual(
                new_engine.graph.graph.number_of_nodes(),
                original_nodes
            )
        
        print(f"  [OK] Engine saved and loaded")
        print(f"    Nodes preserved: {original_nodes}")
    
    def test_16_reset_engine(self):
        """Test engine reset."""
        print("\nTest 16: Engine Reset")
        
        nodes_before = self.engine.graph.graph.number_of_nodes()
        
        # Reset
        self.engine.reset()
        
        nodes_after = self.engine.graph.graph.number_of_nodes()
        
        self.assertEqual(nodes_after, 0)
        
        print(f"  [OK] Engine reset")
        print(f"    Nodes before: {nodes_before}")
        print(f"    Nodes after: {nodes_after}")


def run_tests():
    """Run all engine tests."""
    suite = unittest.TestLoader().loadTestsFromTestCase(TestResonanceEngine)
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    
    print("\n" + "="*70)
    if result.wasSuccessful():
        print("  [PASS] ALL ENGINE TESTS PASSED")
    else:
        print("  [FAIL] SOME TESTS FAILED")
    print("="*70)
    
    return result.wasSuccessful()


if __name__ == '__main__':
    run_tests()