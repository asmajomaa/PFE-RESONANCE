#!/usr/bin/env python3
"""
Resonance Engine Test Runner - Enhanced Edition
Executes testable items from the manifest with improved reliability, 
configuration, and reporting.

Tests: T04 (File Ingestion), T06/S04 (Graph), S06 (Quiz), 
       S07 (Mastery), X02 (Content Sync)
"""

import os
import sys
import json
import time
import logging
import argparse
import requests
import io

# Force UTF-8 for Windows console to support emojis and box-drawing characters
if sys.platform == 'win32':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')
from pathlib import Path
from typing import Callable, Tuple, Dict, Any, Optional, List
from dataclasses import dataclass, field, asdict
from enum import Enum
import unittest
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

# ─────────────────────────────────────────────────────────────
# Configuration & Logging Setup
# ─────────────────────────────────────────────────────────────

class TestStatus(Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    ERROR = "ERROR"
    SKIP = "SKIP"
    XFAIL = "XFAIL"

@dataclass
class TestConfig:
    """Centralized test configuration"""
    api_base: str = os.getenv("RESONANCE_API", "http://localhost:8000")
    frontend_base: str = os.getenv("RESONANCE_FRONTEND", "http://localhost:3000")
    auth_token: Optional[str] = os.getenv("RESONANCE_TOKEN")
    default_timeout: int = int(os.getenv("TEST_TIMEOUT", "30"))
    retry_attempts: int = int(os.getenv("TEST_RETRIES", "3"))
    retry_backoff: float = float(os.getenv("TEST_BACKOFF", "1.0"))
    test_data_dir: Path = Path(os.getenv("TEST_DATA_DIR", "data/ml_course"))
    results_file: str = os.getenv("RESULTS_FILE", "test_results.json")
    log_level: str = os.getenv("LOG_LEVEL", "INFO")
    parallel: bool = os.getenv("TEST_PARALLEL", "false").lower() == "true"

@dataclass
class TestResult:
    """Structured test result"""
    test_id: str
    name: str
    status: TestStatus
    duration_ms: int
    detail: str
    error_trace: Optional[str] = None
    request_info: Optional[Dict] = None
    response_info: Optional[Dict] = None

# Configure logging
def setup_logging(level: str = "INFO") -> logging.Logger:
    logger = logging.getLogger("resonance_tests")
    logger.setLevel(getattr(logging, level.upper()))
    
    # Console handler with formatter
    ch = logging.StreamHandler(sys.stdout)
    ch.setLevel(logging.DEBUG)
    formatter = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        datefmt='%H:%M:%S'
    )
    ch.setFormatter(formatter)
    logger.addHandler(ch)
    
    return logger

logger = setup_logging()

# ─────────────────────────────────────────────────────────────
# HTTP Client with Retry & Auth
# ─────────────────────────────────────────────────────────────

def create_session(config: TestConfig) -> requests.Session:
    """Create a requests session with retry strategy and auth"""
    session = requests.Session()
    
    # Retry strategy
    retry = Retry(
        total=config.retry_attempts,
        backoff_factor=config.retry_backoff,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET", "POST", "PUT", "DELETE"]
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("http://", adapter)
    session.mount("https://", adapter)
    
    # Auth header if token provided
    if config.auth_token:
        session.headers.update({"Authorization": f"Bearer {config.auth_token}"})
    
    return session

# ─────────────────────────────────────────────────────────────
# Test Infrastructure
# ─────────────────────────────────────────────────────────────

class ResonanceTestSuite:
    """Main test suite with setup/teardown and result tracking"""
    
    def __init__(self, config: TestConfig):
        self.config = config
        self.session = create_session(config)
        self.results: List[TestResult] = []
        self._test_state: Dict[str, Any] = {}  # For test isolation
        
    def _record_result(self, result: TestResult):
        self.results.append(result)
        icon = {
            TestStatus.PASS: "✅",
            TestStatus.FAIL: "❌", 
            TestStatus.ERROR: "💥",
            TestStatus.SKIP: "⏭️",
            TestStatus.XFAIL: "🤷"
        }.get(result.status, "❓")
        
        logger.info(f"  {icon} {result.test_id}: {result.name} "
                   f"({result.duration_ms}ms) — {result.detail}")
    
    def run_test(self, test_id: str, name: str, 
                 test_fn: Callable[[], Tuple[bool, str]],
                 skip: bool = False, xfail: bool = False) -> None:
        """Execute a single test with timing and error handling"""
        if skip:
            result = TestResult(test_id, name, TestStatus.SKIP, 0, "Skipped by configuration")
            self._record_result(result)
            return
            
        start = time.time()
        try:
            passed, detail = test_fn()
            duration = int((time.time() - start) * 1000)
            
            # Handle expected failure
            if xfail and not passed:
                status = TestStatus.XFAIL
                detail = f"XFAIL (expected): {detail}"
            elif xfail and passed:
                status = TestStatus.FAIL
                detail = f"XPASS (unexpected success): {detail}"
            else:
                status = TestStatus.PASS if passed else TestStatus.FAIL
                
            result = TestResult(test_id, name, status, duration, detail)
            self._record_result(result)
            
        except requests.exceptions.RequestException as e:
            duration = int((time.time() - start) * 1000)
            result = TestResult(
                test_id, name, TestStatus.ERROR, duration, 
                f"Request failed: {str(e)}",
                error_trace=str(e),
                request_info={"url": getattr(e, 'request', None)}
            )
            self._record_result(result)
        except Exception as e:
            duration = int((time.time() - start) * 1000)
            import traceback
            result = TestResult(
                test_id, name, TestStatus.ERROR, duration,
                f"Unexpected error: {type(e).__name__}: {str(e)}",
                error_trace=traceback.format_exc()
            )
            self._record_result(result)
    
    def cleanup(self):
        """Clean up test artifacts"""
        # Example: Delete test-uploaded content
        # In practice, use API endpoints or database cleanup
        logger.info("🧹 Running cleanup...")
        # self.session.delete(f"{self.config.api_base}/test/cleanup")
        self.session.close()

# ─────────────────────────────────────────────────────────────
# Test Cases (with better assertions and isolation)
# ─────────────────────────────────────────────────────────────

class TestPreFlight:
    """Pre-flight health checks"""
    
    @staticmethod
    def backend_health(suite: ResonanceTestSuite) -> Tuple[bool, str]:
        """Check backend API health endpoint"""
        try:
            resp = suite.session.get(f"{suite.config.api_base}/", timeout=10)
            resp.raise_for_status()
            data = resp.json()
            
            # Rich assertions
            assert data.get("status") == "online", "Status not online"
            assert data.get("engine") == "active", "Engine not active"
            
            return True, f"Engine={data.get('engine')}, Nodes={data.get('nodes')}, Dim={data.get('embedding_dim')}"
        except AssertionError as e:
            return False, f"Assertion failed: {e}"
        except Exception as e:
            return False, f"Health check failed: {e}"
    
    @staticmethod
    def frontend_reachable(suite: ResonanceTestSuite) -> Tuple[bool, str]:
        """Verify frontend is accessible"""
        try:
            resp = suite.session.get(f"{suite.config.frontend_base}/login-student", timeout=10)
            return resp.status_code == 200, f"HTTP {resp.status_code}"
        except Exception as e:
            return False, f"Frontend unreachable: {e}"

class TestFileIngestion:
    """T04: File ingestion tests"""
    
    @staticmethod
    def upload_theory_file(suite: ResonanceTestSuite) -> Tuple[bool, str]:
        """Upload a theory file and verify node creation"""
        test_file = suite.config.test_data_dir / "ch01_introduction_to_ml.txt"
        
        if not test_file.exists():
            # Try to create minimal test content if file missing
            logger.warning(f"Test file not found: {test_file}, creating minimal content")
            suite.config.test_data_dir.mkdir(parents=True, exist_ok=True)
            test_file.write_text("Minimal test content for ML introduction.\n" * 20)
        
        try:
            with open(test_file, "rb") as f:
                resp = suite.session.post(
                    f"{suite.config.api_base}/upload",
                    files={"file": ("ch01_test.txt", f, "text/plain")},
                    params={"content_type": "theory"},
                    timeout=suite.config.default_timeout
                )
            resp.raise_for_status()
            data = resp.json()
            
            # Assertions with context
            assert "id" in data, "Response missing 'id' field"
            node_data = data.get("node_data", {})
            chars = node_data.get("chars_extracted", 0)
            assert chars > 100, f"Insufficient content extracted: {chars} chars"
            
            # Store node ID for later tests (test isolation)
            suite._test_state["uploaded_node_id"] = data["id"]
            
            return True, f"Node ID={data['id']}, Chars={chars}"
        except AssertionError as e:
            return False, f"Validation failed: {e}"
        except Exception as e:
            return False, f"Upload failed: {e}"

class TestGraphVisualization:
    """T06/S04: Graph data endpoint tests"""
    
    @staticmethod
    def graph_data_structure(suite: ResonanceTestSuite) -> Tuple[bool, str]:
        """Verify graph endpoint returns valid structure"""
        try:
            resp = suite.session.get(f"{suite.config.api_base}/graph", timeout=15)
            resp.raise_for_status()
            data = resp.json()
            
            nodes = data.get("nodes", [])
            links = data.get("links", [])
            
            # Structural assertions
            assert isinstance(nodes, list), "Nodes should be a list"
            assert len(nodes) > 0, "Graph should have at least one node"
            
            # Validate first node structure
            first = nodes[0]
            required_fields = ["id", "label"]
            missing = [f for f in required_fields if f not in first]
            assert not missing, f"Node missing required fields: {missing}"
            
            return True, f"Nodes={len(nodes)}, Links={len(links)}, Label='{first.get('label','?')[:40]}'"
        except AssertionError as e:
            return False, f"Structure validation failed: {e}"
        except Exception as e:
            return False, f"Graph fetch failed: {e}"

class TestQuizGeneration:
    """S06: Quiz generation tests"""
    
    @staticmethod
    def generate_quiz_for_node(suite: ResonanceTestSuite) -> Tuple[bool, str]:
        """Generate quiz for a node and validate structure"""
        node_id = suite._test_state.get("uploaded_node_id", "0")
        
        try:
            resp = suite.session.get(
                f"{suite.config.api_base}/quiz/{node_id}", 
                timeout=60  # Longer timeout for generation
            )
            resp.raise_for_status()
            data = resp.json()
            
            questions = data.get("questions", [])
            assert isinstance(questions, list), "Questions should be a list"
            assert len(questions) > 0, "Quiz should contain at least one question"
            
            # Validate first question structure
            q1 = questions[0]
            assert q1.get("question"), "Question text is empty"
            options = q1.get("options", [])
            assert len(options) >= 2, "Question should have at least 2 options"
            assert "correct_answer" in q1 or "answer_key" in q1, "Missing answer reference"
            
            return True, f"Questions={len(questions)}, Q1='{q1['question'][:50]}...'"
        except AssertionError as e:
            return False, f"Quiz validation failed: {e}"
        except Exception as e:
            return False, f"Quiz generation failed: {e}"

class TestMasteryTracking:
    """S07: Student mastery update tests"""
    
    @staticmethod
    def update_and_verify_mastery(suite: ResonanceTestSuite) -> Tuple[bool, str]:
        """Update mastery score and verify persistence"""
        student_id = "test_student_01"
        node_id = suite._test_state.get("uploaded_node_id", "0")
        test_score = 0.95
        
        try:
            # POST update
            payload = {"student_id": student_id, "node_id": str(node_id), "score": test_score}
            resp = suite.session.post(
                f"{suite.config.api_base}/mastery/update", 
                json=payload, 
                timeout=10
            )
            resp.raise_for_status()
            
            # GET verification
            resp2 = suite.session.get(
                f"{suite.config.api_base}/mastery/{student_id}", 
                timeout=10
            )
            resp2.raise_for_status()
            mastery_data = resp2.json()
            
            # Verify score was stored correctly (Align with actual MasteryManager response)
            mastery_list = mastery_data.get("mastery", [])
            node_mastery = next((m for m in mastery_list if str(m.get("node_id")) == str(node_id)), None)
            
            assert node_mastery is not None, f"Mastery entry for node {node_id} not found in {mastery_list}"
            stored_score = node_mastery.get("mastery_score")
            assert stored_score is not None, "mastery_score field missing in response"
            assert abs(stored_score - test_score) < 0.1, f"Score mismatch: {stored_score} vs {test_score}"
            
            return True, f"POST={resp.status_code}, GET={resp2.status_code}, Score verified={stored_score}"
        except AssertionError as e:
            return False, f"Mastery verification failed: {e}"
        except Exception as e:
            return False, f"Mastery update failed: {e}"

class TestContentSync:
    """X02: Cross-role content synchronization"""
    
    @staticmethod
    def teacher_upload_student_visible(suite: ResonanceTestSuite) -> Tuple[bool, str]:
        """Verify teacher upload becomes visible to student queries"""
        try:
            # Get baseline node count
            resp1 = suite.session.get(f"{suite.config.api_base}/graph", timeout=10)
            resp1.raise_for_status()
            nodes_before = len(resp1.json().get("nodes", []))
            
            # Upload new content
            test_content = b"Sync test: " + b"Resonance Engine synchronization validation. " * 15
            resp2 = suite.session.post(
                f"{suite.config.api_base}/upload",
                files={"file": ("sync_test.txt", test_content, "text/plain")},
                params={"content_type": "theory"},
                timeout=30
            )
            resp2.raise_for_status()
            
            # Verify new node appears
            resp3 = suite.session.get(f"{suite.config.api_base}/graph", timeout=10)
            resp3.raise_for_status()
            nodes_after = len(resp3.json().get("nodes", []))
            
            assert nodes_after > nodes_before, f"Node count unchanged: {nodes_before} → {nodes_after}"
            
            return True, f"Before={nodes_before}, After={nodes_after}, +{nodes_after - nodes_before} node(s)"
        except AssertionError as e:
            return False, f"Sync validation failed: {e}"
        except Exception as e:
            return False, f"Content sync test failed: {e}"

# ─────────────────────────────────────────────────────────────
# Main Execution
# ─────────────────────────────────────────────────────────────

def parse_args() -> argparse.Namespace:
    """Parse command-line arguments"""
    parser = argparse.ArgumentParser(description="Resonance Engine Test Runner")
    parser.add_argument("--config", type=str, help="Path to config JSON file")
    parser.add_argument("--api", type=str, help="API base URL")
    parser.add_argument("--token", type=str, help="Auth token for secured endpoints")
    parser.add_argument("--verbose", "-v", action="store_true", help="Enable debug logging")
    parser.add_argument("--skip-cleanup", action="store_true", help="Skip post-test cleanup")
    parser.add_argument("--junit", type=str, help="Output JUnit XML report to file")
    return parser.parse_args()

def load_config(args: argparse.Namespace) -> TestConfig:
    """Load configuration from args, env, and optional config file"""
    config = TestConfig()
    
    if args.config and Path(args.config).exists():
        with open(args.config) as f:
            file_config = json.load(f)
            for key, value in file_config.items():
                if hasattr(config, key):
                    setattr(config, key, value)
    
    # CLI args override env/config file
    if args.api:
        config.api_base = args.api
    if args.token:
        config.auth_token = args.token
    if args.verbose:
        config.log_level = "DEBUG"
    
    return config

def run_all_tests(suite: ResonanceTestSuite) -> None:
    """Execute the full test suite"""
    logger.info("\n" + "═"*60)
    logger.info("  RESONANCE ENGINE TEST SUITE — Enhanced Edition")
    logger.info("═"*60)
    
    # Pre-flight
    logger.info("\n📋 PRE-FLIGHT CHECKS")
    suite.run_test("PF01", "Backend Health Check", 
                  lambda: TestPreFlight.backend_health(suite))
    suite.run_test("PF02", "Frontend Reachability", 
                  lambda: TestPreFlight.frontend_reachable(suite))
    
    # Teacher flow
    logger.info("\n👨‍🏫 PHASE 1: TEACHER FLOW")
    suite.run_test("T04", "File Ingestion (POST /upload)", 
                  lambda: TestFileIngestion.upload_theory_file(suite))
    suite.run_test("T06", "Graph Canvas Data (GET /graph)", 
                  lambda: TestGraphVisualization.graph_data_structure(suite))
    
    # Student flow
    logger.info("\n🎓 PHASE 2: STUDENT FLOW")
    suite.run_test("S06", "Quiz Generation (GET /quiz/{node})", 
                  lambda: TestQuizGeneration.generate_quiz_for_node(suite))
    suite.run_test("S07", "Mastery Update + Readback", 
                  lambda: TestMasteryTracking.update_and_verify_mastery(suite))
    
    # Cross-role integration
    logger.info("\n🔗 PHASE 3: CROSS-ROLE INTEGRATION")
    suite.run_test("X02", "Teacher→Student Content Sync", 
                  lambda: TestContentSync.teacher_upload_student_visible(suite))
    
    # Bonus features (optional)
    logger.info("\n🧩 BONUS: ENGINE FEATURES")
    # Add bonus tests similarly with proper error handling...

def generate_reports(suite: ResonanceTestSuite, args: argparse.Namespace) -> None:
    """Generate test reports in multiple formats"""
    # Summary
    passed = sum(1 for r in suite.results if r.status == TestStatus.PASS)
    failed = sum(1 for r in suite.results if r.status == TestStatus.FAIL)
    errors = sum(1 for r in suite.results if r.status == TestStatus.ERROR)
    total = len(suite.results)
    
    logger.info("\n" + "═"*60)
    logger.info(f"  RESULTS: {passed}/{total} PASSED | {failed} FAILED | {errors} ERRORS")
    logger.info(f"  Total Duration: {sum(r.duration_ms for r in suite.results)}ms")
    logger.info("═"*60)
    
    # JSON report
    results_path = Path(suite.config.results_file)
    results_path.parent.mkdir(parents=True, exist_ok=True)
    
    report = {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "config": {k: v for k, v in asdict(suite.config).items() 
                  if not k.startswith('_')},
        "summary": {"total": total, "passed": passed, "failed": failed, "errors": errors},
        "tests": [asdict(r) for r in suite.results]
    }
    
    with open(results_path, "w") as f:
        json.dump(report, f, indent=2, default=str)
    logger.info(f"📄 JSON results saved to {results_path}")
    
    # JUnit XML (for CI/CD)
    if args.junit:
        from xml.etree.ElementTree import Element, SubElement, ElementTree
        testsuites = Element("testsuites", name="resonance_engine", tests=str(total), 
                           failures=str(failed), errors=str(errors))
        
        for r in suite.results:
            testcase = SubElement(testsuites, "testcase", 
                                name=r.name, classname=r.test_id, 
                                time=str(r.duration_ms/1000))
            if r.status == TestStatus.FAIL:
                failure = SubElement(testcase, "failure", message=r.detail)
                if r.error_trace:
                    failure.text = r.error_trace
            elif r.status == TestStatus.ERROR:
                error = SubElement(testcase, "error", message=r.detail)
                if r.error_trace:
                    error.text = r.error_trace
            elif r.status in (TestStatus.SKIP, TestStatus.XFAIL):
                SubElement(testcase, "skipped", message=r.detail)
        
        ElementTree(testsuites).write(args.junit, encoding="unicode", xml_declaration=True)
        logger.info(f"📊 JUnit report saved to {args.junit}")

def main():
    """Main entry point"""
    args = parse_args()
    config = load_config(args)
    
    # Reconfigure logging if verbose
    if args.verbose or config.log_level == "DEBUG":
        setup_logging("DEBUG")
    
    logger.info(f"🚀 Starting tests against {config.api_base}")
    
    suite = ResonanceTestSuite(config)
    
    try:
        run_all_tests(suite)
    finally:
        if not args.skip_cleanup:
            suite.cleanup()
    
    generate_reports(suite, args)
    
    # Exit code for CI/CD
    failed_or_error = sum(1 for r in suite.results 
                        if r.status in (TestStatus.FAIL, TestStatus.ERROR))
    sys.exit(1 if failed_or_error > 0 else 0)

if __name__ == "__main__":
    main()