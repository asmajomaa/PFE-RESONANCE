"""
tests/test_tuner.py

Unit tests for ResonanceTuner.
Tests summary, quiz, exercise generation, and analytics.
"""

import sys
from pathlib import Path
sys.path.append(str(Path(__file__).parent.parent))

import unittest
import numpy as np

from core.encoder import ResonanceEncoder
from core.graph import ResonanceGraph
from core.tuner import ResonanceTuner


class TestResonanceTuner(unittest.TestCase):
    """Test ResonanceTuner functionality."""
    
    @classmethod
    def setUpClass(cls):
        """Set up encoder, graph, and tuner once."""
        print("\n" + "="*70)
        print("  TESTING RESONANCE TUNER")
        print("="*70)
        
        # Initialize components
        cls.encoder = ResonanceEncoder()
        cls.graph = ResonanceGraph(threshold=0.6)
        cls.tuner = ResonanceTuner(cls.encoder, cls.graph)
        
        # Add test materials
        cls._add_test_materials()
    
    @classmethod
    def _add_test_materials(cls):
        """Add test materials to graph."""
        # Chapter on BFS
        chapter_text = """
        Breadth-First Search Algorithm.
        BFS explores vertices level by level.
        It uses a queue data structure.
        BFS finds shortest paths in unweighted graphs.
        The time complexity is O(V + E).
        """
        
        sig1 = cls.encoder.encode_with_sentences(chapter_text, 'theory', {
            'title': 'BFS Chapter',
            'type': 'chapter'
        })
        cls.chapter_id = cls.graph.add_node(sig1, cls.encoder.resonance_calculator)
        
        # TP on BFS
        tp_text = """
        Implement BFS in Python.
        Use a queue for the frontier.
        Track visited vertices.
        """
        
        sig2 = cls.encoder.encode_with_sentences(tp_text, 'exercise', {
            'title': 'BFS TP',
            'type': 'tp'
        })
        cls.tp_id = cls.graph.add_node(sig2, cls.encoder.resonance_calculator)
        
        # TD exercises
        td_text = """
        Practice problems on graph traversal.
        Problem 1: Find shortest path.
        Problem 2: Count connected components.
        """
        
        sig3 = cls.encoder.encode_with_sentences(td_text, 'exercise', {
            'title': 'Graph TD',
            'type': 'td'
        })
        cls.td_id = cls.graph.add_node(sig3, cls.encoder.resonance_calculator)
    
    def test_01_generate_summary(self):
        """Test basic summary generation."""
        print("\nTest 1: Summary Generation")
        
        summary = self.tuner.generate_summary(self.chapter_id, num_sentences=3)
        
        self.assertIsInstance(summary, str)
        self.assertGreater(len(summary), 0)
        
        print(f"  [OK] Summary generated")
        print(f"    Length: {len(summary)} chars")
        print(f"    Preview: {summary[:80]}...")
    
    def test_02_generate_resonance_enhanced_summary(self):
        """Test resonance-enhanced summary."""
        print("\nTest 2: Resonance-Enhanced Summary")
        
        result = self.tuner.generate_resonance_enhanced_summary(
            self.chapter_id,
            num_sentences=2
        )
        
        self.assertIn('summary', result)
        self.assertIn('resonance_context', result)
        self.assertIn('connected_materials', result)
        self.assertIn('node_id', result)
        
        self.assertIsInstance(result['summary'], str)
        self.assertIsInstance(result['resonance_context'], str)
        self.assertIsInstance(result['connected_materials'], int)
        
        print(f"  [OK] Enhanced summary generated")
        print(f"    Summary: {result['summary'][:60]}...")
        print(f"    Connected materials: {result['connected_materials']}")
    
    def test_03_generate_quiz(self):
        """Test quiz generation."""
        print("\nTest 3: Quiz Generation")
        
        questions = self.tuner.generate_quiz(
            self.chapter_id,
            num_questions=3,
            difficulty='medium'
        )
        
        self.assertIsInstance(questions, list)
        
        if questions:
            # Check first question structure
            q = questions[0]
            self.assertIn('question_num', q)
            self.assertIn('type', q)
            self.assertIn('question', q)
            self.assertIn('correct_answer', q)
            self.assertIn('difficulty', q)
            
            self.assertEqual(q['type'], 'fill_in_blank')
            self.assertIn('______', q['question'])
        
        print(f"  [OK] Generated {len(questions)} questions")
        if questions:
            print(f"    Sample: {questions[0]['question'][:60]}...")
    
    def test_04_generate_exercises(self):
        """Test exercise recommendation."""
        print("\nTest 4: Exercise Recommendations")
        
        exercises = self.tuner.generate_exercises(self.chapter_id, num_exercises=2)
        
        self.assertIsInstance(exercises, list)
        
        if exercises:
            ex = exercises[0]
            self.assertIn('node_id', ex)
            self.assertIn('title', ex)
            self.assertIn('type', ex)
            self.assertIn('resonance_strength', ex)
            self.assertIn('recommendation_reason', ex)
        
        print(f"  [OK] Found {len(exercises)} exercises")
        for i, ex in enumerate(exercises, 1):
            print(f"    {i}. {ex['title']} (strength: {ex['resonance_strength']:.2f})")
    
    def test_05_generate_learning_roadmap(self):
        """Test learning roadmap generation."""
        print("\nTest 5: Learning Roadmap")
        
        roadmap = self.tuner.generate_learning_roadmap(
            start_node_id=self.chapter_id,
            max_steps=3
        )
        
        self.assertIn('steps', roadmap)
        self.assertIn('total_steps', roadmap)
        
        steps = roadmap['steps']
        
        if steps:
            # Check first step
            step = steps[0]
            self.assertIn('step_num', step)
            self.assertIn('node_id', step)
            self.assertIn('title', step)
            self.assertIn('type', step)
        
        print(f"  [OK] Roadmap generated")
        print(f"    Total steps: {roadmap['total_steps']}")
        if 'start_title' in roadmap:
            print(f"    Path: {roadmap['start_title']}   {roadmap['end_title']}")
    
    def test_06_analyze_student_performance(self):
        """Test student performance analysis."""
        print("\nTest 6: Student Performance Analysis")
        
        # Simulate quiz results
        quiz_results = [
            {'node_id': self.chapter_id, 'score': 0.55},  # Weak
            {'node_id': self.tp_id, 'score': 0.75},       # Good
        ]
        
        analysis = self.tuner.analyze_student_performance(quiz_results)
        
        self.assertIn('average_score', analysis)
        self.assertIn('num_quizzes', analysis)
        self.assertIn('num_weak_areas', analysis)
        self.assertIn('weak_materials', analysis)
        self.assertIn('recommendations', analysis)
        
        self.assertEqual(analysis['num_quizzes'], 2)
        self.assertGreater(analysis['num_weak_areas'], 0)
        
        print(f"  [OK] Analysis completed")
        print(f"    Avg score: {analysis['average_score']:.2f}")
        print(f"    Weak areas: {analysis['num_weak_areas']}")
        print(f"    Recommendations: {len(analysis['recommendations'])}")
    
    def test_07_generate_teacher_insights(self):
        """Test teacher insights generation."""
        print("\nTest 7: Teacher Insights")
        
        # Simulate class quiz results
        all_results = []
        for student in range(5):
            score = 0.5 + (student * 0.1)  # Varying scores
            all_results.append({
                'node_id': self.chapter_id,
                'score': score
            })
        
        insights = self.tuner.generate_teacher_insights(all_results)
        
        self.assertIn('total_quizzes', insights)
        self.assertIn('material_stats', insights)
        self.assertIn('problematic_materials', insights)
        self.assertIn('recommendations', insights)
        self.assertIn('overall_pass_rate', insights)
        
        self.assertEqual(insights['total_quizzes'], 5)
        self.assertGreater(len(insights['material_stats']), 0)
        
        print(f"  [OK] Insights generated")
        print(f"    Total quizzes: {insights['total_quizzes']}")
        print(f"    Overall pass rate: {insights['overall_pass_rate']:.1%}")
        print(f"    Problematic materials: {len(insights['problematic_materials'])}")
    
    def test_08_filter_by_frequency_band(self):
        """Test frequency band filtering."""
        print("\nTest 8: Frequency Band Filtering")
        
        matching = self.tuner.filter_by_frequency_band(
            self.chapter_id,
            target_frequency=0.5,
            tolerance=0.2
        )
        
        self.assertIsInstance(matching, list)
        
        print(f"  [OK] Frequency filtering completed")
        print(f"    Matching nodes: {len(matching)}")
        if matching:
            print(f"    Matched IDs: {matching}")
    
    def test_09_quiz_difficulty_levels(self):
        """Test quiz generation with different difficulties."""
        print("\nTest 9: Quiz Difficulty Levels")
        
        difficulties = ['easy', 'medium', 'hard']
        
        for diff in difficulties:
            questions = self.tuner.generate_quiz(
                self.chapter_id,
                num_questions=2,
                difficulty=diff
            )
            
            if questions:
                self.assertEqual(questions[0]['difficulty'], diff)
                print(f"  [OK] {diff.capitalize()} quiz: {len(questions)} questions")
    
    def test_10_empty_results_handling(self):
        """Test handling of empty/invalid inputs."""
        print("\nTest 10: Empty Results Handling")
        
        # Test with empty quiz results
        analysis = self.tuner.analyze_student_performance([])
        self.assertEqual(analysis['num_quizzes'], 0)
        
        # Test with empty insights
        insights = self.tuner.generate_teacher_insights([])
        self.assertEqual(insights['total_quizzes'], 0)
        
        print(f"  [OK] Empty results handled gracefully")


def run_tests():
    """Run all tuner tests."""
    suite = unittest.TestLoader().loadTestsFromTestCase(TestResonanceTuner)
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    
    print("\n" + "="*70)
    if result.wasSuccessful():
        print("  [PASS] ALL TUNER TESTS PASSED")
    else:
        print("  [FAIL] SOME TESTS FAILED")
    print("="*70)
    
    return result.wasSuccessful()


if __name__ == '__main__':
    run_tests()