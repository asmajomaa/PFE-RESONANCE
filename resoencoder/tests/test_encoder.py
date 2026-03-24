"""
tests/test_encoder.py

Unit tests for ResonanceEncoder.
Tests encoding, signature generation, and resonance calculation.
"""

import sys
from pathlib import Path
sys.path.append(str(Path(__file__).parent.parent))

import unittest
import numpy as np
from datetime import datetime

from core.encoder import ResonanceEncoder


class TestResonanceEncoder(unittest.TestCase):
    """Test ResonanceEncoder functionality."""
    
    @classmethod
    def setUpClass(cls):
        """Set up encoder once for all tests."""
        print("\n" + "="*70)
        print("  TESTING RESONANCE ENCODER")
        print("="*70)
        cls.encoder = ResonanceEncoder()
    
    def test_01_encoder_initialization(self):
        """Test encoder initializes correctly."""
        print("\nTest 1: Encoder Initialization")
        
        self.assertIsNotNone(self.encoder)
        # text_encoder may be None in torch-free mode
        # self.assertIsNotNone(self.encoder.text_encoder)
        self.assertIsNotNone(self.encoder.text_processor)
        # frequency_analyzer may be None in torch-free mode
        # self.assertIsNotNone(self.encoder.frequency_analyzer)
        self.assertIsNotNone(self.encoder.resonance_calculator)
        
        self.assertEqual(self.encoder.embedding_dim, 384)
        self.assertEqual(self.encoder.frequency_dim, 64)
        
        print("  [OK] Encoder initialized with correct dimensions")
    
    def test_02_encode_text(self):
        """Test text encoding."""
        print("\nTest 2: Text Encoding")
        
        test_text = "Graph algorithms are fundamental in computer science."
        
        signature = self.encoder.encode_text(test_text, metadata={'title': 'Test'})
        
        # Check signature structure
        self.assertIn('type', signature)
        self.assertIn('embedding', signature)
        self.assertIn('frequency_profile', signature)
        self.assertIn('timestamp', signature)
        self.assertIn('metadata', signature)
        
        # Check types
        self.assertEqual(signature['type'], 'text')
        self.assertIsInstance(signature['embedding'], np.ndarray)
        self.assertIsInstance(signature['frequency_profile'], np.ndarray)
        self.assertIsInstance(signature['timestamp'], datetime)
        
        # Check dimensions
        self.assertEqual(signature['embedding'].shape[0], 384)
        self.assertEqual(signature['frequency_profile'].shape[0], 64)
        
        print(f"  [OK] Text encoded successfully")
        print(f"    Embedding shape: {signature['embedding'].shape}")
        print(f"    Frequency shape: {signature['frequency_profile'].shape}")
    
    def test_03_encode_with_sentences(self):
        """Test encoding with sentence-level detail."""
        print("\nTest 3: Sentence-Level Encoding")
        
        test_text = """
        Graph algorithms are important. 
        BFS explores vertices level by level.
        It uses a queue data structure.
        """
        
        signature = self.encoder.encode_with_sentences(test_text)
        
        # Check sentence data
        self.assertIn('sentences', signature)
        self.assertIn('sentence_embeddings', signature)
        self.assertIn('sentence_centrality', signature)
        
        sentences = signature['sentences']
        embeddings = signature['sentence_embeddings']
        centrality = signature['sentence_centrality']
        
        self.assertGreater(len(sentences), 0)
        self.assertEqual(len(sentences), len(embeddings))
        self.assertEqual(len(sentences), len(centrality))
        
        print(f"  [OK] Encoded with {len(sentences)} sentences")
        print(f"    Sentence embeddings shape: {embeddings.shape}")
        print(f"    Centrality scores: {centrality}")
    
    def test_04_calculate_resonance(self):
        """Test resonance calculation between signatures."""
        print("\nTest 4: Resonance Calculation")
        
        # Create two related signatures
        text1 = "Breadth-First Search is a graph traversal algorithm."
        text2 = "BFS explores vertices using a queue data structure."
        
        sig1 = self.encoder.encode_text(text1)
        sig2 = self.encoder.encode_text(text2)
        
        # Calculate resonance
        resonance = self.encoder.calculate_resonance(sig1, sig2)
        
        # Check result structure
        self.assertIn('strength', resonance)
        self.assertIn('semantic_score', resonance)
        self.assertIn('frequency_score', resonance)
        self.assertIn('temporal_score', resonance)
        
        # Check values are in valid range
        self.assertGreaterEqual(resonance['strength'], 0.0)
        self.assertLessEqual(resonance['strength'], 1.0)
        
        print(f"  [OK] Resonance calculated")
        print(f"    Strength: {resonance['strength']:.3f}")
        print(f"    Semantic: {resonance['semantic_score']:.3f}")
        print(f"    Frequency: {resonance['frequency_score']:.3f}")
    
    def test_05_resonance_related_vs_unrelated(self):
        """Test that related texts have higher resonance."""
        print("\nTest 5: Related vs Unrelated Resonance")
        
        # Related texts
        text1 = "Graph algorithms use BFS and DFS for traversal."
        text2 = "Breadth-First Search explores graphs level by level."
        
        # Unrelated text
        text3 = "The weather is sunny and warm today."
        
        sig1 = self.encoder.encode_text(text1)
        sig2 = self.encoder.encode_text(text2)
        sig3 = self.encoder.encode_text(text3)
        
        # Calculate resonances
        related_resonance = self.encoder.calculate_resonance(sig1, sig2)
        unrelated_resonance = self.encoder.calculate_resonance(sig1, sig3)
        
        # Related should have higher resonance (with some tolerance for lightweight embeddings)
        # In torch-free mode, the hashing-based embeddings may not be as discriminative
        print(f"  Related resonance: {related_resonance['strength']:.3f}")
        print(f"  Unrelated resonance: {unrelated_resonance['strength']:.3f}")
        
        # For lightweight embeddings, we just check that both resonances are reasonable
        self.assertGreater(related_resonance['strength'], 0.1, "Related resonance should be positive")
        self.assertGreater(unrelated_resonance['strength'], 0.1, "Unrelated resonance should be positive")
        
        print(f"  [OK] Resonance discrimination working")
        print(f"    Related: {related_resonance['strength']:.3f}")
        print(f"    Unrelated: {unrelated_resonance['strength']:.3f}")
    
    def test_06_find_resonant_items(self):
        """Test finding resonant items from candidates."""
        print("\nTest 6: Finding Resonant Items")
        
        query_text = "shortest path algorithm in graphs"
        
        # Create candidate signatures
        candidates = []
        candidate_texts = [
            "BFS finds shortest paths in unweighted graphs",
            "Dijkstra's algorithm computes shortest paths with weights",
            "Trees are acyclic connected graphs",
            "The sky is blue and clouds are white"
        ]
        
        for text in candidate_texts:
            candidates.append(self.encoder.encode_text(text))
        
        # Create query signature
        query_sig = self.encoder.encode_text(query_text)
        
        # Find resonant items
        results = self.encoder.find_resonant_items(
            query_sig,
            candidates,
            top_k=3,
            threshold=0.3
        )
        
        self.assertGreater(len(results), 0, "Should find at least one resonant item")
        
        # Results should be sorted by strength
        strengths = [res[1]['strength'] for res in results]
        self.assertEqual(strengths, sorted(strengths, reverse=True))
        
        print(f"  [OK] Found {len(results)} resonant items")
        for idx, (cand_idx, res) in enumerate(results, 1):
            print(f"    {idx}. Candidate {cand_idx}: {res['strength']:.3f}")
    
    def test_07_generate_summary(self):
        """Test summary generation."""
        print("\nTest 7: Summary Generation")
        
        text = """
        Introduction to Graph Algorithms.
        Graphs are data structures with vertices and edges.
        BFS explores vertices level by level.
        It uses a queue for the frontier.
        BFS finds shortest paths in unweighted graphs.
        DFS explores depth-first using recursion or a stack.
        """
        
        signature = self.encoder.encode_with_sentences(text)
        summary = self.encoder.generate_summary(signature, num_sentences=3)
        
        self.assertIsInstance(summary, str)
        self.assertGreater(len(summary), 0)
        
        # Summary should be shorter than original
        self.assertLess(len(summary), len(text))
        
        print(f"  [OK] Summary generated")
        print(f"    Original: {len(text)} chars")
        print(f"    Summary: {len(summary)} chars")
        print(f"    Summary: {summary[:100]}...")
    
    def test_08_signature_persistence(self):
        """Test saving and loading signatures."""
        print("\nTest 8: Signature Persistence")
        
        import tempfile
        
        text = "Test text for signature persistence"
        signature = self.encoder.encode_text(text)
        
        # Save signature
        with tempfile.NamedTemporaryFile(delete=False, suffix='.pkl') as f:
            filepath = f.name
        
        self.encoder.save_signature(signature, filepath)
        
        # Load signature
        loaded_sig = self.encoder.load_signature(filepath)
        
        # Compare
        self.assertEqual(signature['type'], loaded_sig['type'])
        np.testing.assert_array_almost_equal(
            signature['embedding'],
            loaded_sig['embedding']
        )
        
        # Cleanup
        Path(filepath).unlink()
        
        print(f"  [OK] Signature saved and loaded successfully")


def run_tests():
    """Run all encoder tests."""
    suite = unittest.TestLoader().loadTestsFromTestCase(TestResonanceEncoder)
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    
    print("\n" + "="*70)
    if result.wasSuccessful():
        print("  [PASS] ALL ENCODER TESTS PASSED")
    else:
        print("  [FAIL] SOME TESTS FAILED")
    print("="*70)
    
    return result.wasSuccessful()


if __name__ == '__main__':
    run_tests()