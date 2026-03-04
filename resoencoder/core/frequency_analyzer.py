import torch
import torch.nn as nn
import numpy as np
from typing import Dict, List, Any, Tuple
import math

class EducationalFrequencyAnalyzer(nn.Module):
    """
    Analyzes educational content using frequency-based representations
    Simulates harmonic patterns in learning concepts
    """
    
    def __init__(
        self, 
        input_dim: int = 256, 
        num_frequency_bands: int = 64,
        hidden_dim: int = 256,
        num_layers: int = 4,
        dropout: float = 0.1
    ):
        super().__init__()
        self.input_dim = input_dim
        self.num_bands = num_frequency_bands
        self.hidden_dim = hidden_dim
        self.num_layers = num_layers
        self.dropout_rate = dropout
        
        # Neural network to learn educational frequency patterns
        layers = []
        curr_dim = input_dim
        
        for i in range(num_layers - 1):
            layers.extend([
                nn.Linear(curr_dim, hidden_dim),
                nn.LayerNorm(hidden_dim),
                nn.GELU(),
                nn.Dropout(dropout)
            ])
            curr_dim = hidden_dim
            
        layers.append(nn.Linear(curr_dim, num_frequency_bands))
        layers.append(nn.Sigmoid())
        
        self.frequency_net = nn.Sequential(*layers)
        
        # Educational concept bands (Defined as ratios to be resolution-independent)
        ratios = {
            "fundamental": (0.0, 0.1875),
            "procedural": (0.1875, 0.4375),
            "analytical": (0.4375, 0.6875),
            "applicative": (0.6875, 0.875),
            "creative": (0.875, 1.0)
        }
        
        self.concept_bands = {}
        for band, (start, end) in ratios.items():
            start_idx = int(start * num_frequency_bands)
            end_idx = int(end * num_frequency_bands)
            self.concept_bands[band] = list(range(start_idx, end_idx))
        
        # Harmonic relationships for educational concepts
        self.harmonic_ratios = [0.5, 0.67, 1.0, 1.5, 2.0, 3.0]
        
        # mHC Manifold Projection Parameters
        # epsilon controls the "tightness" of the manifold constraint
        # Increased for 128-band stability
        self.manifold_epsilon = 1e-4
        self.manifold_base = nn.Parameter(torch.ones(num_frequency_bands) / num_frequency_bands)
        
    def manifold_projection(self, x: torch.Tensor) -> torch.Tensor:
        """
        mHC-inspired Manifold Projection.
        Ensures the signal stays on a defined educational manifold,
        preventing 'mode collapse' as frequency resolution scales.
        """
        # 1. Identity restoration (Residual shift towards the manifold base)
        # This keeps the signal 'grounded' in the concept space
        residual = 0.5 * (x + self.manifold_base)
        
        # 2. Project onto the educational energy manifold (L2 normalization constrained)
        # This ensures the 'Identity Mapping' property of residual connections is preserved
        norm = torch.norm(residual, p=2, dim=-1, keepdim=True) + self.manifold_epsilon
        projected = residual / norm
        
        return projected

    def forward(self, embeddings: torch.Tensor) -> torch.Tensor:
        """
        Convert embeddings to educational frequency patterns with mHC stabilization.
        """
        # Standard HC generation
        raw_frequencies = self.frequency_net(embeddings)
        
        # Apply Manifold Constraint (mHC)
        # This ensures that deep/wide educational networks remain stable
        stable_frequencies = self.manifold_projection(raw_frequencies)
        
        return stable_frequencies
    
    def _to_numpy(self, data: Any) -> np.ndarray:
        """Helper to convert torch.Tensor or list to numpy.ndarray safely."""
        if isinstance(data, np.ndarray):
            return data
        try:
            if torch is not None and torch.is_tensor(data):
                return data.detach().cpu().numpy()
        except:
            pass
        return np.array(data)

    def analyze_educational_profile(self, frequencies: Any) -> Dict[str, Any]:
        """Analyze the educational profile from frequency patterns"""
        freq_np = self._to_numpy(frequencies)
        
        if len(freq_np.shape) > 1:
            freq_np = freq_np.mean(axis=0)
        
        # Calculate energy in each educational concept band
        band_energies = {}
        total_energy = 0.0
        
        for band_name, band_indices in self.concept_bands.items():
            band_energy = float(np.sum(freq_np[band_indices]))
            band_energies[band_name] = band_energy
            total_energy += band_energy
        
        # Normalize energies
        if total_energy > 0:
            normalized_energies = {
                band: float(energy / total_energy)
                for band, energy in band_energies.items()
            }
        else:
            normalized_energies = {band: 0.0 for band in band_energies}
        
        # Determine primary learning type
        primary_type = max(normalized_energies.items(), key=lambda x: x[1])[0]
        
        # Calculate difficulty estimate
        difficulty_weights = {
            'fundamental': 0.2,
            'procedural': 0.4, 
            'analytical': 0.7,
            'applicative': 0.6,
            'creative': 0.9
        }
        
        difficulty = float(sum(
            energy * difficulty_weights[band] 
            for band, energy in normalized_energies.items()
        ))
        
        return {
            'concept_distribution': normalized_energies,
            'primary_learning_type': primary_type,
            'estimated_difficulty': min(difficulty, 1.0),
            'frequency_entropy': float(self._calculate_frequency_entropy(freq_np))
        }
    
    def _calculate_frequency_entropy(self, frequencies: np.ndarray) -> float:
        """Calculate entropy of frequency distribution (measure of complexity)"""
        # Normalize frequencies to probability distribution
        freq_sum = float(np.sum(frequencies))
        if freq_sum < 1e-8:
            return 0.0
        
        prob_dist = frequencies / (freq_sum + 1e-10)
        # Avoid exact zeros for log
        prob_dist = np.clip(prob_dist, 1e-10, 1.0)
        
        # Calculate Shannon entropy
        entropy = -float(np.sum(prob_dist * np.log(prob_dist)))
        
        # Normalize to 0-1 range
        max_entropy = float(np.log(len(frequencies)))
        return float(entropy / max_entropy) if max_entropy > 1e-8 else 0.0
    
    def calculate_educational_harmony(self, freq1: Any, freq2: Any) -> Dict[str, float]:
        """Calculate harmonic relationships between two educational frequency patterns"""
        freq1_np = self._to_numpy(freq1).flatten()
        freq2_np = self._to_numpy(freq2).flatten()
        
        harmonic_scores = {}
        total_harmony = 0.0
        
        for i in range(len(freq1_np)):
            for j in range(len(freq2_np)):
                if freq1_np[i] < 0.1 or freq2_np[j] < 0.1:
                    continue
                    
                ratio = freq1_np[i] / (freq2_np[j] + 1e-8)
                
                # Check for harmonic relationships
                for target_ratio in self.harmonic_ratios:
                    if abs(ratio - target_ratio) < 0.15:
                        strength = min(freq1_np[i], freq2_np[j])
                        
                        # Different harmonic types for educational content
                        if target_ratio in [0.5, 2.0]:
                            harmonic_type = "foundational"
                        elif target_ratio in [0.67, 1.5]:
                            harmonic_type = "progressive" 
                        else:
                            harmonic_type = "complex"
                            
                        harmonic_scores[f"harmony_{i}_{j}"] = {
                            'strength': strength,
                            'type': harmonic_type,
                            'ratio': target_ratio
                        }
                        
                        total_harmony += strength * 0.3
                        break
        
        return {
            'total_harmony_score': min(total_harmony, 1.0),
            'harmonic_relationships': harmonic_scores,
            'complementarity': self._calculate_complementarity(freq1_np, freq2_np)
        }
    
    def _calculate_complementarity(self, freq1: np.ndarray, freq2: np.ndarray) -> float:
        """Calculate how well two frequency patterns complement each other"""
        # High complementarity when one has strengths where the other has weaknesses
        complementarity = 0.0
        
        for band_name, band_indices in self.concept_bands.items():
            band1_strength = np.mean(freq1[band_indices])
            band2_strength = np.mean(freq2[band_indices])
            
            # Complementarity is high when one is strong and the other is weak
            strength_diff = abs(band1_strength - band2_strength)
            complementarity += strength_diff * 0.2
        
        return min(complementarity, 1.0)
    
    def generate_learning_recommendation(self, current_profile: Dict, target_profile: Dict) -> Dict[str, Any]:
        """Generate learning recommendations based on frequency analysis"""
        current_energies = current_profile['concept_distribution']
        target_energies = target_profile['concept_distribution']
        
        gaps = {}
        recommendations = []
        
        # Calculate gaps for each concept band
        for band in self.concept_bands.keys():
            gap = target_energies.get(band, 0) - current_energies.get(band, 0)
            if gap > 0.1:  # Significant gap
                gaps[band] = gap
                
                # Generate specific recommendations
                if band == 'fundamental':
                    recommendations.append("Review basic definitions and core concepts")
                elif band == 'procedural':
                    recommendations.append("Practice step-by-step problem solving")
                elif band == 'analytical':
                    recommendations.append("Work on analytical thinking and proofs")
                elif band == 'applicative':
                    recommendations.append("Focus on practical applications and examples")
                elif band == 'creative':
                    recommendations.append("Challenge yourself with open-ended problems")
        
        return {
            'identified_gaps': gaps,
            'recommendations': recommendations,
            'priority_level': 'high' if any(gap > 0.3 for gap in gaps.values()) else 'medium',
            'estimated_effort': sum(gaps.values()) * 10  # Arbitrary effort units
        }

# Test the frequency analyzer
if __name__ == "__main__":
    analyzer = EducationalFrequencyAnalyzer()
    
    # Test with sample frequencies
    test_frequencies = torch.rand(64)
    profile = analyzer.analyze_educational_profile(test_frequencies)
    
    print("Educational Profile Analysis:")
    for key, value in profile.items():
        print(f"  {key}: {value}")