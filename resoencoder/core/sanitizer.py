import re
import unicodedata
from typing import Optional

class PedagogicalSanitizer:
    """Hardened sanitizer for pedagogical text. 
    Handles mojibake, encoding artifacts, and low-quality data filters.
    """
    
    def __init__(self, min_length: int = 200):
        self.min_length = min_length
        # Regex for common mojibake/encoding artifacts
        self.artifact_pattern = re.compile(r'[ÃÂâ€œâ€â€™Â©Â®â„¢â€¢]')

    def clean(self, text: str) -> str:
        """Deep clean text artifacts."""
        if not text:
            return ""
            
        # Normalize unicode
        text = unicodedata.normalize('NFKC', text)
        
        # Fix common encoding artifacts
        # Example: Ã© -> é
        text = text.encode('latin1', errors='ignore').decode('utf-8', errors='ignore')
        
        # Remove remaining non-printable characters
        text = "".join(ch for ch in text if unicodedata.category(ch)[0] != "C")
        
        return text.strip()

    def is_valid(self, text: str) -> bool:
        """Validate if text is high-quality for RAG/Training."""
        if len(text) < self.min_length:
            return False
            
        # Simple entropy check: if too many artifacts remain, reject
        artifact_count = len(self.artifact_pattern.findall(text))
        if artifact_count > 10: # Threshold for "Noise"
            return False
            
        return True

# Singleton instance
sanitizer = PedagogicalSanitizer()
