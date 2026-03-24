"""
run_all_tests.py

Master test runner for Resonance Engine.
Runs all test suites and generates comprehensive report.

Usage:
    python run_all_tests.py              # Run all tests
    python run_all_tests.py --fast       # Skip integration tests
    python run_all_tests.py --verbose    # Detailed output
"""

import sys
import time
import unittest
import importlib
from pathlib import Path

# Add tests directory to path
sys.path.append(str(Path(__file__).parent))
sys.path.append(str(Path(__file__).parent.parent))


def print_header(text):
    """Print formatted header."""
    print("\n" + "=" * 80)
    print(f"  {text}")
    print("=" * 80)


def print_summary(results):
    """Print test summary."""
    print_header("TEST SUMMARY")
    
    total_tests = sum(r['total'] for r in results.values())
    total_passed = sum(r['passed'] for r in results.values())
    total_failed = sum(r['failed'] for r in results.values())
    total_time = sum(r['time'] for r in results.values())
    
    print(f"\nOverall Results:")
    print(f"  Total Tests: {total_tests}")
    print(f"  Passed: {total_passed} [PASS]")
    print(f"  Failed: {total_failed} [FAIL]")
    success_rate = (total_passed/total_tests*100) if total_tests > 0 else 0.0
    print(f"  Success Rate: {success_rate:.1f}%")
    print(f"  Total Time: {total_time:.2f}s")
    
    print(f"\n[INFO] Test Suite Breakdown:")
    for suite_name, data in results.items():
        status = "PASS" if data['success'] else "FAIL"
        print(f"\n  {suite_name}:")
        print(f"    Status: {status}")
        print(f"    Tests: {data['passed']}/{data['total']}")
        print(f"    Time: {data['time']:.2f}s")


def run_test_suite(name, test_module_name, verbosity=1):
    """Run a single test suite and return results."""
    print_header(f"RUNNING: {name}")
    
    start_time = time.time()
    
    try:
        # Import the module and load tests from it
        if verbosity >= 2:
            print(f"Importing {test_module_name}")
            print(f"sys.path[:3] = {sys.path[:3]}")
        module = importlib.import_module(test_module_name)
        loader = unittest.TestLoader()
        suite = loader.loadTestsFromModule(module)
        
        # Create a test runner that prints to stdout
        runner = unittest.TextTestRunner(verbosity=verbosity)
        result = runner.run(suite)
        
        elapsed = time.time() - start_time
        total = result.testsRun
        failed = len(result.failures) + len(result.errors)
        passed = total - failed
        
        return {
            'success': result.wasSuccessful(),
            'time': elapsed,
            'total': total,
            'passed': passed,
            'failed': failed
        }
    
    except Exception as e:
        print(f"\n[FAIL] Error running {name}: {e}")
        return {
            'success': False,
            'time': time.time() - start_time,
            'total': 0,
            'passed': 0,
            'failed': 0
        }


def main():
    """Main test runner."""
    print_header("RESONANCE ENGINE - COMPREHENSIVE TEST SUITE")
    
    # Parse arguments
    args = sys.argv[1:]
    fast_mode = '--fast' in args
    verbose = '--verbose' in args
    
    if fast_mode:
        print("\nFast mode: Skipping integration tests")
    
    print(f"\nStarting tests at {time.strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"Python version: {sys.version.split()[0]}")
    
    # Test suites to run
    test_suites = [
        ("Encoder Tests", "test_encoder"),
        ("Graph Tests", "test_graph"),
        ("Tuner Tests", "test_tuner"),
        ("Engine Tests", "test_engine"),
    ]
    
    # Add integration tests if not in fast mode
    if not fast_mode:
        test_suites.append(("Integration Tests", "test_integration"))
    
    # Run all test suites
    results = {}
    all_success = True
    runner_verbosity = 2 if verbose else 1
    
    for suite_name, test_module_name in test_suites:
        result = run_test_suite(suite_name, test_module_name, verbosity=runner_verbosity)
        results[suite_name] = result
        
        if not result['success']:
            all_success = False
        
        # Small delay between suites
        time.sleep(0.5)
    
    # Print summary
    print_summary(results)
    
    # Final verdict
    print_header("FINAL VERDICT")
    
    if all_success:
        print("\nALL TESTS PASSED!")
        print("\nResonance Engine is ready for production!")
        print("\nNext steps:")
        print("  1. Integrate with Flask backend")
        print("  2. Deploy to production")
        print("  3. Start building ResoLearn!")
        return 0
    else:
        print("\n[FAIL] SOME TESTS FAILED")
        print("\nPlease fix failing tests before proceeding.")
        return 1


if __name__ == '__main__':
    exit_code = main()
    sys.exit(exit_code)
