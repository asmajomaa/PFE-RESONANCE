import torch
import torch.nn as nn
from transformers import AutoTokenizer, AutoModel
from sentence_transformers import SentenceTransformer
from typing import Dict, List, Any, Optional, Union
import numpy as np
from datetime import datetime

from .frequency_analyzer import EducationalFrequencyAnalyzer
from ..utils.text_processor import EducationalTextProcessor

class ResonanceEncoder(nn.Module):
    """
    Main Resonance Encoder for educational content
    Transforms multimodal educational materials into resonance signatures
    """
    
    def __init__(self, 
                 text_model_name: str = 'sentence-transformers/all-MiniLM-L6-v2',
                 resonance_dim: int = 256,
                 num_frequency_bands: int = 64,
                 device: str = 'cpu'):
        super().__init__()
        
        self.resonance_dim = resonance_dim
        self.num_frequency_bands = num_frequency_bands
        self.device = device
        
        print("🔄 Initializing Resonance Encoder...")
        
        # Initialize processors
        self.text_processor = EducationalTextProcessor()
        
        # Load pre-trained models
        print("📥 Loading pre-trained models...")
        self.text_model = SentenceTransformer(text_model_name)
        text_embedding_dim = self.text_model.get_sentence_embedding_dimension()
        
        # Projection networks for different content types
        self.theory_projection = self._create_projection_network(text_embedding_dim, resonance_dim)
        self.exercise_projection = self._create_projection_network(text_embedding_dim, resonance_dim)
        self.solution_projection = self._create_projection_network(text_embedding_dim, resonance_dim)
        
        # Frequency analyzer
        self.frequency_analyzer = EducationalFrequencyAnalyzer(
            input_dim=resonance_dim,
            num_frequency_bands=num_frequency_bands
        )
        
        # Resonance memory for contextual encoding
        self.resonance_memory = []
        self.max_memory_size = 50
        
        # Content type mappings
        self.content_type_projections = {
            'theory': self.theory_projection,
            'exercise': self.exercise_projection, 
            'solution': self.solution_projection,
            'example': self.theory_projection,
            'definition': self.theory_projection
        }
        
        print(f"✅ Resonance Encoder initialized:")
        print(f"   - Resonance dimension: {resonance_dim}")
        print(f"   - Frequency bands: {num_frequency_bands}")
        print(f"   - Device: {device}")
    
    def _create_projection_network(self, input_dim: int, output_dim: int) -> nn.Module:
        """Create projection network for specific content type"""
        return nn.Sequential(
            nn.Linear(input_dim, 512),
            nn.LayerNorm(512),
            nn.GELU(),
            nn.Dropout(0.1),
            nn.Linear(512, output_dim),
            nn.LayerNorm(output_dim)
        )
    
    def encode_educational_content(self, 
                                 content: Union[str, List[str]], 
                                 content_type: str = 'theory',
                                 metadata: Optional[Dict] = None) -> Dict[str, Any]:
        """
        Main encoding function for educational content
        """
        if metadata is None:
            metadata = {}
        
        # Validate content type
        if content_type not in self.content_type_projections:
            content_type = 'theory'  # Default fallback
        
        # Process text content
        if isinstance(content, list):
            content = ' '.join(content)
        
        processed_text = self.text_processor.preprocess_text(content, content_type)
        
        if not processed_text['cleaned_text']:
            return self._create_empty_signature(content_type, metadata)
        
        # Get text embeddings
        with torch.no_grad():
            text_embedding = self.text_model.encode(
                processed_text['cleaned_text'], 
                convert_to_tensor=True,
                show_progress_bar=False
            )
        
        # Project to resonance space using content-specific projection
        projection_net = self.content_type_projections[content_type]
        resonance_signature = projection_net(text_embedding.unsqueeze(0)).squeeze(0)
        
        # Analyze frequencies
        frequencies = self.frequency_analyzer(resonance_signature.unsqueeze(0)).squeeze(0)
        
        # Analyze educational profile
        educational_profile = self.frequency_analyzer.analyze_educational_profile(frequencies)
        
        # Create comprehensive signature
        signature = {
            'signature': resonance_signature,
            'frequencies': frequencies,
            'modality': 'text',
            'content_type': content_type,
            'metadata': {
                **metadata,
                'text_analysis': processed_text,
                'educational_profile': educational_profile,
                'encoding_timestamp': datetime.now().isoformat(),
                'signature_norm': torch.norm(resonance_signature).item(),
                'frequency_norm': torch.norm(frequencies).item()
            }
        }
        
        # Enhance with context if available
        if self.resonance_memory:
            signature = self._enhance_with_context(signature)
        
        # Update resonance memory
        self._update_resonance_memory(signature)
        
        return signature
    
    def encode_lesson(self, 
                     title: str, 
                     content: str, 
                     exercises: List[str] = None,
                     metadata: Optional[Dict] = None) -> Dict[str, Any]:
        """
        Specialized encoding for complete lessons
        """
        if metadata is None:
            metadata = {}
        
        # Encode main lesson content
        lesson_metadata = {
            **metadata,
            'title': title,
            'content_type': 'theory',
            'lesson_specific': True
        }
        
        lesson_signature = self.encode_educational_content(content, 'theory', lesson_metadata)
        
        # Encode exercises if provided
        exercise_signatures = []
        if exercises:
            for i, exercise in enumerate(exercises):
                ex_metadata = {
                    'exercise_index': i,
                    'lesson_title': title,
                    'content_type': 'exercise'
                }
                ex_signature = self.encode_educational_content(exercise, 'exercise', ex_metadata)
                exercise_signatures.append(ex_signature)
        
        # Create lesson structure
        lesson_structure = {
            'lesson_signature': lesson_signature,
            'exercise_signatures': exercise_signatures,
            'total_exercises': len(exercise_signatures),
            'lesson_coherence': self._calculate_lesson_coherence(lesson_signature, exercise_signatures)
        }
        
        return lesson_structure
    
    def encode_student_interaction(self,
                                 student_input: str,
                                 context: Optional[Dict] = None,
                                 question_type: str = 'exercise') -> Dict[str, Any]:
        """
        Encode student responses and interactions
        """
        if context is None:
            context = {}
        
        metadata = {
            'interaction_type': 'student_response',
            'question_type': question_type,
            'context': context,
            'timestamp': datetime.now().isoformat()
        }
        
        signature = self.encode_educational_content(student_input, 'solution', metadata)
        
        # Analyze understanding level if context provides expected answer
        if 'expected_answer' in context:
            expected_sig = self.encode_educational_content(
                context['expected_answer'], 'solution', {'content_type': 'expected'}
            )
            understanding = self._calculate_understanding_level(signature, expected_sig)
            signature['metadata']['understanding_level'] = understanding
            signature['metadata']['feedback_recommendations'] = self._generate_feedback_recommendations(understanding)
        
        return signature
    
    def _calculate_lesson_coherence(self, lesson_sig: Dict, exercise_sigs: List[Dict]) -> float:
        """Calculate how well exercises align with lesson content"""
        if not exercise_sigs:
            return 1.0  # No exercises means perfect coherence by default
        
        coherence_scores = []
        
        for ex_sig in exercise_sigs:
            # Calculate resonance between lesson and each exercise
            resonance = self.calculate_resonance_strength(lesson_sig, ex_sig)
            coherence_scores.append(resonance)
        
        return np.mean(coherence_scores)
    
    def _calculate_understanding_level(self, response_sig: Dict, expected_sig: Dict) -> float:
        """Calculate student understanding level"""
        from .resonance_calculator import ResonanceCalculator
        
        calculator = ResonanceCalculator()
        resonance_strength = calculator.calculate_resonance_strength(response_sig, expected_sig)
        
        # Additional factors for understanding
        response_complexity = response_sig['metadata']['text_analysis']['complexity_score']
        expected_complexity = expected_sig['metadata']['text_analysis']['complexity_score']
        
        # Understanding combines resonance and appropriate complexity
        complexity_match = 1.0 - abs(response_complexity - expected_complexity)
        understanding = resonance_strength * 0.6 + complexity_match * 0.4
        
        return min(1.0, understanding)
    
    def _generate_feedback_recommendations(self, understanding: float) -> List[str]:
        """Generate feedback recommendations based on understanding level"""
        if understanding >= 0.8:
            return ["Excellent understanding!", "Ready for more advanced topics"]
        elif understanding >= 0.6:
            return ["Good grasp of concepts", "Practice with variations"]
        elif understanding >= 0.4:
            return ["Basic understanding achieved", "Review key concepts", "Try more examples"]
        else:
            return ["Needs fundamental review", "Start with simpler examples", "Focus on core definitions"]
    
    def _enhance_with_context(self, signature: Dict[str, Any]) -> Dict[str, Any]:
        """Enhance signature with contextual information from memory"""
        context_signature = torch.zeros_like(signature['signature'])
        context_frequencies = torch.zeros_like(signature['frequencies'])
        
        # Use recent items for context
        recent_items = self.resonance_memory[-3:]  # Last 3 items
        
        for memory_item in recent_items:
            context_signature += memory_item['signature']
            context_frequencies += memory_item['frequencies']
        
        context_signature /= len(recent_items)
        context_frequencies /= len(recent_items)
        
        # Blend with current signature (context-aware encoding)
        blended_signature = {
            'signature': 0.8 * signature['signature'] + 0.2 * context_signature,
            'frequencies': 0.8 * signature['frequencies'] + 0.2 * context_frequencies,
            'modality': signature['modality'],
            'content_type': signature['content_type'],
            'metadata': {
                **signature['metadata'],
                'context_enhanced': True,
                'context_items_used': len(recent_items)
            }
        }
        
        return blended_signature
    
    def _update_resonance_memory(self, signature: Dict[str, Any]):
        """Update resonance memory with new signature"""
        self.resonance_memory.append(signature)
        if len(self.resonance_memory) > self.max_memory_size:
            self.resonance_memory.pop(0)
    
    def _create_empty_signature(self, content_type: str, metadata: Dict) -> Dict[str, Any]:
        """Create empty signature for missing content"""
        return {
            'signature': torch.zeros(self.resonance_dim),
            'frequencies': torch.zeros(self.num_frequency_bands),
            'modality': 'text',
            'content_type': content_type,
            'metadata': {
                **metadata,
                'text_analysis': self.text_processor._create_empty_processing_result(),
                'educational_profile': {},
                'encoding_timestamp': datetime.now().isoformat(),
                'signature_norm': 0.0,
                'frequency_norm': 0.0,
                'empty_signature': True
            }
        }
    
    def calculate_resonance_strength(self, sig1: Dict, sig2: Dict) -> float:
        """Calculate resonance strength between two signatures"""
        from .resonance_calculator import ResonanceCalculator
        calculator = ResonanceCalculator()
        return calculator.calculate_resonance_strength(sig1, sig2)
    
    def clear_memory(self):
        """Clear resonance memory"""
        self.resonance_memory.clear()
    
    def get_memory_stats(self) -> Dict[str, Any]:
        """Get statistics about resonance memory"""
        return {
            'memory_size': len(self.resonance_memory),
            'content_types': [item['content_type'] for item in self.resonance_memory],
            'average_signature_norm': np.mean([
                item['metadata']['signature_norm'] for item in self.resonance_memory
            ]) if self.resonance_memory else 0.0
        }

# Factory function for easy creation
def create_resonance_encoder(resonance_dim: int = 256, 
                           frequency_bands: int = 64,
                           device: str = 'cpu') -> ResonanceEncoder:
    """Create and return a configured ResonanceEncoder instance"""
    return ResonanceEncoder(
        resonance_dim=resonance_dim,
        num_frequency_bands=frequency_bands,
        device=device
    )