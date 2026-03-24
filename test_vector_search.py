"""
test_hybrid_search.py

Production-grade search evaluation and benchmarking framework.
Features: statistical metrics, regression detection, load testing,
and comprehensive observability.
"""

import sys
import time
import json
import random
import statistics
import asyncio
import signal
from pathlib import Path
from dataclasses import dataclass, asdict, field
from typing import List, Dict, Any, Optional, Callable, Union
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import contextmanager
import logging
import warnings
from enum import Enum

import numpy as np
import pandas as pd
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

# Setup path for imports
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from resoencoder.core.engine import create_resonance_engine, ResonanceEngine
from resoencoder.core.vectordb_manager import VectorDBManager

# Configure structured logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - [%(funcName)s] - %(message)s'
)
logger = logging.getLogger(__name__)


class SearchMode(Enum):
    """Supported search modalities for A/B testing."""
    VECTOR_ONLY = "vector"
    GRAPH_ONLY = "graph"
    HYBRID = "hybrid"
    HYBRID_RERANK = "hybrid_rerank"


@dataclass
class QueryResult:
    """Structured result from a single query execution."""
    query_id: str
    query_text: str
    latency_ms: float
    results: List[Dict[str, Any]]
    mode: SearchMode
    timestamp: datetime = field(default_factory=datetime.now)
    error: Optional[str] = None
    
    @property
    def num_results(self) -> int:
        return len(self.results) if self.results else 0
    
    @property
    def top_score(self) -> Optional[float]:
        if not self.results:
            return None
        return self.results[0].get('resonance_strength', 0.0)
    
    @property
    def mean_score(self) -> float:
        if not self.results:
            return 0.0
        scores = [r.get('resonance_strength', 0.0) for r in self.results]
        return statistics.mean(scores) if scores else 0.0


@dataclass
class BenchmarkMetrics:
    """Aggregated statistics across query suite."""
    total_queries: int = 0
    successful_queries: int = 0
    failed_queries: int = 0
    total_latency_ms: float = 0.0
    latencies_ms: List[float] = field(default_factory=list)
    
    # Quality metrics (require ground truth)
    mean_reciprocal_rank: Optional[float] = None
    precision_at_k: Dict[int, float] = field(default_factory=dict)
    recall_at_k: Dict[int, float] = field(default_factory=dict)
    
    # Resonance distribution
    resonance_scores: List[float] = field(default_factory=list)
    
    @property
    def mean_latency_ms(self) -> float:
        return statistics.mean(self.latencies_ms) if self.latencies_ms else 0.0
    
    @property
    def p50_latency_ms(self) -> float:
        return statistics.median(self.latencies_ms) if self.latencies_ms else 0.0
    
    @property
    def p95_latency_ms(self) -> float:
        if not self.latencies_ms:
            return 0.0
        return np.percentile(self.latencies_ms, 95)
    
    @property
    def p99_latency_ms(self) -> float:
        if not self.latencies_ms:
            return 0.0
        return np.percentile(self.latencies_ms, 99)
    
    @property
    def success_rate(self) -> float:
        return self.successful_queries / self.total_queries if self.total_queries > 0 else 0.0
    
    @property
    def queries_per_second(self) -> float:
        total_sec = sum(self.latencies_ms) / 1000
        return self.successful_queries / total_sec if total_sec > 0 else 0.0
    
    def to_dict(self) -> Dict[str, Any]:
        """Export for JSON serialization and dashboards."""
        return {
            'throughput': {
                'total_queries': self.total_queries,
                'successful': self.successful_queries,
                'failed': self.failed_queries,
                'success_rate': self.success_rate,
                'qps': self.queries_per_second
            },
            'latency_ms': {
                'mean': self.mean_latency_ms,
                'p50': self.p50_latency_ms,
                'p95': self.p95_latency_ms,
                'p99': self.p99_latency_ms,
                'min': min(self.latencies_ms) if self.latencies_ms else 0,
                'max': max(self.latencies_ms) if self.latencies_ms else 0
            },
            'quality': {
                'mrr': self.mean_reciprocal_rank,
                'precision_at_k': self.precision_at_k,
                'recall_at_k': self.recall_at_k,
                'mean_resonance': statistics.mean(self.resonance_scores) if self.resonance_scores else 0
            }
        }


@dataclass
class RegressionReport:
    """Comparison between current and baseline metrics."""
    baseline_metrics: BenchmarkMetrics
    current_metrics: BenchmarkMetrics
    timestamp: datetime = field(default_factory=datetime.now)
    
    def detect_regressions(self, latency_threshold_pct: float = 20.0, 
                          qps_threshold_pct: float = 15.0) -> List[Dict[str, Any]]:
        """Identify statistically significant degradations."""
        regressions = []
        
        # Latency regression
        baseline_p95 = self.baseline_metrics.p95_latency_ms
        current_p95 = self.current_metrics.p95_latency_ms
        latency_change_pct = ((current_p95 - baseline_p95) / baseline_p95 * 100) if baseline_p95 > 0 else 0
        
        if latency_change_pct > latency_threshold_pct:
            regressions.append({
                'metric': 'p95_latency_ms',
                'severity': 'HIGH' if latency_change_pct > 50 else 'MEDIUM',
                'baseline': baseline_p95,
                'current': current_p95,
                'change_pct': latency_change_pct,
                'message': f'P95 latency regressed by {latency_change_pct:.1f}%'
            })
        
        # Throughput regression
        baseline_qps = self.baseline_metrics.queries_per_second
        current_qps = self.current_metrics.queries_per_second
        qps_change_pct = ((baseline_qps - current_qps) / baseline_qps * 100) if baseline_qps > 0 else 0
        
        if qps_change_pct > qps_threshold_pct:
            regressions.append({
                'metric': 'qps',
                'severity': 'HIGH' if qps_change_pct > 30 else 'MEDIUM',
                'baseline': baseline_qps,
                'current': current_qps,
                'change_pct': qps_change_pct,
                'message': f'Throughput degraded by {qps_change_pct:.1f}%'
            })
        
        # Success rate regression
        if self.current_metrics.success_rate < self.baseline_metrics.success_rate * 0.95:
            regressions.append({
                'metric': 'success_rate',
                'severity': 'CRITICAL',
                'baseline': self.baseline_metrics.success_rate,
                'current': self.current_metrics.success_rate,
                'message': 'Success rate dropped below 95% of baseline'
            })
        
        return regressions
    
    def to_summary(self) -> str:
        """Human-readable regression report."""
        lines = [
            "=" * 60,
            "REGRESSION ANALYSIS REPORT",
            f"Generated: {self.timestamp.isoformat()}",
            "=" * 60,
            "",
            "LATENCY COMPARISON:",
            f"  Baseline P95:  {self.baseline_metrics.p95_latency_ms:8.2f} ms",
            f"  Current P95:   {self.current_metrics.p95_latency_ms:8.2f} ms",
            f"  Baseline P99:  {self.baseline_metrics.p99_latency_ms:8.2f} ms",
            f"  Current P99:   {self.current_metrics.p99_latency_ms:8.2f} ms",
            "",
            "THROUGHPUT COMPARISON:",
            f"  Baseline QPS:  {self.baseline_metrics.queries_per_second:8.2f}",
            f"  Current QPS:   {self.current_metrics.queries_per_second:8.2f}",
            "",
            "RELIABILITY:",
            f"  Baseline:      {self.baseline_metrics.success_rate*100:8.2f}%",
            f"  Current:       {self.current_metrics.success_rate*100:8.2f}%",
            ""
        ]
        
        regressions = self.detect_regressions()
        if regressions:
            lines.extend(["DETECTED REGRESSIONS:", "-" * 40])
            for reg in regressions:
                lines.append(f"[{reg['severity']}] {reg['message']}")
                lines.append(f"  Baseline: {reg['baseline']:.4f}, Current: {reg['current']:.4f}")
        else:
            lines.append("✓ No significant regressions detected")
        
        lines.append("=" * 60)
        return "\n".join(lines)


class SearchBenchmarkSuite:
    """
    Comprehensive search evaluation framework.
    Supports load testing, regression detection, and quality assessment.
    """
    
    # Production-grade query suites representing real traffic patterns
    DEFAULT_QUERY_SUITE = [
        # Factual recall (high precision needed)
        {"id": "fact_001", "text": "What are the parts of a plant cell?", "expected_keywords": ["nucleus", "cell wall", "chloroplast"]},
        {"id": "fact_002", "text": "List the planets in our solar system", "expected_keywords": ["mercury", "venus", "earth", "mars"]},
        
        # Procedural/conceptual (reasoning needed)
        {"id": "proc_001", "text": "How to solve quadratic equations?", "expected_keywords": ["formula", "roots", "discriminant"]},
        {"id": "proc_002", "text": "Explain the process of photosynthesis", "expected_keywords": ["chlorophyll", "light", "glucose", "oxygen"]},
        
        # Edge cases
        {"id": "edge_001", "text": "x", "expected_keywords": []},  # Too short
        {"id": "edge_002", "text": "a" * 10000, "expected_keywords": []},  # Too long
        {"id": "edge_003", "text": "", "expected_keywords": []},  # Empty
        {"id": "edge_004", "text": "量子力学の基本原理", "expected_keywords": []},  # Non-English (if monolingual)
        
        # Ambiguous/vague (tests disambiguation)
        {"id": "ambig_001", "text": "python", "expected_keywords": ["programming", "snake"]},  # Ambiguous term
        {"id": "ambig_002", "text": "it", "expected_keywords": []},  # Stop word
    ]
    
    def __init__(
        self,
        engine: Optional[ResonanceEngine] = None,
        query_suite: Optional[List[Dict]] = None,
        baseline_path: Optional[Path] = None
    ):
        self.engine = engine or create_resonance_engine()
        self.query_suite = query_suite or self.DEFAULT_QUERY_SUITE
        self.baseline_path = baseline_path or Path("./.benchmark_baselines")
        self.baseline_path.mkdir(exist_ok=True)
        
        self.results: List[QueryResult] = []
        self._shutdown = False
        signal.signal(signal.SIGINT, self._handle_interrupt)
    
    def _handle_interrupt(self, signum, frame):
        """Graceful shutdown on Ctrl+C."""
        logger.warning("Benchmark interrupted, finalizing results...")
        self._shutdown = True
    
    @contextmanager
    def _timed_execution(self, query_id: str):
        """Context manager for precise latency measurement."""
        start = time.perf_counter()
        try:
            yield
        finally:
            elapsed_ms = (time.perf_counter() - start) * 1000
            return elapsed_ms
    
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=0.5, max=4),
        retry=retry_if_exception_type((ConnectionError, TimeoutError))
    )
    def _execute_single_query(
        self, 
        query_def: Dict[str, Any], 
        mode: SearchMode = SearchMode.HYBRID,
        top_k: int = 5
    ) -> QueryResult:
        """
        Execute single query with full observability.
        """
        query_id = query_def['id']
        query_text = query_def['text']
        
        start_time = time.perf_counter()
        error_msg = None
        results = []
        
        try:
            # Execute through engine with specified mode
            raw_results = self.engine.query(
                query_text, 
                mode=mode.value,
                top_k=top_k
            )
            
            # Normalize result format
            results = self._normalize_results(raw_results)
            
        except Exception as e:
            error_msg = str(e)
            logger.error(f"Query {query_id} failed: {e}")
        
        latency_ms = (time.perf_counter() - start_time) * 1000
        
        return QueryResult(
            query_id=query_id,
            query_text=query_text,
            latency_ms=latency_ms,
            results=results,
            mode=mode,
            error=error_msg
        )
    
    def _normalize_results(self, raw_results: Any) -> List[Dict[str, Any]]:
        """Normalize various result formats to standard schema."""
        if not raw_results:
            return []
        
        normalized = []
        for res in raw_results:
            if isinstance(res, dict):
                normalized.append({
                    'text': res.get('text', res.get('content', '')),
                    'resonance_strength': float(res.get('resonance_strength', res.get('score', 0.0))),
                    'metadata': res.get('metadata', {}),
                    'source': res.get('source', 'unknown')
                })
            else:
                # Handle tuple/list formats
                normalized.append({
                    'text': str(res),
                    'resonance_strength': 0.0,
                    'metadata': {},
                    'source': 'legacy'
                })
        
        return normalized
    
    def _calculate_quality_metrics(
        self, 
        results: List[QueryResult],
        ground_truth: Optional[Dict[str, List[str]]] = None
    ) -> BenchmarkMetrics:
        """
        Calculate precision, recall, MRR if ground truth available.
        """
        metrics = BenchmarkMetrics(
            total_queries=len(results),
            successful_queries=sum(1 for r in results if r.error is None and r.num_results > 0),
            failed_queries=sum(1 for r in results if r.error is not None),
            latencies_ms=[r.latency_ms for r in results if r.error is None],
            resonance_scores=[r.top_score for r in results if r.top_score is not None]
        )
        
        if ground_truth:
            # Calculate MRR and Precision@K
            reciprocal_ranks = []
            precisions = {1: [], 3: [], 5: []}
            
            for result in results:
                if result.query_id not in ground_truth:
                    continue
                
                expected = set(ground_truth[result.query_id])
                retrieved = [r.get('text', '') for r in result.results]
                
                # MRR calculation
                for rank, text in enumerate(retrieved, 1):
                    if any(exp.lower() in text.lower() for exp in expected):
                        reciprocal_ranks.append(1.0 / rank)
                        break
                else:
                    reciprocal_ranks.append(0.0)
                
                # Precision@K
                for k in [1, 3, 5]:
                    relevant = sum(
                        1 for text in retrieved[:k] 
                        if any(exp.lower() in text.lower() for exp in expected)
                    )
                    precisions[k].append(relevant / k)
            
            metrics.mean_reciprocal_rank = statistics.mean(reciprocal_ranks) if reciprocal_ranks else 0.0
            metrics.precision_at_k = {
                k: statistics.mean(v) for k, v in precisions.items() if v
            }
        
        return metrics
    
    def run_single_pass(
        self,
        mode: SearchMode = SearchMode.HYBRID,
        top_k: int = 5,
        warmup: bool = True
    ) -> BenchmarkMetrics:
        """
        Execute full query suite once with detailed metrics.
        """
        if warmup:
            logger.info("Warming up engine...")
            self.engine.query("warmup query", top_k=1)  # Trigger any lazy loading
        
        logger.info(f"Running benchmark: {mode.value} mode, {len(self.query_suite)} queries")
        self.results = []
        
        for query_def in self.query_suite:
            if self._shutdown:
                break
            
            result = self._execute_single_query(query_def, mode=mode, top_k=top_k)
            self.results.append(result)
            
            # Log progress
            if result.error:
                logger.warning(f"✗ {query_def['id']}: ERROR ({result.latency_ms:.1f}ms)")
            else:
                top_score_str = f"{result.top_score:.3f}" if result.top_score is not None else "N/A"
                logger.info(f"✓ {query_def['id']}: {result.num_results} results "
                          f"(top: {top_score_str}) in {result.latency_ms:.1f}ms")
        
        # Calculate aggregate metrics
        ground_truth = {q['id']: q.get('expected_keywords', []) for q in self.query_suite}
        metrics = self._calculate_quality_metrics(self.results, ground_truth)
        
        return metrics
    
    def run_load_test(
        self,
        duration_seconds: float = 30.0,
        concurrency: int = 4,
        mode: SearchMode = SearchMode.HYBRID
    ) -> BenchmarkMetrics:
        """
        Sustained load testing with concurrent queries.
        """
        logger.info(f"Starting load test: {concurrency} workers, {duration_seconds}s duration")
        
        all_results = []
        start_time = time.time()
        queries_executed = 0
        
        with ThreadPoolExecutor(max_workers=concurrency) as executor:
            futures = []
            
            # Submit initial batch
            for _ in range(concurrency * 2):
                query_def = random.choice(self.query_suite)
                future = executor.submit(
                    self._execute_single_query, query_def, mode, 5
                )
                futures.append(future)
            
            # Keep submitting as long as duration not exceeded
            while time.time() - start_time < duration_seconds and not self._shutdown:
                # Collect completed
                done_futures = [f for f in futures if f.done()]
                for f in done_futures:
                    try:
                        result = f.result()
                        all_results.append(result)
                        queries_executed += 1
                    except Exception as e:
                        logger.error(f"Load test query failed: {e}")
                    futures.remove(f)
                
                # Submit new work to maintain concurrency
                while len(futures) < concurrency * 2 and not self._shutdown:
                    query_def = random.choice(self.query_suite)
                    future = executor.submit(
                        self._execute_single_query, query_def, mode, 5
                    )
                    futures.append(future)
                
                time.sleep(0.01)  # Prevent CPU spin
        
        # Final collection
        for f in futures:
            try:
                all_results.append(f.result())
                queries_executed += 1
            except Exception:
                pass
        
        logger.info(f"Load test complete: {queries_executed} queries executed")
        return self._calculate_quality_metrics(all_results)
    
    def compare_modes(self, top_k: int = 5) -> Dict[SearchMode, BenchmarkMetrics]:
        """
        A/B test all search modes against same query suite.
        """
        comparisons = {}
        
        for mode in SearchMode:
            logger.info(f"\n{'='*50}")
            logger.info(f"Benchmarking mode: {mode.value}")
            logger.info(f"{'='*50}")
            
            metrics = self.run_single_pass(mode=mode, top_k=top_k, warmup=True)
            comparisons[mode] = metrics
            
            # Brief pause between modes to clear caches
            time.sleep(1)
        
        return comparisons
    
    def detect_regressions(self, current_metrics: BenchmarkMetrics) -> Optional[RegressionReport]:
        """
        Compare current run against stored baseline.
        """
        baseline_file = self.baseline_path / "latest_baseline.json"
        
        if not baseline_file.exists():
            logger.warning("No baseline found, saving current as baseline")
            self._save_baseline(current_metrics)
            return None
        
        with open(baseline_file, 'r') as f:
            baseline_data = json.load(f)
        
        # Reconstruct baseline metrics (simplified)
        baseline = BenchmarkMetrics(
            total_queries=baseline_data['throughput']['total_queries'],
            successful_queries=baseline_data['throughput']['successful'],
            latencies_ms=[baseline_data['latency_ms']['p50']] * baseline_data['throughput']['successful']  # Approximate
        )
        
        report = RegressionReport(baseline, current_metrics)
        
        # Save report
        timestamp_str = datetime.now().strftime('%Y%m%d_%H%M%S')
        report_file = self.baseline_path / f"regression_report_{timestamp_str}.txt"
        with open(report_file, 'w', encoding='utf-8') as f:
            f.write(report.to_summary())
        
        logger.info(f"Regression report saved to {report_file}")
        
        # Alert on critical regressions
        critical_regs = [r for r in report.detect_regressions() if r['severity'] == 'CRITICAL']
        if critical_regs:
            logger.error("CRITICAL REGRESSIONS DETECTED - Rollback recommended!")
            for reg in critical_regs:
                logger.error(f"  - {reg['message']}")
        
        return report
    
    def _save_baseline(self, metrics: BenchmarkMetrics) -> None:
        """Persist baseline for future comparison."""
        baseline_file = self.baseline_path / "latest_baseline.json"
        with open(baseline_file, 'w') as f:
            json.dump(metrics.to_dict(), f, indent=2)
        logger.info(f"Baseline saved to {baseline_file}")
    
    def generate_report(self, metrics: BenchmarkMetrics, output_path: Optional[Path] = None) -> str:
        """
        Generate comprehensive HTML/Markdown report.
        """
        output_path = output_path or Path(f"benchmark_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.md")
        
        report_lines = [
            "# Search Benchmark Report",
            f"**Generated:** {datetime.now().isoformat()}",
            f"**Engine:** {self.engine.__class__.__name__}",
            "",
            "## Executive Summary",
            f"- **Total Queries:** {metrics.total_queries}",
            f"- **Success Rate:** {metrics.success_rate*100:.2f}%",
            f"- **Mean Latency:** {metrics.mean_latency_ms:.2f} ms",
            f"- **P95 Latency:** {metrics.p95_latency_ms:.2f} ms",
            f"- **P99 Latency:** {metrics.p99_latency_ms:.2f} ms",
            f"- **Throughput:** {metrics.queries_per_second:.2f} QPS",
            "",
            "## Quality Metrics",
        ]
        
        if metrics.mean_reciprocal_rank is not None:
            report_lines.append(f"- **MRR:** {metrics.mean_reciprocal_rank:.4f}")
            for k, p in metrics.precision_at_k.items():
                report_lines.append(f"- **Precision@{k}:** {p:.4f}")
        
        report_lines.extend([
            "",
            "## Detailed Results",
            "| Query ID | Latency (ms) | Results | Top Score | Status |",
            "|----------|-------------|---------|-----------|--------|"
        ])
        
        for res in self.results:
            status = "✓" if not res.error else f"✗ ({res.error[:20]})"
            score = f"{res.top_score:.3f}" if res.top_score else "N/A"
            report_lines.append(
                f"| {res.query_id} | {res.latency_ms:.1f} | {res.num_results} | {score} | {status} |"
            )
        
        report_text = "\n".join(report_lines)
        
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(report_text)
        
        logger.info(f"Report saved to {output_path}")
        return report_text


def run_comprehensive_test(
    parquet_path: Optional[str] = None,
    load_test_duration: float = 10.0,
    save_baseline: bool = False
):
    """
    Full production validation suite.
    """
    logger.info("=" * 60)
    logger.info("COMPREHENSIVE SEARCH BENCHMARK")
    logger.info("=" * 60)
    
    # Initialize
    suite = SearchBenchmarkSuite()
    
    # 1. Functional correctness test
    logger.info("\n[PHASE 1] Functional Correctness")
    metrics = suite.run_single_pass(mode=SearchMode.HYBRID, top_k=5)
    
    # Print formatted results (enhanced version of original)
    print("\n" + "=" * 60)
    print("SAMPLE QUERY RESULTS")
    print("=" * 60)
    
    for res in suite.results[:3]:  # Show first 3 as examples
        print(f"\nQuery [{res.query_id}]: {res.query_text[:60]}...")
        print(f"  Latency: {res.latency_ms:.2f}ms | Mode: {res.mode.value}")
        
        if res.error:
            print(f"  ERROR: {res.error}")
            continue
        
        for i, hit in enumerate(res.results[:3], 1):
            text_preview = hit['text'][:80].replace('\n', ' ')
            print(f"  {i}. [{hit['resonance_strength']:.4f}] {text_preview}...")
            if hit.get('metadata'):
                meta_str = ", ".join(f"{k}={v}" for k, v in list(hit['metadata'].items())[:2])
                print(f"     Meta: {meta_str}")
    
    # 2. Performance metrics
    logger.info("\n[PHASE 2] Performance Summary")
    summary = metrics.to_dict()
    print(f"\nLatency: mean={summary['latency_ms']['mean']:.1f}ms, "
          f"p95={summary['latency_ms']['p95']:.1f}ms, "
          f"p99={summary['latency_ms']['p99']:.1f}ms")
    print(f"Throughput: {summary['throughput']['qps']:.1f} QPS")
    print(f"Success Rate: {summary['throughput']['success_rate']*100:.1f}%")
    
    # 3. Load test
    logger.info(f"\n[PHASE 3] Load Test ({load_test_duration}s)")
    load_metrics = suite.run_load_test(duration_seconds=load_test_duration, concurrency=4)
    print(f"Under load: p95={load_metrics.p95_latency_ms:.1f}ms, "
          f"qps={load_metrics.queries_per_second:.1f}")
    
    # 4. Regression detection
    logger.info("\n[PHASE 4] Regression Analysis")
    report = suite.detect_regressions(load_metrics)
    if report:
        print(report.to_summary())
    
    # 5. Save baseline if requested
    if save_baseline:
        suite._save_baseline(load_metrics)
    
    # 6. Generate full report
    suite.generate_report(load_metrics)
    
    logger.info("\n" + "=" * 60)
    logger.info("BENCHMARK COMPLETE")
    logger.info("=" * 60)
    
    return load_metrics


if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="Production-grade search benchmark")
    parser.add_argument("--quick", action="store_true", help="Quick smoke test only")
    parser.add_argument("--load-test", type=float, default=10.0, help="Load test duration in seconds")
    parser.add_argument("--save-baseline", action="store_true", help="Save results as new baseline")
    parser.add_argument("--compare-modes", action="store_true", help="A/B test vector/graph/hybrid")
    parser.add_argument("--output", type=str, help="Output path for report")
    
    args = parser.parse_args()
    
    if args.quick:
        # Minimal smoke test (closest to original)
        suite = SearchBenchmarkSuite()
        metrics = suite.run_single_pass(warmup=False)
        print(f"\nSmoke test: {metrics.successful_queries}/{metrics.total_queries} passed")
        print(f"Avg latency: {metrics.mean_latency_ms:.1f}ms")
    elif args.compare_modes:
        suite = SearchBenchmarkSuite()
        comparisons = suite.compare_modes()
        print("\n" + "=" * 60)
        print("MODE COMPARISON SUMMARY")
        print("=" * 60)
        for mode, m in comparisons.items():
            print(f"{mode.value:15} | P95: {m.p95_latency_ms:6.1f}ms | "
                  f"QPS: {m.queries_per_second:6.1f} | Success: {m.success_rate*100:5.1f}%")
    else:
        run_comprehensive_test(
            load_test_duration=args.load_test,
            save_baseline=args.save_baseline
        )