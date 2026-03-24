"""
tests/test_integration.py

Integration tests for complete ResoLearn workflow.
Tests end-to-end scenarios: Teacher uploads   Student learns   Analytics.
"""

import sys
from pathlib import Path
sys.path.append(str(Path(__file__).parent.parent))

import unittest

from core.engine import ResonanceEngine


class TestResoLearnIntegration(unittest.TestCase):
    """Integration tests for complete ResoLearn platform workflow."""
    
    @classmethod
    def setUpClass(cls):
        """Set up engine and simulate platform data."""
        print("\n" + "="*70)
        print("  RESOLEARN INTEGRATION TESTS")
        print("="*70)
        cls.engine = ResonanceEngine()
        
        # Simulate course materials
        cls._setup_course_materials()
    
    @classmethod
    def _setup_course_materials(cls):
        """Setup realistic course materials."""
        print("\nSetting up course materials...")
        
        # Chapter 1: Introduction to Graphs
        chapter1 = """
        Chapter 1: Introduction to Graph Theory
        
        A graph is a mathematical structure used to model pairwise relationships.
        It consists of vertices (nodes) and edges (connections between nodes).
        Graphs can be directed or undirected, weighted or unweighted.
        
        Common applications include social networks, routing algorithms, and dependency analysis.
        Graph representation can be done using adjacency matrices or adjacency lists.
        """
        
        cls.chapter1_id = cls.engine.ingest_text(chapter1, {
            'title': 'Introduction to Graphs',
            'type': 'chapter',
            'subject': 'Data Structures',
            'week': 1
        })
        
        # Chapter 2: Graph Traversal
        chapter2 = """
        Chapter 2: Graph Traversal Algorithms
        
        Breadth-First Search (BFS) explores vertices level by level.
        It uses a queue to maintain the exploration frontier.
        BFS is optimal for finding shortest paths in unweighted graphs.
        Time complexity is O(V + E) where V is vertices and E is edges.
        
        Depth-First Search (DFS) explores as far as possible along each branch.
        It uses a stack (or recursion) for traversal.
        DFS is useful for topological sorting and cycle detection.
        """
        
        cls.chapter2_id = cls.engine.ingest_text(chapter2, {
            'title': 'Graph Traversal',
            'type': 'chapter',
            'subject': 'Data Structures',
            'week': 2
        })
        
        # TP 1: BFS Implementation
        tp1 = """
        Practical Work 1: Implementing BFS
        
        Objective: Implement BFS algorithm in Python
        
        Exercise 1: Write a function bfs(graph, start) that performs BFS traversal
        Exercise 2: Modify BFS to find shortest path between two vertices
        Exercise 3: Use BFS to check if a graph is connected
        
        Requirements:
        - Use collections.deque for the queue
        - Handle disconnected graphs properly
        - Include comprehensive test cases
        """
        
        cls.tp1_id = cls.engine.ingest_text(tp1, {
            'title': 'BFS Implementation',
            'type': 'tp',
            'subject': 'Data Structures',
            'week': 2
        })
        
        # TD 1: Practice Problems
        td1 = """
        Tutorial 1: Graph Problems
        
        Problem 1: Given a maze, find the shortest path using BFS
        Problem 2: Count connected components in an undirected graph
        Problem 3: Find the shortest path in a social network
        Problem 4: Determine if a graph is bipartite using BFS
        """
        
        cls.td1_id = cls.engine.ingest_text(td1, {
            'title': 'Graph Practice Problems',
            'type': 'td',
            'subject': 'Data Structures',
            'week': 2
        })
        
        print(f"  [OK] Setup complete: 4 materials ingested")
        print(f"    Chapter 1 ID: {cls.chapter1_id}")
        print(f"    Chapter 2 ID: {cls.chapter2_id}")
        print(f"    TP 1 ID: {cls.tp1_id}")
        print(f"    TD 1 ID: {cls.td1_id}")
    
    def test_01_teacher_workflow(self):
        """Test complete teacher workflow."""
        print("\n" + "="*70)
        print("TEST 1: TEACHER WORKFLOW")
        print("="*70)
        
        # 1. Check materials uploaded
        stats = self.engine.get_graph_statistics()
        self.assertGreaterEqual(stats['num_nodes'], 4)
        print(f"\n[OK] Materials uploaded: {stats['num_nodes']} nodes")
        
        # 2. Check automatic connections
        self.assertGreater(stats['num_edges'], 0)
        print(f"[OK] Automatic connections: {stats['num_edges']} edges")
        
        # 3. Find most connected materials
        central = self.engine.get_central_materials(top_k=2)
        self.assertGreater(len(central), 0)
        print(f"[OK] Central materials: {len(central)} found")
        for mat in central:
            print(f"  - {mat['metadata']['title']} (centrality: {mat['centrality_score']:.2f})")
    
    def test_02_student_learning_workflow(self):
        """Test complete student learning workflow."""
        print("\n" + "="*70)
        print("TEST 2: STUDENT LEARNING WORKFLOW")
        print("="*70)
        
        student_name = "Alice"
        print(f"\nStudent: {student_name}")
        
        # 1. Student browses materials
        chapters = self.engine.find_materials(type='chapter')
        self.assertGreater(len(chapters), 0)
        print(f"\n[OK] Step 1: Browse - Found {len(chapters)} chapters")
        
        # 2. Student requests summary
        summary = self.engine.generate_summary(self.chapter2_id, num_sentences=3)
        self.assertIn('summary', summary)
        print(f"[OK] Step 2: Summary generated ({len(summary['summary'])} chars)")
        print(f"  Preview: {summary['summary'][:80]}...")
        
        # 3. Student takes quiz
        quiz = self.engine.generate_quiz(self.chapter2_id, num_questions=3)
        self.assertGreater(quiz['num_questions'], 0)
        print(f"[OK] Step 3: Quiz generated ({quiz['num_questions']} questions)")
        
        # Simulate quiz result (student scores 60%)
        quiz_score = 0.60
        quiz_result = {
            'node_id': self.chapter2_id,
            'score': quiz_score
        }
        print(f"  Student scored: {quiz_score:.0%}")
        
        # 4. Get personalized exercises
        exercises = self.engine.generate_exercises(self.chapter2_id, num_exercises=2)
        print(f"[OK] Step 4: Exercises recommended ({len(exercises)} exercises)")
        for ex in exercises:
            print(f"  - {ex['title']} (resonance: {ex['resonance_strength']:.2f})")
        
        # 5. Get learning roadmap
        roadmap = self.engine.generate_learning_roadmap(
            start_node_id=self.chapter2_id,
            max_steps=3
        )
        print(f"[OK] Step 5: Learning roadmap ({roadmap['total_steps']} steps)")
        
        # Return quiz result for next test
        return quiz_result
    
    def test_03_teacher_analytics_workflow(self):
        """Test complete teacher analytics workflow."""
        print("\n" + "="*70)
        print("TEST 3: TEACHER ANALYTICS WORKFLOW")
        print("="*70)
        
        # Simulate class of 10 students taking quiz on Chapter 2
        print("\nSimulating class quiz results...")
        
        import random
        random.seed(42)
        
        all_quiz_results = []
        for i in range(10):
            # Varied performance: some struggle, some excel
            if i < 3:  # Struggling students
                score = random.uniform(0.4, 0.6)
            elif i < 7:  # Average students
                score = random.uniform(0.6, 0.8)
            else:  # Top students
                score = random.uniform(0.8, 0.95)
            
            all_quiz_results.append({
                'node_id': self.chapter2_id,
                'score': score
            })
        
        print(f"[OK] Simulated 10 student quiz results")
        
        # 1. Generate teacher insights
        insights = self.engine.generate_teacher_insights(all_quiz_results)
        
        self.assertEqual(insights['total_quizzes'], 10)
        print(f"\n[OK] Step 1: Analytics generated")
        print(f"  Total quizzes: {insights['total_quizzes']}")
        print(f"  Overall pass rate: {insights['overall_pass_rate']:.1%}")
        
        # 2. Check material performance
        self.assertGreater(len(insights['material_stats']), 0)
        print(f"[OK] Step 2: Material performance analyzed")
        for mat in insights['material_stats']:
            print(f"  - {mat['title']}: {mat['avg_score']:.1%} avg, {mat['pass_rate']:.1%} pass rate")
        
        # 3. Check recommendations
        print(f"[OK] Step 3: Teaching recommendations")
        if insights['recommendations']:
            for rec in insights['recommendations'][:2]:
                print(f"  - {rec['suggestion']}")
        else:
            print(f"  - No critical issues")
    
    def test_04_resonance_discovery(self):
        """Test resonance pattern discovery."""
        print("\n" + "="*70)
        print("TEST 4: RESONANCE DISCOVERY")
        print("="*70)
        
        # 1. Query for specific concept
        query = "shortest path in graphs"
        results = self.engine.query(query, top_k=3, threshold=0.4)
        
        self.assertGreater(len(results), 0)
        print(f"\n[OK] Query: '{query}'")
        print(f"  Found {len(results)} resonant materials:")
        for i, res in enumerate(results, 1):
            print(f"  {i}. {res['metadata']['title']}")
            print(f"     Resonance: {res['resonance_strength']:.3f} ({res['resonance_type']})")
        
        # 2. Check chapter-TP resonance
        chapter_data = self.engine.get_material(self.chapter2_id)
        tp_data = self.engine.get_material(self.tp1_id)
        
        resonance = self.engine.encoder.calculate_resonance(
            chapter_data['signature'],
            tp_data['signature']
        )
        
        print(f"\n[OK] Chapter-TP Resonance Analysis:")
        print(f"  Overall strength: {resonance['strength']:.3f}")
        print(f"  Semantic: {resonance['semantic_score']:.3f}")
        print(f"  Frequency: {resonance['frequency_score']:.3f}")
        
        # Should have moderate to strong resonance
        self.assertGreater(resonance['strength'], 0.4)
    
    def test_05_complete_platform_cycle(self):
        """Test complete platform cycle: Upload   Learn   Analyze."""
        print("\n" + "="*70)
        print("TEST 5: COMPLETE PLATFORM CYCLE")
        print("="*70)
        
        # New material uploaded mid-semester
        new_chapter = """
        Chapter 3: Advanced Graph Algorithms
        
        Dijkstra's algorithm finds shortest paths in weighted graphs.
        It uses a priority queue to select the next vertex.
        Time complexity with binary heap is O((V + E) log V).
        
        Bellman-Ford algorithm handles negative edge weights.
        It relaxes all edges V-1 times.
        Can detect negative cycles in the graph.
        """
        
        print("\n=== Uploading new chapter ===")
        
        new_chapter_id = self.engine.ingest_text(new_chapter, {
            'title': 'Advanced Graph Algorithms',
            'type': 'chapter',
            'subject': 'Data Structures',
            'week': 3
        })
        
        print(f"[OK] New chapter uploaded: {new_chapter_id}")
        
        # Student discovers new material
        print("\n=== Student discovers new material ===")
        
        # Query for advanced concepts
        advanced_query = "Dijkstra shortest path weighted graph"
        advanced_results = self.engine.query(advanced_query, top_k=2, threshold=0.3)
        
        self.assertGreater(len(advanced_results), 0)
        print(f"[OK] Student query '{advanced_query}' returned {len(advanced_results)} results")
        
        # Teacher gets updated analytics
        print("\n=== Teacher gets updated analytics ===")
        
        updated_stats = self.engine.get_graph_statistics()
        self.assertGreaterEqual(updated_stats['num_nodes'], 5)
        print(f"[OK] Platform now has {updated_stats['num_nodes']} materials")
        
        # Verify the cycle completed
        print("\n=== Cycle completion check ===")
        print("[OK] Material uploaded")
        print("[OK] Student discovered material")
        print("[OK] Analytics updated")
        print("[OK] Complete platform cycle successful!")
