import torch
import torch.nn as nn
import numpy as np
from typing import Dict, Tuple, Any, List
import math
from scipy.spatial.distance import cosine

class ResonanceCalculator:
    """
    Advanced resonance calculation with educational context awareness
    """
    
    def __init__(self, config: Dict[str, Any] = None):
        self.config = config or {
            'weights': {
                'conceptual_similarity': 0.35,
                'harmonic_match': 0.30,
                'temporal_proximity': 0.15,
                'pedagogical_alignment': 0.20
            },
            'harmonic_threshold': 0.1,
            'temporal_decay_days': 7.0
        }
        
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
    
    def calculate_resonance_strength(self, 
                                   signature1: Dict[str, Any],
                                   signature2: Dict[str, Any],
                                   metadata1: Dict[str, Any] = None,
                                   metadata2: Dict[str, Any] = None) -> float:
        """
        Calculate comprehensive resonance strength between two educational elements
        """
        if metadata1 is None:
            metadata1 = {}
        if metadata2 is None:
            metadata2 = {}
        
        # 1. Conceptual similarity (embedding cosine similarity)
        conceptual_sim = self._calculate_conceptual_similarity(
            signature1['signature'], 
            signature2['signature']
        )
        
        # 2. Harmonic match from frequency analysis
        harmonic_match = self._calculate_harmonic_match(
            signature1['frequencies'],
            signature2['frequencies']
        )
        
        # 3. Temporal proximity
        temporal_proximity = self._calculate_temporal_proximity(
            metadata1, metadata2
        )
        
        # 4. Pedagogical alignment
        pedagogical_alignment = self._calculate_pedagogical_alignment(
            metadata1, metadata2
        )
        
        # 5. Content compatibility
        content_compatibility = self._calculate_content_compatibility(
            metadata1, metadata2
        )
        
        # Weighted combination
        weights = self.config['weights']
        resonance_strength = (
            weights['conceptual_similarity'] * conceptual_sim +
            weights['harmonic_match'] * harmonic_match +
            weights['temporal_proximity'] * temporal_proximity +
            weights['pedagogical_alignment'] * (pedagogical_alignment + content_compatibility) / 2
        )
        
        # Apply nonlinear scaling for stronger differentiation
        resonance_strength = self._apply_nonlinear_scaling(resonance_strength)
        
        return max(0.0, min(1.0, resonance_strength))
    
    def _calculate_conceptual_similarity(self, sig1: torch.Tensor, sig2: torch.Tensor) -> float:
        """Calculate enhanced conceptual similarity"""
        if sig1.dim() > 1:
            sig1 = sig1.flatten()
        if sig2.dim() > 1:
            sig2 = sig2.flatten()
            
        # Cosine similarity
        cos_sim = torch.nn.functional.cosine_similarity(
            sig1.unsqueeze(0), 
            sig2.unsqueeze(0)
        ).item()
        
        # Add magnitude consideration (normalized dot product)
        norm1 = torch.norm(sig1).item()
        norm2 = torch.norm(sig2).item()
        magnitude_similarity = 1.0 - abs(norm1 - norm2) / max(norm1, norm2, 1e-8)
        
        # Combined similarity
        combined_sim = 0.7 * cos_sim + 0.3 * magnitude_similarity
        
        return max(0.0, combined_sim)
    
    def _calculate_harmonic_match(self, freq1: torch.Tensor, freq2: torch.Tensor) -> float:
        """Calculate harmonic relationships with educational context"""
        freq1_np = freq1.detach().numpy().flatten()
        freq2_np = freq2.detach().numpy().flatten()
        
        harmonic_score = 0.0
        harmonic_ratios = [0.5, 0.67, 1.0, 1.5, 2.0, 3.0]
        
        # Frequency band correlations
        correlation = np.corrcoef(freq1_np, freq2_np)[0, 1]
        if np.isnan(correlation):
            correlation = 0.0
        
        correlation_score = max(0.0, (correlation + 1) / 2)  # Convert to 0-1
        
        # Harmonic ratio matching
        ratio_matches = 0
        for i in range(len(freq1_np)):
            for j in range(len(freq2_np)):
                if freq1_np[i] < self.config['harmonic_threshold'] or freq2_np[j] < self.config['harmonic_threshold']:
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
        
        time_diff = abs(time1 - time2)
        
        # Exponential decay with educational context
        # Learning concepts have longer temporal relevance
        decay_constant = self.config['temporal_decay_days'] * 24 * 3600  # Convert to seconds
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
            strength = self.calculate_resonance_strength(
                item, target_item,
                item.get('metadata', {}),
                target_item.get('metadata', {})
            )
            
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
                resonance = self.calculate_resonance_strength(
                    items[i], items[j],
                    items[i].get('metadata', {}),
                    items[j].get('metadata', {})
                )
                total_resonance += resonance
                pair_count += 1
        
        return total_resonance / pair_count if pair_count > 0 else 0.0

# Factory function
def create_resonance_calculator(config: Dict[str, Any] = None) -> ResonanceCalculator:
    """Create configured resonance calculator"""
    return ResonanceCalculator(config)