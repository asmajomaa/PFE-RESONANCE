
"""
core/triton_kernels.py

Triton-accelerated kernels for Resonance Engine.
Implements the O(N x M) harmonic interval matching on GPU.
"""

import sys
import torch
from typing import Tuple, Optional

try:
    import triton  # type: ignore
    import triton.language as tl  # type: ignore
    TRITON_AVAILABLE = True
except ImportError:
    TRITON_AVAILABLE = False
    # Define dummy functions to avoid import errors when Triton is missing
    def jit(func): return func

# Ratios: 0.5, 0.67, 1.0, 1.5, 2.0, 3.0
# We will encode these into the kernel constant memory or simply iterate
# For simplicity in this kernel, we check a fixed set of ratios.
HARMONIC_RATIOS = [0.5, 0.6666, 1.0, 1.5, 2.0, 3.0]
TOLERANCE = 0.15

if TRITON_AVAILABLE:
    @triton.jit
    def harmonic_match_kernel(
        freq1_ptr, freq2_ptr, output_ptr,
        n_bands,
        BLOCK_SIZE: tl.constexpr
    ):
        """
        Calculates harmonic resonance between two frequency profiles.
        Each program instance computes one part of the match sum.
        Ideally launched with 1 block per pair comparison or reduction within block.
        
        For simplicity, this kernel is designed to run 1 instance per PAIR of vectors,
        calculating the entire interaction sum.
        Input: freq1 [N], freq2 [N]
        Output: score [1]
        """
        # Load the frequency bands
        # We iterate through all pairs (i, j)
        
        # Accumulator for the score
        total_score = 0.0
        match_count = 0.0
        
        # Load frequency data into registers (if small enough) or Iterate
        # Since N=64 is small, we can iterate.
        
        for i in range(n_bands):
            f1 = tl.load(freq1_ptr + i)
            
            # Filter low signal
            if f1 < 0.1:
                continue
                
            for j in range(n_bands):
                f2 = tl.load(freq2_ptr + j)
                
                if f2 < 0.1:
                    continue
                    
                # Calculate Ratio
                ratio = f1 / (f2 + 1e-8)
                
                # Check Harmonic Ratios manually (unrolled loop)
                # 0.5
                if tl.abs(ratio - 0.5) < 0.15:
                    strength = tl.minimum(f1, f2)
                    total_score += strength * 0.2
                    match_count += 1.0
                # 0.67
                elif tl.abs(ratio - 0.6666) < 0.15:
                    strength = tl.minimum(f1, f2)
                    total_score += strength * 0.2
                    match_count += 1.0
                # 1.0
                elif tl.abs(ratio - 1.0) < 0.15:
                    strength = tl.minimum(f1, f2)
                    total_score += strength * 0.2
                    match_count += 1.0
                # 1.5
                elif tl.abs(ratio - 1.5) < 0.15:
                    strength = tl.minimum(f1, f2)
                    total_score += strength * 0.2
                    match_count += 1.0
                # 2.0
                elif tl.abs(ratio - 2.0) < 0.15:
                    strength = tl.minimum(f1, f2)
                    total_score += strength * 0.2
                    match_count += 1.0
                # 3.0
                elif tl.abs(ratio - 3.0) < 0.15:
                    strength = tl.minimum(f1, f2)
                    total_score += strength * 0.2
                    match_count += 1.0
        
        # Normalize (rough approximation of the python logic)
        # Python: score / (len(f1) * len(f2) * 0.1) -> score / (N*N*0.1)
        norm_factor = n_bands * n_bands * 0.1
        final_score = total_score / norm_factor
        
        tl.store(output_ptr, final_score)

def calculate_harmonic_triton(freq1: torch.Tensor, freq2: torch.Tensor) -> float:
    """
    Wrapper to call the Triton kernel.
    Input tensors must be on GPU.
    """
    if not TRITON_AVAILABLE:
        return 0.0
        
    if not freq1.is_cuda or not freq2.is_cuda:
        return 0.0
        
    n_bands = freq1.shape[0]
    output = torch.zeros(1, device=freq1.device, dtype=torch.float32)
    
    # Grid size 1 because we process the whole vector pair in one kernel
    # (Not efficient for massive batching, but fine for single pair optimization)
    grid = (1,)
    
    harmonic_match_kernel[grid](
        freq1, freq2, output,
        n_bands,
        BLOCK_SIZE=64 # Not strictly used in the loop logic above
    )
    
    return float(output[0])

def check_triton_availability():
    return TRITON_AVAILABLE
