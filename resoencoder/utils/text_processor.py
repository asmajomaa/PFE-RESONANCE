"""
Educational Text Processor for Resonance Engine
"""

import re
import string
from typing import Dict, List, Any

class EducationalTextProcessor:
    """
    Processes educational text for resonance encoding
    """
    
    def __init__(self):
        self.stopwords = set(['the', 'and', 'is', 'in', 'to', 'of', 'a', 'for', 'with', 'on', 'that', 'this'])
    
    def preprocess_text(self, text: str, content_type: str = 'theory') -> Dict[str, Any]:
        """
        Preprocess text for encoding
        
        Args:
            text: Input text
            content_type: Type of content (theory, exercise, solution)
            
        Returns:
            Dict with processed text information
        """
        if not text or not text.strip():
            return self._create_empty_processing_result()
        
        # Clean text
        cleaned_text = self._clean_text(text)
        
        # Split into sentences
        sentences = self._split_sentences(cleaned_text)
        
        # Extract keywords
        keywords = self._extract_keywords(cleaned_text)
        
        # Calculate complexity
        complexity_score = self._calculate_complexity(cleaned_text)
        
        return {
            'cleaned_text': cleaned_text,
            'sentences': sentences,
            'keywords': keywords,
            'complexity_score': complexity_score,
            'content_type': content_type,
            'word_count': len(cleaned_text.split())
        }
    
    def _clean_text(self, text: str) -> str:
        """Clean and normalize text"""
        # Convert to lowercase
        text = text.lower()
        
        # Remove extra whitespace
        text = re.sub(r'\s+', ' ', text)
        
        # Remove special characters but keep sentence punctuation
        text = re.sub(r'[^\w\s\.\,\?\!]', '', text)
        
        return text.strip()
    
    def _split_sentences(self, text: str) -> List[str]:
        """Split text into sentences"""
        # Simple sentence splitting
        sentences = re.split(r'(?<=[.!?])\s+', text)
        return [s.strip() for s in sentences if s.strip()]
    
    def _extract_keywords(self, text: str) -> List[str]:
        """Extract educational keywords from text"""
        words = text.split()
        # Remove stopwords and short words
        keywords = [word for word in words if word not in self.stopwords and len(word) > 3]
        # Return most frequent keywords
        return keywords[:10]
    
    def _calculate_complexity(self, text: str) -> float:
        """Calculate text complexity score (0-1)"""
        words = text.split()
        if not words:
            return 0.0
        
        # Simple complexity based on average word length
        avg_word_length = sum(len(word) for word in words) / len(words)
        
        # Normalize to 0-1 range (assuming average word length between 3-10)
        complexity = (avg_word_length - 3) / 7
        return max(0.0, min(1.0, complexity))
    
    def _create_empty_processing_result(self) -> Dict[str, Any]:
        """Create empty result for empty input"""
        return {
            'cleaned_text': '',
            'sentences': [],
            'keywords': [],
            'complexity_score': 0.0,
            'content_type': 'unknown',
            'word_count': 0
        }