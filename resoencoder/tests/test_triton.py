
"""
tests/test_triton.py

Verifies that Triton GPU kernel produces same results as CPU/NumPy implementation.
"""

import sys
from pathlib import Path
import numpy as np
import pytest

# Add project root to path
sys.path.append(str(Path(__file__).parent.parent))

from resoencoder.core import resonance_calculator
from resoencoder.core import triton_kernels

try:
    import torch
    TORCH_AVAILABLE = True
except ImportError:
    TORCH_AVAILABLE = False


@pytest.mark.skipif(not TORCH_AVAILABLE, reason="Torch not available")
@pytest.mark.skipif(not triton_kernels.TRITON_AVAILABLE, reason="Triton not available")
@pytest.mark.skipif(not torch.cuda.is_available(), reason="CUDA not available")
def test_triton_numeric_equivalence():
    """
    Test that Triton kernel matches NumPy implementation for harmonic match.
    """
    calc = resonance_calculator.ResonanceCalculator()
    
    # 1. Create random frequency vectors
    # Shape: (64,)
    freq1_valid = np.random.rand(64).astype(np.float32)
    freq2_valid = np.random.rand(64).astype(np.float32)
    
    # Normalize to simulate real data
    freq1_valid /= freq1_valid.max()
    freq2_valid /= freq2_valid.max()
    
    # 2. Run CPU Version (NumPy)
    # Force numpy by passing standard arrays
    cpu_score = calc._calculate_harmonic_match(freq1_valid, freq2_valid)
    
    # 3. Run GPU Version (Triton)
    # Convert to CUDA tensors
    freq1_gpu = torch.tensor(freq1_valid, device='cuda')
    freq2_gpu = torch.tensor(freq2_valid, device='cuda')
    
    gpu_score = calc._calculate_harmonic_match(freq1_gpu, freq2_gpu)
    
    print(f"CPU Score: {cpu_score}")
    print(f"GPU Score: {gpu_score}")
    
    # 4. Assert Equivalence
    # Allow small floating point divergence due to parallel sum order
    assert abs(cpu_score - gpu_score) < 1e-4, f"Mismatch: CPU {cpu_score} vs GPU {gpu_score}"

if __name__ == "__main__":
    if not (TORCH_AVAILABLE and torch.cuda.is_available() and triton_kernels.TRITON_AVAILABLE):
        print("Skipping test: Environment does not support Triton/CUDA")
    else:
        test_triton_numeric_equivalence()
        print("Test passed!")
