import torch
import torch.nn as nn
from transformers import AutoTokenizer, AutoModel
from sentence_transformers import SentenceTransformer
from typing import Dict, List, Any, Optional
import numpy as np

class TextEncoder(nn.Module):
    """
    Specialized text encoder for educational content
    Handles theory, exercises, solutions, and student responses
    """
    
    def __init__(self, model_name: str = 'sentence-transformers/all-MiniLM-L6-v2'):
        super().__init__()
        self.model_name = model_name
        
        print(f"📥 Loading text model: {model_name}")
        try:
            self.model = SentenceTransformer(model_name)
            self.embedding_dim = self.model.get_sentence_embedding_dimension()
        except Exception as e:
            print(f"❌ Failed to load {model_name}: {e}")
            # Fallback to BERT
            self.model = None
            self.tokenizer = AutoTokenizer.from_pretrained('bert-base-uncased')
            self.bert_model = AutoModel.from_pretrained('bert-base-uncased')
            self.embedding_dim = 768
        
        print(f"✅ Text encoder initialized with dim: {self.embedding_dim}")
    
    def forward(self, texts: List[str], content_type: str = 'theory') -> torch.Tensor:
        """Encode batch of texts"""
        if self.model is not None:
            # Use sentence-transformers
            with torch.no_grad():
                embeddings = self.model.encode(
                    texts, 
                    convert_to_tensor=True,
                    show_progress_bar=False,
                    batch_size=32
                )
            return embeddings
        else:
            # Use BERT fallback
            return self._encode_with_bert(texts)
    
    def _encode_with_bert(self, texts: List[str]) -> torch.Tensor:
        """Fallback encoding using BERT"""
        inputs = self.tokenizer(
            texts, 
            return_tensors='pt', 
            padding=True, 
            truncation=True, 
            max_length=512
        )
        
        with torch.no_grad():
            outputs = self.bert_model(**inputs)
        
        # Use mean pooling
        embeddings = self._mean_pooling(outputs, inputs['attention_mask'])
        return embeddings
    
    def _mean_pooling(self, model_output, attention_mask):
        """Mean pooling for BERT embeddings"""
        token_embeddings = model_output.last_hidden_state
        input_mask_expanded = attention_mask.unsqueeze(-1).expand(token_embeddings.size()).float()
        sum_embeddings = torch.sum(token_embeddings * input_mask_expanded, 1)
        sum_mask = torch.clamp(input_mask_expanded.sum(1), min=1e-9)
        return sum_embeddings / sum_mask
    
    def encode_single(self, text: str, content_type: str = 'theory') -> torch.Tensor:
        """Encode single text"""
        return self.forward([text], content_type).squeeze(0)
    
    def get_embedding_dim(self) -> int:
        """Get embedding dimension"""
        return self.embedding_dim

# Factory function
def create_text_encoder(model_name: str = None) -> TextEncoder:
    """Create text encoder with optional model specification"""
    if model_name is None:
        model_name = 'sentence-transformers/all-MiniLM-L6-v2'
    return TextEncoder(model_name)