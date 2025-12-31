import numpy as np
from typing import Dict, Tuple, Any, List, Optional
import math

# Optional torch import; operate with numpy if unavailable
try:
    import torch  # type: ignore
    TORCH_AVAILABLE = True
except Exception:
    torch = None  # type: ignore
    TORCH_AVAILABLE = False

# Import Triton Kernels (Optional)
try:
    from . import triton_kernels
    TRITON_AVAILABLE = triton_kernels.check_triton_availability()
except ImportError:
    triton_kernels = None
    TRITON_AVAILABLE = False

class ResonanceCalculator:
    """
    Advanced resonance calculation with educational context awareness and adaptive weights (Brain Plasticity).
    """
    
    def __init__(self, config: Dict[str, Any] = None):
        self.config = config or {}
        
        # Initialize weights (Plasticity: these can change)
        # Default weights sum to 1.0
        default_weights = {
            'conceptual_similarity': 0.35,
            'harmonic_match': 0.30,
            'temporal_proximity': 0.15,
            'pedagogical_alignment': 0.10,
            'content_compatibility': 0.10
        }
        self.weights = self.config.get('weights', default_weights)
        
        # Learning parameters
        self.learning_rate = self.config.get('learning_rate', 0.05)
        
        # Configuration
        self.harmonic_threshold = self.config.get('harmonic_threshold', 0.1)
        self.temporal_decay_days = self.config.get('temporal_decay_days', 7.0)
        
        # Pedagogical relationship strengths
        self.pedagogical_relationships = {
            'prerequisite': 0.9,
            'reinforcement': 0.8,
            'application': 0.7,
            'example': 0.6,
            'extension': 0.5,
            'contrast': 0.4,
            'review': 0.3
        }
        
        # Content type compatibility
        self.content_compatibility = {
            'theory': {'exercise': 0.8, 'example': 0.7, 'definition': 0.9},
            'exercise': {'theory': 0.8, 'solution': 0.9, 'example': 0.6},
            'solution': {'exercise': 0.9, 'theory': 0.6},
            'example': {'theory': 0.7, 'exercise': 0.6},
            'definition': {'theory': 0.9, 'example': 0.5}
        }
    
    def calculate_resonance(self,
                            signature1: Dict[str, Any],
                            signature2: Dict[str, Any],
                            metadata1: Dict[str, Any] = None,
                            metadata2: Dict[str, Any] = None) -> Dict[str, Any]:
        """Compute full resonance metrics and return a structured dict."""
        if metadata1 is None:
            metadata1 = signature1.get('metadata', {})
        if metadata2 is None:
            metadata2 = signature2.get('metadata', {})
        
        # Convert inputs
        sig1_raw = signature1.get('signature', signature1.get('embedding'))
        sig2_raw = signature2.get('signature', signature2.get('embedding'))
        freq1_raw = signature1.get('frequencies', signature1.get('frequency_profile'))
        freq2_raw = signature2.get('frequencies', signature2.get('frequency_profile'))
        
        sig1 = self._to_array(sig1_raw)
        sig2 = self._to_array(sig2_raw)
        freq1 = self._to_array(freq1_raw)
        freq2 = self._to_array(freq2_raw)
        
        # Component scores
        conceptual_sim = self._calculate_conceptual_similarity(sig1, sig2)
        harmonic_match = self._calculate_harmonic_match(freq1, freq2)
        temporal_proximity = self._calculate_temporal_proximity(metadata1, metadata2)
        pedagogical_alignment = self._calculate_pedagogical_alignment(metadata1, metadata2)
        content_compatibility = self._calculate_content_compatibility(metadata1, metadata2)
        
        # Weighted Strength Calculation
        # Normalize weights sum to 1.0 just in case
        total_weight = sum(self.weights.values())
        if total_weight > 0:
            norm_weights = {k: v / total_weight for k, v in self.weights.items()}
        else:
            norm_weights = self.weights # Should not happen if initialized correctly
        
        strength = (
            norm_weights.get('conceptual_similarity', 0.35) * conceptual_sim +
            norm_weights.get('harmonic_match', 0.30) * harmonic_match +
            norm_weights.get('temporal_proximity', 0.15) * temporal_proximity +
            norm_weights.get('pedagogical_alignment', 0.10) * pedagogical_alignment +
            norm_weights.get('content_compatibility', 0.10) * content_compatibility
        )
        
        strength = self._apply_nonlinear_scaling(strength)
        strength = max(0.0, min(1.0, strength))
        
        components = {
            'conceptual_similarity': float(conceptual_sim),
            'harmonic_match': float(harmonic_match),
            'temporal_proximity': float(temporal_proximity),
            'pedagogical_alignment': float(pedagogical_alignment),
            'content_compatibility': float(content_compatibility)
        }
        
        # Type classification (heuristic)
        resonance_type = self.classify_resonance_type({
            'strength': strength,
            'semantic_score': float(conceptual_sim),
            'frequency_score': float(harmonic_match),
            'temporal_score': float(temporal_proximity),
            'components': components
        })
        
        return {
            'strength': float(strength),
            'semantic_score': float(conceptual_sim),
            'frequency_score': float(harmonic_match),
            'temporal_score': float(temporal_proximity),
            'type': resonance_type,
            'components': components
        }

    def adjust_weights(self, 
                      signature1: Dict[str, Any], 
                      signature2: Dict[str, Any], 
                      user_feedback: float):
        """
        Adjust weights based on user feedback (Brain Plasticity).
        
        Args:
            signature1: First item signature
            signature2: Second item signature
            user_feedback: Float 0.0 (bad connection) to 1.0 (perfect connection)
        """
        # Calculate current resonance to see "why" we made the connection
        resonance = self.calculate_resonance(signature1, signature2)
        current_strength = resonance['strength']
        components = resonance['components']
        
        # Error: Difference between what user wants (feedback) and what we calculated
        error = user_feedback - current_strength
        
        # Update weights
        # Gradient descent step: weight += learning_rate * error * input_score
        for name, score in components.items():
            if name in self.weights:
                change = self.learning_rate * error * score
                self.weights[name] += change
                
                # Ensure non-negative
                self.weights[name] = max(0.01, self.weights[name])
        
        # Renormalize weights to sum to 1.0
        total = sum(self.weights.values())
        if total > 0:
            for k in self.weights:
                self.weights[k] /= total
                
        # print(f"Updated weights: {self.weights}") # Optional logging

    def get_weights(self) -> Dict[str, float]:
        """Returns the current weights of the resonance components."""
        return self.weights.copy()

    def set_weights(self, new_weights: Dict[str, float]):
        """Sets new weights for the resonance components."""
        total = sum(new_weights.values())
        if total <= 0:
            raise ValueError("Weights must sum to > 0")
        
        self.weights = {k: v / total for k, v in new_weights.items()}

    def classify_resonance_type(self, resonance: Dict[str, Any]) -> str:
        """Classify resonance type based on component scores."""
        sem = float(resonance.get('semantic_score', 0.0))
        freq = float(resonance.get('frequency_score', 0.0))
        temp = float(resonance.get('temporal_score', 0.0))
        strength = float(resonance.get('strength', 0.0))
        components = resonance.get('components', {})
        content_compat = float(components.get('content_compatibility', resonance.get('content_compatibility', 0.0)))
        
        if strength >= 0.8 and sem >= 0.75 and freq >= 0.7:
            return 'reinforcement'
        if sem >= 0.75 and content_compat >= 0.7:
            return 'application'
        if sem >= 0.7 and freq >= 0.65:
            return 'example'
        if sem >= 0.7 and temp < 0.3:
            return 'review'
        if sem >= 0.6 and freq >= 0.6 and strength >= 0.6:
            return 'extension'
        # If none match strongly, default based on semantic strength
        if sem >= 0.8:
            return 'prerequisite'
        if sem >= 0.5:
            return 'contrast'
        return 'unknown'
    
    def _to_array(self, x) -> np.ndarray:
        """Convert inputs to numpy float32 arrays."""
        if TORCH_AVAILABLE and isinstance(x, torch.Tensor):  # type: ignore
            return x.detach().cpu().numpy().astype(np.float32)
        if isinstance(x, np.ndarray):
            return x.astype(np.float32)
        if isinstance(x, list):
            return np.asarray(x, dtype=np.float32)
        # Handle None or other types gracefully if possible, or raise
        if x is None:
            return np.array([], dtype=np.float32)
        raise TypeError(f"Unsupported data type for array conversion: {type(x)}")
    
    def _calculate_conceptual_similarity(self, sig1, sig2) -> float:
        """Calculate enhanced conceptual similarity (numpy implementation)."""
        if sig1.size == 0 or sig2.size == 0:
            return 0.0
        a = sig1.flatten()
        b = sig2.flatten()
        # Cosine similarity
        denom = (np.linalg.norm(a) * np.linalg.norm(b)) or 1e-8
        cos_sim = float(np.dot(a, b) / denom)
        # Magnitude similarity
        norm1 = float(np.linalg.norm(a))
        norm2 = float(np.linalg.norm(b))
        magnitude_similarity = 1.0 - abs(norm1 - norm2) / max(norm1, norm2, 1e-8)
        combined_sim = 0.7 * cos_sim + 0.3 * magnitude_similarity
        return max(0.0, combined_sim)
    
        # Combine correlation and harmonic matching
        combined_harmonic = 0.6 * min(harmonic_score, 1.0) + 0.4 * correlation_score
        
        return min(1.0, combined_harmonic)
    
    def _calculate_harmonic_match(self, freq1, freq2) -> float:
        """Calculate harmonic relationships with educational context (Triton Accelerated)"""
        
        # Check for Triton Acceleration
        if TRITON_AVAILABLE and TORCH_AVAILABLE:
            # If inputs are torch tensors and on CUDA, use Triton
            if isinstance(freq1, torch.Tensor) and isinstance(freq2, torch.Tensor):
                if freq1.is_cuda and freq2.is_cuda:
                    return triton_kernels.calculate_harmonic_triton(freq1, freq2)
        
        # Fallback to NumPy implementation
        freq1_np = self._to_array(freq1).flatten()
        freq2_np = self._to_array(freq2).flatten()
        
        if freq1_np.size == 0 or freq2_np.size == 0:
            return 0.0
            
        harmonic_score = 0.0
        harmonic_ratios = [0.5, 0.67, 1.0, 1.5, 2.0, 3.0]
        
        # Frequency band correlations
        if len(freq1_np) > 1 and len(freq2_np) > 1:
            correlation = np.corrcoef(freq1_np, freq2_np)[0, 1]
            if np.isnan(correlation):
                correlation = 0.0
        else:
            correlation = 0.0
        
        correlation_score = max(0.0, (correlation + 1) / 2)  # Convert to 0-1
        
        # Harmonic ratio matching
        ratio_matches = 0
        for i in range(len(freq1_np)):
            for j in range(len(freq2_np)):
                if freq1_np[i] < self.harmonic_threshold or freq2_np[j] < self.harmonic_threshold:
                    continue
                    
                ratio = freq1_np[i] / (freq2_np[j] + 1e-8)
                
                for target_ratio in harmonic_ratios:
                    if abs(ratio - target_ratio) < 0.15:
                        strength = min(freq1_np[i], freq2_np[j])
                        harmonic_score += strength * 0.2
                        ratio_matches += 1
                        break
        
        # Normalize by number of possible matches
        if len(freq1_np) > 0 and len(freq2_np) > 0:
            harmonic_score = harmonic_score / (len(freq1_np) * len(freq2_np) * 0.1)
        
        # Combine correlation and harmonic matching
        combined_harmonic = 0.6 * min(harmonic_score, 1.0) + 0.4 * correlation_score
        
        return min(1.0, combined_harmonic)
    
    def _calculate_temporal_proximity(self, meta1: Dict, meta2: Dict) -> float:
        """Calculate temporal resonance with educational context"""
        time1 = meta1.get('timestamp')
        time2 = meta2.get('timestamp')
        
        if not time1 or not time2:
            return 0.5  # Neutral if no temporal data
        
        # Handle different timestamp formats
        if isinstance(time1, str):
            # Parse ISO format string
            from datetime import datetime
            try:
                time1 = datetime.fromisoformat(time1.replace('Z', '+00:00')).timestamp()
                time2 = datetime.fromisoformat(time2.replace('Z', '+00:00')).timestamp()
            except:
                return 0.5
        elif hasattr(time1, 'timestamp'): # datetime object
            time1 = time1.timestamp()
            time2 = time2.timestamp()
            
        time_diff = abs(time1 - time2)
        
        # Exponential decay with educational context
        decay_constant = self.temporal_decay_days * 24 * 3600  # Convert to seconds
        temporal_proximity = math.exp(-time_diff / decay_constant)
        
        # Boost if same learning session (within 1 hour)
        if time_diff < 3600:
            temporal_proximity = min(1.0, temporal_proximity * 1.2)
        
        return temporal_proximity
    
    def _calculate_pedagogical_alignment(self, meta1: Dict, meta2: Dict) -> float:
        """Calculate pedagogical relationship strength"""
        relationship = meta1.get('pedagogical_relationship') or meta2.get('pedagogical_relationship')
        
        if relationship and relationship in self.pedagogical_relationships:
            return self.pedagogical_relationships[relationship]
        
        # Infer relationship from content and metadata
        inferred_relationship = self._infer_pedagogical_relationship(meta1, meta2)
        return self.pedagogical_relationships.get(inferred_relationship, 0.5)
    
    def _infer_pedagogical_relationship(self, meta1: Dict, meta2: Dict) -> str:
        """Infer pedagogical relationship from metadata"""
        type1 = meta1.get('content_type', 'unknown')
        type2 = meta2.get('content_type', 'unknown')
        
        # Common educational patterns
        if type1 == 'theory' and type2 == 'exercise':
            return 'application'
        elif type1 == 'exercise' and type2 == 'theory':
            return 'application'
        elif type1 == 'example' and type2 in ['theory', 'exercise']:
            return 'example'
        elif type1 == 'definition' and type2 == 'theory':
            return 'prerequisite'
        elif 'review' in str(meta1.get('title', '')).lower() or 'review' in str(meta2.get('title', '')).lower():
            return 'review'
        
        return 'reinforcement'  # Default
    
    def _calculate_content_compatibility(self, meta1: Dict, meta2: Dict) -> float:
        """Calculate content type compatibility"""
        type1 = meta1.get('content_type', 'unknown')
        type2 = meta2.get('content_type', 'unknown')
        
        # Check direct compatibility
        if type1 in self.content_compatibility and type2 in self.content_compatibility[type1]:
            return self.content_compatibility[type1][type2]
        
        # Check reverse compatibility
        if type2 in self.content_compatibility and type1 in self.content_compatibility[type2]:
            return self.content_compatibility[type2][type1]
        
        return 0.5  # Neutral compatibility
    
    def _apply_nonlinear_scaling(self, score: float) -> float:
        """Apply nonlinear scaling to enhance score differentiation"""
        # Sigmoid-like scaling to emphasize differences in mid-range
        if score < 0.3:
            return score * 0.8  # Compress low scores
        elif score > 0.7:
            return 0.7 + (score - 0.7) * 1.3  # Expand high scores
        else:
            return score  # Linear in middle
    
    def find_optimal_learning_path(self, 
                                 current_items: List[Dict[str, Any]], 
                                 target_item: Dict[str, Any],
                                 max_path_length: int = 5) -> List[Tuple[int, float, str]]:
        """
        Find optimal learning path from current items to target
        Returns list of (item_index, resonance_strength, recommendation)
        """
        if not current_items:
            return []
        
        # Calculate resonance with target for all items
        path_candidates = []
        
        for i, item in enumerate(current_items):
            resonance = self.calculate_resonance(item, target_item)
            strength = resonance['strength']
            
            # Generate learning recommendation
            recommendation = self._generate_path_recommendation(strength, item, target_item)
            
            path_candidates.append((i, strength, recommendation))
        
        # Sort by resonance strength
        path_candidates.sort(key=lambda x: x[1], reverse=True)
        
        # Return top candidates
        return path_candidates[:max_path_length]
    
    def _generate_path_recommendation(self, strength: float, source_item: Dict, target_item: Dict) -> str:
        """Generate learning path recommendation"""
        source_type = source_item.get('metadata', {}).get('content_type', 'unknown')
        target_type = target_item.get('metadata', {}).get('content_type', 'unknown')
        
        if strength > 0.8:
            return f"Strong connection: Ready to proceed from {source_type} to {target_type}"
        elif strength > 0.6:
            return f"Good foundation: Review {source_type} before tackling {target_type}"
        elif strength > 0.4:
            return f"Moderate link: Practice with {source_type} to build towards {target_type}"
        else:
            return f"Weak connection: Consider foundational work before {target_type}"
    
    def calculate_group_resonance(self, items: List[Dict[str, Any]]) -> float:
        """Calculate overall resonance within a group of items"""
        if len(items) < 2:
            return 1.0  # Perfect resonance for single item or empty
        
        total_resonance = 0.0
        pair_count = 0
        
        # Calculate average pairwise resonance
        for i in range(len(items)):
            for j in range(i + 1, len(items)):
                resonance = self.calculate_resonance(items[i], items[j])
                total_resonance += resonance['strength']
                pair_count += 1
        
        return total_resonance / pair_count if pair_count > 0 else 0.0

# Factory function
def create_resonance_calculator(config: Dict[str, Any] = None) -> ResonanceCalculator:
    """Create configured resonance calculator"""
    return ResonanceCalculator(config)