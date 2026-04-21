#!/usr/bin/env python3
"""
Enhanced Resonance Core Alignment Test Suite
============================================
Comprehensive validation of the Resonance Engine core components
before implementing data acquisition pipelines for Frequency Analyzer training.

Features:
- Modular test cases with isolated execution
- Performance benchmarking and metrics collection
- Edge case validation and stress testing
- Frequency analyzer integration tests
- Result export (JSON/CSV) for CI/CD pipelines
- Configurable verbosity and test selection
"""

import numpy as np
import json
import time
import logging
import argparse
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional, Any, Callable
from dataclasses import dataclass, field, asdict
from contextlib import contextmanager

from .engine import create_resonance_engine, ResonanceEngine
from .encoder import ResonanceEncoder

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s | %(levelname)-8s | %(message)s',
    datefmt='%H:%M:%S'
)
logger = logging.getLogger(__name__)


@dataclass
class TestResult:
    """Structured test result with metadata"""
    name: str
    passed: bool
    duration_ms: float
    message: str = ""
    error: Optional[str] = None
    metrics: Dict[str, Any] = field(default_factory=dict)
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())
    
    def to_dict(self) -> Dict:
        return asdict(self)


@dataclass
class TestSuiteReport:
    """Aggregate report for entire test suite"""
    suite_name: str
    start_time: str
    end_time: str
    total_tests: int
    passed: int
    failed: int
    results: List[TestResult] = field(default_factory=list)
    
    @property
    def success_rate(self) -> float:
        return (self.passed / self.total_tests * 100) if self.total_tests > 0 else 0.0
    
    def to_json(self) -> str:
        return json.dumps({
            **asdict(self),
            'results': [r.to_dict() for r in self.results]
        }, indent=2)
    
    def to_csv_row(self) -> str:
        return f"{self.suite_name},{self.start_time},{self.total_tests},{self.passed},{self.failed},{self.success_rate:.2f}%"


@contextmanager
def timer(name: str = "Operation") -> Callable[[], float]:
    """Context manager for timing code blocks"""
    start = time.perf_counter()
    logger.debug(f"Starting: {name}")
    
    def elapsed() -> float:
        return (time.perf_counter() - start) * 1000  # Return milliseconds
    
    try:
        yield elapsed
    finally:
        duration = elapsed()
        logger.debug(f"Completed: {name} in {duration:.2f}ms")


class ResonanceTestSuite:
    """Comprehensive test suite for Resonance Engine core"""
    
    def __init__(self, config: Optional[Dict] = None):
        self.config = config or {}
        self.engine: Optional[ResonanceEngine] = None
        self.results: List[TestResult] = []
        self._test_counter = 0
        
    def _run_test(self, test_func: Callable, name: str, **kwargs) -> TestResult:
        """Execute a single test with error handling and timing"""
        self._test_counter += 1
        test_name = f"[{self._test_counter:02d}] {name}"
        
        try:
            with timer(test_name) as get_elapsed:
                result = test_func(**kwargs)
                duration = get_elapsed()
                
            return TestResult(
                name=test_name,
                passed=True,
                duration_ms=duration,
                message=result.get('message', 'Test completed successfully') if isinstance(result, dict) else 'Test completed',
                metrics=result.get('metrics', {}) if isinstance(result, dict) else {}
            )
            
        except Exception as e:
            duration = 0  # Simplified duration for failed tests
            logger.error(f"Test {test_name} failed: {e}")
            return TestResult(
                name=test_name,
                passed=False,
                duration_ms=duration,
                message=str(e),
                error=f"{type(e).__name__}: {e}"
            )
    
    def test_engine_initialization(self) -> Dict:
        """Test 1: Engine initialization with various configurations"""
        configs_to_test = [
            {'resonance_threshold': 0.3, 'frequency_bands': 64},
            {'resonance_threshold': 0.5, 'frequency_bands': 32},
            {'resonance_threshold': 0.7, 'frequency_bands': 128},
        ]
        
        engines = []
        for i, cfg in enumerate(configs_to_test):
            eng = create_resonance_engine(**cfg)
            assert eng is not None, f"Engine creation failed for config {i}"
            assert hasattr(eng, 'encoder'), "Engine missing encoder attribute"
            assert hasattr(eng, 'graph'), "Engine missing graph attribute"
            engines.append(eng)
        
        # Store primary engine for subsequent tests
        self.engine = engines[0]
        
        return {
            'message': f"Successfully initialized {len(engines)} engine configurations",
            'metrics': {
                'configs_tested': len(configs_to_test),
                'primary_threshold': self.engine.graph.threshold,
                'embedding_dim': self.engine.encoder.embedding_dim,
                'frequency_dim': self.engine.encoder.frequency_dim
            }
        }
    
    def test_content_ingestion(self) -> Dict:
        """Test 2: Content ingestion with validation"""
        print("\nDEBUG: STARTING TEST 2")
        if self.engine is None:
            raise RuntimeError("Engine not initialized")
        
        # Test data with edge cases
        content_samples = [
            # Standard content
            {
                "text": "The fundamental theorem of calculus relates differentiation and integration.",
                "metadata": {"title": "FTC Part 1", "subject": "Calculus", "content_type": "theory"}
            },
            # Empty text edge case
            {
                "text": "",
                "metadata": {"title": "Empty Content", "subject": "Test", "content_type": "theory"}
            },
            # Long text stress test
            {
                "text": "Python is a high-level, interpreted programming language. " * 50,
                "metadata": {"title": "Python Intro", "subject": "Computer Science", "content_type": "theory"}
            },
            # Special characters
            {
                "text": "Derivatives: f'(x) = lim(h→0) [f(x+h) - f(x)] / h ∫f(x)dx",
                "metadata": {"title": "Derivatives", "subject": "Calculus", "content_type": "formula"}
            },
            # Unicode/multilingual
            {
                "text": "Calcul différentiel: la dérivée représente le taux de variation instantané.",
                "metadata": {"title": "Dérivées", "subject": "Mathématiques", "content_type": "theory"}
            }
        ]
        
        node_ids = self.engine.ingest_batch(content_samples)
        
        # Validate ingestion results
        assert len(node_ids) == len(content_samples), f"Node count mismatch: {len(node_ids)} != {len(content_samples)}"
        assert all(isinstance(nid, (int, str)) for nid in node_ids), "Invalid node ID types"
        
        # Verify frequency profiles were generated
        for nid in node_ids:
            node = self.engine.get_material(nid)
            assert 'frequency_profile' in node, f"Missing frequency_profile for node {nid}"
            fp = node['frequency_profile']
            assert isinstance(fp, np.ndarray), f"Frequency profile for node {nid} is {type(fp)}, not ndarray"
            assert len(fp) == self.engine.encoder.frequency_dim, f"Frequency dim mismatch for node {nid}: {len(fp)} != {self.engine.encoder.frequency_dim}"
        
        return {
            'message': f"Ingested {len(node_ids)} nodes with validation",
            'metrics': {
                'nodes_created': len(node_ids),
                'valid_profiles': sum(1 for nid in node_ids 
                                    if 'frequency_profile' in self.engine.get_material(nid)),
                'avg_embedding_norm': np.mean([
                    np.linalg.norm(self.engine.get_material(nid)['embedding']) 
                    for nid in node_ids if nid is not None
                ])
            }
        }
    
    def test_query_hybrid_mode(self) -> Dict:
        """Test 3: Hybrid query with semantic + frequency resonance"""
        if self.engine is None or not self.engine.graph.get_node_count():
            raise RuntimeError("Engine not ready for queries")
        
        queries = [
            ("calculus integration differentiation", 2),
            ("python programming language", 1),
            ("mathematical formulas", 3),
            ("", 1),  # Edge case: empty query
        ]
        
        all_results = []
        for query_text, top_k in queries:
            results = self.engine.query(query_text, top_k=top_k, mode='hybrid')
            all_results.extend(results)
            
            # Validate result structure
            for r in results:
                assert 'resonance_strength' in r, "Missing resonance_strength"
                assert 0 <= r['resonance_strength'] <= 1, "Strength out of bounds"
                assert 'text' in r or 'metadata' in r, "Missing content in result"
        
        return {
            'message': f"Executed {len(queries)} hybrid queries successfully",
            'metrics': {
                'total_results': len(all_results),
                'avg_resonance': np.mean([r['resonance_strength'] for r in all_results]) if all_results else 0,
                'max_resonance': max((r['resonance_strength'] for r in all_results), default=0),
                'query_modes_tested': ['hybrid']
            }
        }
    
    def test_query_vector_only(self) -> Dict:
        """Test 4: Vector-only query mode (bypasses graph)"""
        if self.engine is None:
            raise RuntimeError("Engine not initialized")
        
        results = self.engine.query(
            "calculus fundamental theorem",
            top_k=3,
            mode='vector',
            threshold=0.1
        )
        
        assert isinstance(results, list), "Vector query should return list"
        for r in results:
            assert 'id' in r or 'node_id' in r, "Missing identifier in vector result"
        
        return {
            'message': "Vector-only query mode validated",
            'metrics': {
                'results_returned': len(results),
                'mode': 'vector'
            }
        }
    
    def test_query_graph_only(self) -> Dict:
        """Test 5: Graph-only query mode (resonance-based traversal)"""
        if self.engine is None or self.engine.graph.get_edge_count() == 0:
            # Skip if no edges exist (may happen with small test data)
            return {
                'message': "Graph query skipped (insufficient edges for traversal)",
                'metrics': {'edges_available': self.engine.graph.get_edge_count() if self.engine else 0}
            }
        
        results = self.engine.query(
            "calculus",
            top_k=2,
            mode='graph',
            threshold=0.3
        )
        
        for r in results:
            assert 'resonance_type' in r, "Missing resonance_type in graph result"
            assert r['resonance_strength'] >= 0.3, "Result below threshold"
        
        return {
            'message': "Graph-only query mode validated",
            'metrics': {
                'results_returned': len(results),
                'mode': 'graph',
                'graph_edges': self.engine.graph.get_edge_count()
            }
        }
    
    def test_learning_roadmap(self) -> Dict:
        """Test 6: Learning path/roadmap generation"""
        if self.engine is None:
            raise RuntimeError("Engine not initialized")
        
        node_ids = [nid for nid in self.engine.graph.graph.nodes() if nid is not None]
        if len(node_ids) < 2:
            return {'message': "Roadmap test skipped (need >=2 nodes)", 'metrics': {'nodes_available': len(node_ids)}}
        
        # Test with valid node pair
        roadmap = self.engine.generate_learning_roadmap(
            start_node_id=node_ids[0],
            end_node_id=node_ids[-1],
            max_steps=5
        )
        
        assert 'success' in roadmap, "Roadmap missing success flag"
        if roadmap.get('success'):
            steps = roadmap.get('learning_path', {}).get('steps', [])
            assert isinstance(steps, list), "Steps should be a list"
        
        return {
            'message': f"Roadmap generation: {'success' if roadmap.get('success') else 'no path found'}",
            'metrics': {
                'success': roadmap.get('success', False),
                'steps_count': len(roadmap.get('learning_path', {}).get('steps', [])),
                'path_strength': roadmap.get('learning_path', {}).get('path_strength', 0)
            }
        }
    
    def test_student_analysis(self) -> Dict:
        """Test 7: Student understanding analysis"""
        if self.engine is None:
            raise RuntimeError("Engine not initialized")
        
        # Get a valid context node
        node_ids = list(self.engine.graph.graph.nodes())
        if not node_ids:
            return {'message': "Analysis test skipped (no nodes)", 'metrics': {}}
        
        context_id = node_ids[0]
        test_cases = [
            ("Calculus connects integration and differentiation.", "Strong match"),
            ("Python is a programming language.", "Weak/No match"),
            ("", "Empty answer edge case"),
            ("x" * 1000, "Very long answer stress test"),
        ]
        
        analyses = []
        for answer, description in test_cases:
            result = self.engine.analyze_student_understanding(
                answer=answer,
                context_node_id=context_id
            )
            analyses.append(result)
            
            # Validate response structure
            assert 'understanding_level' in result, "Missing understanding_level"
            assert 0 <= result['understanding_level'] <= 1, "Level out of [0,1] range"
            assert 'feedback' in result, "Missing feedback"
        
        return {
            'message': f"Analyzed {len(test_cases)} student responses",
            'metrics': {
                'analyses_completed': len(analyses),
                'avg_understanding': np.mean([a['understanding_level'] for a in analyses]),
                'response_times_ms': [a.get('response_time_ms', 0) for a in analyses]  # If tracked
            }
        }
    
    def test_frequency_analyzer_integration(self) -> Dict:
        """Test 8: Frequency analyzer component validation"""
        if self.engine is None or self.engine.encoder.frequency_analyzer is None:
            return {
                'message': "Frequency analyzer not available (optional dependency)",
                'metrics': {'available': False}
            }
        
        analyzer = self.engine.encoder.frequency_analyzer
        
        # Test frequency generation from embeddings
        test_embedding = np.random.randn(1, self.engine.encoder.resonance_dim).astype(np.float32)
        frequencies = analyzer(test_embedding)
        
        assert frequencies.shape == (1, analyzer.num_bands), "Frequency output shape mismatch"
        assert np.all((frequencies >= 0) & (frequencies <= 1)), "Frequencies out of [0,1] range"
        
        # Test educational profile analysis
        profile = analyzer.analyze_educational_profile(frequencies[0])
        required_keys = ['concept_distribution', 'primary_learning_type', 'estimated_difficulty', 'frequency_entropy']
        for key in required_keys:
            assert key in profile, f"Missing key in profile: {key}"
        
        # Test harmony calculation
        freq1 = np.random.rand(analyzer.num_bands).astype(np.float32)
        freq2 = np.random.rand(analyzer.num_bands).astype(np.float32)
        harmony = analyzer.calculate_educational_harmony(freq1, freq2)
        
        assert 'total_harmony_score' in harmony, "Missing harmony score"
        assert 0 <= harmony['total_harmony_score'] <= 1, "Harmony score out of bounds"
        
        return {
            'message': "Frequency analyzer integration validated",
            'metrics': {
                'num_bands': analyzer.num_bands,
                'concept_bands': len(analyzer.concept_bands),
                'profile_keys': len(profile),
                'harmony_components': len(harmony.get('harmonic_relationships', {}))
            }
        }
    
    def test_persistence_save_load(self) -> Dict:
        """Test 9: Engine state persistence"""
        if self.engine is None:
            raise RuntimeError("Engine not initialized")
        
        import tempfile
        
        with tempfile.TemporaryDirectory() as tmpdir:
            save_path = Path(tmpdir) / "engine_state.pkl"
            
            # Save
            self.engine.save(str(save_path))
            assert save_path.exists(), "Save file not created"
            
            # Load into new engine instance
            new_engine = create_resonance_engine(resonance_threshold=0.3)
            new_engine.load(str(save_path))
            
            # Verify state consistency
            assert new_engine.graph.get_node_count() == self.engine.graph.get_node_count(), \
                "Node count mismatch after load"
        
        return {
            'message': "Persistence save/load cycle validated",
            'metrics': {
                'nodes_preserved': self.engine.graph.get_node_count(),
                'edges_preserved': self.engine.graph.get_edge_count()
            }
        }
    
    def test_edge_cases_and_errors(self) -> Dict:
        """Test 10: Error handling and edge cases"""
        errors_caught = 0
        expected_errors = [
            # Query with invalid mode
            lambda: self.engine.query("test", mode='invalid_mode'),
            # Roadmap with non-existent nodes
            lambda: self.engine.generate_learning_roadmap(-999, -998),
            # Analysis with None context
            lambda: self.engine.analyze_student_understanding("test", context_node_id=None),
        ]
        
        for i, error_func in enumerate(expected_errors):
            try:
                error_func()
            except Exception:
                errors_caught += 1  # Expected behavior
        
        # Also test graceful handling of empty inputs
        empty_result = self.engine.query("", top_k=5)
        assert isinstance(empty_result, list), "Empty query should return list"
        
        return {
            'message': f"Error handling validated ({errors_caught}/{len(expected_errors)} expected errors caught)",
            'metrics': {
                'expected_errors_caught': errors_caught,
                'total_error_tests': len(expected_errors),
                'empty_query_handled': True
            }
        }
    
    def run_all_tests(self, test_filter: Optional[List[str]] = None) -> TestSuiteReport:
        """Execute all tests or filtered subset"""
        all_tests = [
            ("Engine Initialization", self.test_engine_initialization),
            ("Content Ingestion", self.test_content_ingestion),
            ("Query: Hybrid Mode", self.test_query_hybrid_mode),
            ("Query: Vector Mode", self.test_query_vector_only),
            ("Query: Graph Mode", self.test_query_graph_only),
            ("Learning Roadmap", self.test_learning_roadmap),
            ("Student Analysis", self.test_student_analysis),
            ("Frequency Analyzer", self.test_frequency_analyzer_integration),
            ("Persistence", self.test_persistence_save_load),
            ("Edge Cases", self.test_edge_cases_and_errors),
        ]
        
        # Filter tests if specified
        if test_filter:
            all_tests = [(n, t) for n, t in all_tests if any(f in n.lower() for f in test_filter)]
        
        start_time = datetime.now().isoformat()
        logger.info(f"Starting Resonance Test Suite ({len(all_tests)} tests)")
        
        for name, test_func in all_tests:
            result = self._run_test(test_func, name)
            self.results.append(result)
            
            status = "PASS" if result.passed else "FAIL"
            logger.info(f"{status} {result.name} | {result.duration_ms:.1f}ms | {result.message[:60]}")
        
        end_time = datetime.now().isoformat()
        passed = sum(1 for r in self.results if r.passed)
        
        report = TestSuiteReport(
            suite_name="ResonanceCoreAlignment",
            start_time=start_time,
            end_time=end_time,
            total_tests=len(self.results),
            passed=passed,
            failed=len(self.results) - passed,
            results=self.results
        )
        
        return report


def print_summary(report: TestSuiteReport, verbose: bool = False):
    """Print human-readable test summary"""
    print("\n" + "="*70)
    print(f"TEST SUITE REPORT: {report.suite_name}")
    print("="*70)
    print(f"Duration: {report.start_time} to {report.end_time}")
    print(f"Results: {report.passed}/{report.total_tests} passed ({report.success_rate:.1f}%)")
    print(f"Failed: {report.failed}")
    
    if verbose:
        print("\nDetailed Results:")
        for r in report.results:
            print(f"  {r.name}")
            print(f"     Duration: {r.duration_ms:.2f}ms | {r.message}")
            if r.metrics:
                print(f"     Metrics: {r.metrics}")
            if r.error:
                print(f"     Error: {r.error}")
    
    print("\n" + "="*70)
    if report.success_rate == 100:
        print("ALL TESTS PASSED! RESONANCE CORE IS ALIGNED")
    elif report.success_rate >= 80:
        print("Most tests passed. Review failures before proceeding.")
    else:
        print("Critical failures detected. Do not proceed with data acquisition.")
    print("="*70 + "\n")


def export_results(report: TestSuiteReport, output_dir: str):
    """Export results to JSON and CSV for CI/CD"""
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    
    # JSON export
    json_path = output_path / f"test_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    with open(json_path, 'w') as f:
        f.write(report.to_json())
    logger.info(f"📄 JSON report saved: {json_path}")
    
    # CSV summary export
    csv_path = output_path / "test_summary.csv"
    with open(csv_path, 'a') as f:
        if csv_path.stat().st_size == 0:
            f.write("suite_name,start_time,total_tests,passed,failed,success_rate\n")
        f.write(report.to_csv_row() + "\n")
    logger.info(f"📊 CSV summary updated: {csv_path}")


def main():
    """Main entry point with CLI argument parsing"""
    parser = argparse.ArgumentParser(description="Resonance Core Alignment Test Suite")
    parser.add_argument('--verbose', '-v', action='store_true', help='Show detailed test output')
    parser.add_argument('--filter', '-f', type=str, help='Comma-separated test name filter')
    parser.add_argument('--export', '-e', type=str, default='test_results', 
                       help='Directory for result export (default: test_results)')
    parser.add_argument('--config', '-c', type=str, help='Path to JSON config file')
    
    args = parser.parse_args()
    
    # Load config if provided
    config = {}
    if args.config and Path(args.config).exists():
        with open(args.config) as f:
            config = json.load(f)
        logger.info(f"📋 Loaded config: {args.config}")
    
    # Parse test filter
    test_filter = [f.strip().lower() for f in args.filter.split(',')] if args.filter else None
    
    # Run tests
    suite = ResonanceTestSuite(config)
    report = suite.run_all_tests(test_filter)
    
    # Output results
    print_summary(report, verbose=args.verbose)
    
    # Export if requested
    if args.export:
        export_results(report, args.export)
    
    # Exit code for CI/CD
    return 0 if report.success_rate == 100 else 1


if __name__ == "__main__":
    import sys
    sys.exit(main())