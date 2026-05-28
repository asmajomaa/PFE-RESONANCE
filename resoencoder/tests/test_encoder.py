"""
tests/test_encoder.py

Unit tests for ResonanceEncoder — updated for v2 API:
  - 768d Nomic embeddings
  - NodeSignature dataclass (embedding is List[float], not np.ndarray)
  - encode_text(text) → dict via NodeSignature.to_dict()
  - No text_processor / save_signature / load_signature on new encoder
"""

import sys
from pathlib import Path
sys.path.append(str(Path(__file__).parent.parent))

import unittest
import numpy as np

from core.encoder import ResonanceEncoder


class TestResonanceEncoder(unittest.TestCase):
    """Test ResonanceEncoder functionality — v2 API (768d Nomic)."""

    @classmethod
    def setUpClass(cls):
        print("\n" + "="*70)
        print("  TESTING RESONANCE ENCODER  (v2 / 768d Nomic API)")
        print("="*70)
        cls.encoder = ResonanceEncoder()

    # ------------------------------------------------------------------
    def test_01_encoder_initialization(self):
        """Encoder initialises correctly with expected components."""
        print("\nTest 1: Encoder Initialization")

        self.assertIsNotNone(self.encoder)
        self.assertIsNotNone(self.encoder.resonance_calculator)

        # v2 encoder uses 768d Nomic; embedding_dim is the live model dim
        dim = self.encoder.embedding_dim
        self.assertIn(dim, (768, 384, 256),
                      f"Unexpected embedding_dim {dim}")
        print(f"  [OK] Encoder ready | device={self.encoder.cfg.device} | dim={dim}")

    # ------------------------------------------------------------------
    def test_02_encode_text(self):
        """encode_text returns a valid dict with correct field types."""
        print("\nTest 2: Text Encoding")

        test_text = "Graph algorithms are fundamental in computer science."
        sig = self.encoder.encode_text(test_text)

        # encode_text returns NodeSignature.to_dict() → plain dict
        self.assertIsInstance(sig, dict)
        self.assertIn('embedding', sig)
        self.assertIn('frequency_profile', sig)
        self.assertIn('primary_concept', sig)
        self.assertIn('confidence', sig)

        # embedding is List[float] in v2 (not np.ndarray)
        emb = sig['embedding']
        self.assertIsInstance(emb, list)
        self.assertGreater(len(emb), 0)

        # Convert to numpy and verify shape
        emb_np = np.array(emb)
        self.assertEqual(emb_np.ndim, 1)
        self.assertEqual(emb_np.shape[0], self.encoder.embedding_dim)

        freq = np.array(sig['frequency_profile'])
        self.assertEqual(freq.shape[0], 64)

        print(f"  [OK] Text encoded | emb dim={emb_np.shape[0]} | band={sig.get('primary_concept')}")

    # ------------------------------------------------------------------
    def test_03_encode_with_sentences(self):
        """encode_with_sentences returns sentence-level breakdown."""
        print("\nTest 3: Sentence-Level Encoding")

        test_text = (
            "Graph algorithms are important. "
            "BFS explores vertices level by level. "
            "It uses a queue data structure."
        )
        sig = self.encoder.encode_with_sentences(test_text)

        self.assertIn('sentences', sig)
        self.assertIn('sentence_embeddings', sig)
        self.assertIn('sentence_centrality', sig)

        sentences  = sig['sentences']
        embeddings = sig['sentence_embeddings']
        centrality = sig['sentence_centrality']

        self.assertGreater(len(sentences), 0)
        self.assertEqual(len(sentences), len(embeddings))
        self.assertEqual(len(sentences), len(centrality))

        print(f"  [OK] Encoded {len(sentences)} sentences")

    # ------------------------------------------------------------------
    def test_04_calculate_resonance(self):
        """Resonance calculation returns a valid score dict."""
        print("\nTest 4: Resonance Calculation")

        sig1 = self.encoder.encode_text("Breadth-First Search is a graph traversal algorithm.")
        sig2 = self.encoder.encode_text("BFS explores vertices using a queue data structure.")

        res = self.encoder.calculate_resonance(sig1, sig2)

        self.assertIn('strength', res)
        self.assertIn('semantic_score', res)
        self.assertIn('frequency_score', res)

        self.assertGreaterEqual(res['strength'], 0.0)
        self.assertLessEqual(res['strength'], 1.0)

        print(f"  [OK] Resonance: strength={res['strength']:.3f} | "
              f"semantic={res['semantic_score']:.3f} | freq={res['frequency_score']:.3f}")

    # ------------------------------------------------------------------
    def test_05_resonance_related_vs_unrelated(self):
        """Related texts should score higher than unrelated ones."""
        print("\nTest 5: Related vs Unrelated Resonance")

        sig1 = self.encoder.encode_text("Graph algorithms use BFS and DFS for traversal.")
        sig2 = self.encoder.encode_text("Breadth-First Search explores graphs level by level.")
        sig3 = self.encoder.encode_text("The weather is sunny and warm today.")

        related   = self.encoder.calculate_resonance(sig1, sig2)
        unrelated = self.encoder.calculate_resonance(sig1, sig3)

        print(f"  Related resonance  : {related['strength']:.3f}")
        print(f"  Unrelated resonance: {unrelated['strength']:.3f}")

        self.assertGreater(related['strength'], 0.1)
        self.assertGreater(unrelated['strength'], 0.0)
        # Related should be strictly higher
        self.assertGreater(related['strength'], unrelated['strength'],
                           "Expected related text to have higher resonance")

        print("  [OK] Discrimination confirmed")

    # ------------------------------------------------------------------
    def test_06_find_resonant_items(self):
        """find_resonant_items returns sorted results above threshold."""
        print("\nTest 6: Finding Resonant Items")

        candidate_texts = [
            "BFS finds shortest paths in unweighted graphs",
            "Dijkstra's algorithm computes shortest paths with weights",
            "Trees are acyclic connected graphs",
            "The sky is blue and clouds are white",
        ]
        candidates  = [self.encoder.encode_text(t) for t in candidate_texts]
        query_sig   = self.encoder.encode_text("shortest path algorithm in graphs")

        results = self.encoder.find_resonant_items(
            query_sig, candidates, top_k=3, threshold=0.3
        )

        self.assertGreater(len(results), 0, "Should find at least one resonant item")

        # Results should be sorted descending by strength
        strengths = [r[1]['strength'] for r in results]
        self.assertEqual(strengths, sorted(strengths, reverse=True),
                         "Results should be sorted by descending strength")

        print(f"  [OK] Found {len(results)} resonant items")
        for idx, (cand_idx, res) in enumerate(results, 1):
            print(f"    {idx}. Candidate {cand_idx}: {res['strength']:.3f}")

    # ------------------------------------------------------------------
    def test_07_generate_summary(self):
        """generate_summary returns a non-empty extractive string."""
        print("\nTest 7: Summary Generation")

        text = (
            "Introduction to Graph Algorithms. "
            "Graphs are data structures with vertices and edges. "
            "BFS explores vertices level by level. "
            "It uses a queue for the frontier. "
            "BFS finds shortest paths in unweighted graphs. "
            "DFS explores depth-first using recursion or a stack."
        )
        sig     = self.encoder.encode_with_sentences(text)
        summary = self.encoder.generate_summary(sig, num_sentences=3)

        self.assertIsInstance(summary, str)
        self.assertGreater(len(summary), 0)
        self.assertLess(len(summary), len(text))

        print(f"  [OK] Summary ({len(summary)} chars): {summary[:80]}...")

    # ------------------------------------------------------------------
    def test_08_embedding_is_normalized(self):
        """Embeddings should be L2-normalised (unit length)."""
        print("\nTest 8: Embedding Normalisation")

        sig = self.encoder.encode_text("Normalisation test sentence.")
        emb = np.array(sig['embedding'], dtype=np.float32)
        norm = float(np.linalg.norm(emb))

        # Nomic with normalize_embeddings=True → norm ≈ 1.0
        self.assertAlmostEqual(norm, 1.0, delta=0.05,
                               msg=f"Embedding L2-norm should be ~1.0, got {norm:.4f}")
        print(f"  [OK] L2-norm = {norm:.4f}")


# ─────────────────────────────────────────────────────────────────────
def run_tests():
    suite  = unittest.TestLoader().loadTestsFromTestCase(TestResonanceEncoder)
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