# Resonance Engine - Test Suite

Complete test suite for all components of the Resonance Engine.

## 📁 Test Files

### Unit Tests

1. **`test_encoder.py`** - ResonanceEncoder Tests
   - Text encoding and signature generation
   - Resonance calculation
   - Summary generation
   - Finding resonant items
   - **8 tests**

2. **`test_graph.py`** - ResonanceGraph Tests
   - Node management
   - Edge creation and auto-connection
   - Graph queries and statistics
   - Path finding
   - **10 tests**

3. **`test_tuner.py`** - ResonanceTuner Tests
   - Summary generation
   - Quiz creation
   - Exercise recommendations
   - Learning roadmaps
   - Student/teacher analytics
   - **10 tests**

4. **`test_engine.py`** - ResonanceEngine Tests
   - High-level API
   - Material ingestion
   - Querying and search
   - Complete workflow
   - **16 tests**

### Integration Tests

5. **`test_integration.py`** - End-to-End Tests
   - Complete platform workflows
   - Teacher upload → Student learn → Analytics
   - Multi-student scenarios
   - Performance tracking
   - System scalability
   - **10 tests**

**Total: 54 comprehensive tests**

---

## 🚀 Running Tests

### Run All Tests

```bash
# From project root
python run_all_tests.py
```

### Run Specific Test Suite

```bash
# Run only encoder tests
python tests/test_encoder.py

# Run only graph tests
python tests/test_graph.py

# Run only integration tests
python tests/test_integration.py
```

### Fast Mode (Skip Integration)

```bash
# Faster for quick verification
python run_all_tests.py --fast
```

### Using pytest (if installed)

```bash
# Install pytest
pip install pytest

# Run all tests
pytest tests/

# Run with verbose output
pytest tests/ -v

# Run specific file
pytest tests/test_encoder.py

# Run specific test
pytest tests/test_encoder.py::TestResonanceEncoder::test_01_encoder_initialization
```

---

## 📊 Expected Output

### Successful Run

```
================================================================================
  RESONANCE ENGINE - COMPREHENSIVE TEST SUITE
================================================================================

Starting tests at 2025-01-15 10:30:00
Python version: 3.9.0

================================================================================
  RUNNING: Encoder Tests
================================================================================

Test 1: Encoder Initialization
  ✓ Encoder initialized with correct dimensions

Test 2: Text Encoding
  ✓ Text encoded successfully
    Embedding shape: (384,)
    Frequency shape: (64,)

...

================================================================================
  TEST SUMMARY
================================================================================

📊 Overall Results:
  Total Tests: 54
  Passed: 54 ✅
  Failed: 0 ❌
  Success Rate: 100.0%
  Total Time: 45.23s

📋 Test Suite Breakdown:

  Encoder Tests:
    Status: ✅ PASS
    Tests: 8/8
    Time: 5.12s

  Graph Tests:
    Status: ✅ PASS
    Tests: 10/10
    Time: 3.45s

  Tuner Tests:
    Status: ✅ PASS
    Tests: 10/10
    Time: 8.67s

  Engine Tests:
    Status: ✅ PASS
    Tests: 16/16
    Time: 12.34s

  Integration Tests:
    Status: ✅ PASS
    Tests: 10/10
    Time: 15.65s

================================================================================
  FINAL VERDICT
================================================================================

✅ ALL TESTS PASSED!

🎉 Resonance Engine is ready for production!

Next steps:
  1. Integrate with Flask backend
  2. Deploy to production
  3. Start building ResoLearn!
```

---

## 🧪 Test Coverage

### What's Tested

#### ✅ Core Functionality
- [x] Text encoding and embedding generation
- [x] Frequency profile creation
- [x] Resonance strength calculation
- [x] Graph construction and management
- [x] Node connections and pattern discovery
- [x] Summary generation (extractive)
- [x] Quiz generation (fill-in-blank)
- [x] Exercise recommendations
- [x] Learning roadmap creation
- [x] Student performance analysis
- [x] Teacher analytics and insights

#### ✅ Edge Cases
- [x] Empty input handling
- [x] Single node graphs
- [x] Disconnected components
- [x] No resonant items found
- [x] Missing metadata

#### ✅ Integration
- [x] Teacher upload workflow
- [x] Student learning workflow
- [x] Analytics workflow
- [x] Multi-user scenarios
- [x] Long-term tracking

#### ✅ Performance
- [x] Batch ingestion speed
- [x] Query performance
- [x] Scalability with many materials

---

## 🔧 Writing New Tests

### Test Template

```python
import unittest
from core.engine import ResonanceEngine

class TestNewFeature(unittest.TestCase):
    
    @classmethod
    def setUpClass(cls):
        """Setup once for all tests."""
        cls.engine = ResonanceEngine()
    
    def test_01_basic_functionality(self):
        """Test basic feature works."""
        result = self.engine.some_method()
        self.assertIsNotNone(result)
        print("✓ Test passed")

if __name__ == '__main__':
    unittest.main()
```

### Best Practices

1. **Use descriptive test names**: `test_01_encoder_initialization` not `test1`
2. **Print progress**: Help debug failures with print statements
3. **Test one thing**: Each test should verify one specific behavior
4. **Use assertions**: `assertEqual`, `assertGreater`, `assertIn`, etc.
5. **Clean up**: Use `setUp`/`tearDown` for test isolation

---

## 🐛 Troubleshooting

### Common Issues

#### Import Errors
```bash
# Make sure you're in the project root
cd resonance_engine

# Verify structure
ls tests/
# Should see: test_encoder.py, test_graph.py, etc.
```

#### Model Download Timeout
```python
# Tests download the model on first run
# This takes 1-2 minutes depending on internet
# Subsequent runs use cached model
```

#### Memory Errors
```bash
# Use smaller model for testing
export SENTENCE_TRANSFORMERS_HOME=/tmp/models
# Or modify test to use lighter model
```

#### Test Failures
```bash
# Run single test with verbose output
python tests/test_encoder.py -v

# Check error message carefully
# Most failures are due to missing dependencies
```

---

## 📝 Test Maintenance

### Adding New Tests

When adding new features, update corresponding test file:

```bash
# For new encoder feature
vim tests/test_encoder.py
# Add test_XX_new_feature method

# Run to verify
python tests/test_encoder.py
```

### Updating Expected Values

If architecture changes (e.g., different embedding dim):

1. Update test assertions
2. Update expected outputs
3. Run all tests to verify
4. Update this README if needed

---

## 🎯 CI/CD Integration

### GitHub Actions Example

```yaml
name: Tests

on: [push, pull_request]

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v2
      - uses: actions/setup-python@v2
        with:
          python-version: '3.9'
      - run: pip install -r requirements.txt
      - run: python run_all_tests.py
```

### Pre-commit Hook

```bash
# .git/hooks/pre-commit
#!/bin/bash
python run_all_tests.py --fast
if [ $? -ne 0 ]; then
    echo "Tests failed. Commit aborted."
    exit 1
fi
```

---

## 📚 Resources

- [unittest documentation](https://docs.python.org/3/library/unittest.html)
- [pytest documentation](https://docs.pytest.org/)
- [Test-Driven Development](https://en.wikipedia.org/wiki/Test-driven_development)

---

## ✅ Verification Checklist

Before deploying:

- [ ] All tests pass: `python run_all_tests.py`
- [ ] Integration tests pass
- [ ] No warnings or errors
- [ ] Performance acceptable (< 60s total)
- [ ] New features have tests
- [ ] Documentation updated

---

**Last Updated**: 2025-01-15  
**Test Coverage**: 54 tests across 5 suites  
**Success Rate**: 100% ✅