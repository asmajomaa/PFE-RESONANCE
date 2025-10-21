"""
models/model_loader.py

Handles downloading and caching of pre-trained models.
Ensures models are available before encoding operations.
"""

import os
from pathlib import Path
from sentence_transformers import SentenceTransformer
from typing import Optional, Dict
import torch


class ModelLoader:
    """Manage pre-trained model downloads and caching."""
    
    # Recommended models for different use cases
    RECOMMENDED_MODELS = {
        'mvp_fast': 'all-MiniLM-L6-v2',           # 384 dims, very fast, good for MVP
        'mvp_quality': 'paraphrase-MiniLM-L6-v2', # 384 dims, better paraphrasing
        'production': 'all-mpnet-base-v2',         # 768 dims, high quality
        'multilingual': 'distiluse-base-multilingual-cased-v2',  # French support
        'code': 'microsoft/codebert-base',         # For code/TPs
    }
    
    def __init__(self, cache_dir: Optional[str] = None):
        """
        Initialize model loader.
        
        Args:
            cache_dir: Directory to cache models (None = use default)
        """
        if cache_dir:
            self.cache_dir = Path(cache_dir)
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            os.environ['SENTENCE_TRANSFORMERS_HOME'] = str(self.cache_dir)
        else:
            self.cache_dir = None
        
        self.loaded_models: Dict[str, SentenceTransformer] = {}
        
        print(f"ModelLoader initialized")
        if self.cache_dir:
            print(f"  Cache directory: {self.cache_dir}")
    
    def load_text_model(self, 
                       model_name: str = 'all-MiniLM-L6-v2', 
                       device: str = None) -> SentenceTransformer:
        """
        Load sentence transformer model.
        
        Args:
            model_name: HuggingFace model name or alias
            device: 'cuda', 'cpu', or None (auto-detect)
            
        Returns:
            Loaded SentenceTransformer model
        """
        # Check if alias
        if model_name in self.RECOMMENDED_MODELS:
            actual_model = self.RECOMMENDED_MODELS[model_name]
            print(f"Using recommended model '{model_name}' → {actual_model}")
            model_name = actual_model
        
        # Check if already loaded
        cache_key = f"{model_name}_{device}"
        if cache_key in self.loaded_models:
            print(f"✓ Model '{model_name}' already loaded (from cache)")
            return self.loaded_models[cache_key]
        
        # Determine device
        if device is None:
            device = 'cuda' if torch.cuda.is_available() else 'cpu'
        
        print(f"Loading text model: {model_name}")
        print(f"  Device: {device}")
        
        # Check if model exists locally
        if not self.check_model_exists(model_name):
            print(f"  ⏳ Downloading model (first time only, ~90MB)...")
            print(f"  This may take a minute depending on your internet speed...")
        else:
            print(f"  ✓ Model found in cache")
        
        try:
            model = SentenceTransformer(model_name, device=device)
            self.loaded_models[cache_key] = model
            
            print(f"✓ Model loaded successfully")
            print(f"  Embedding dimension: {model.get_sentence_embedding_dimension()}")
            print(f"  Max sequence length: {model.max_seq_length}")
            
            return model
            
        except Exception as e:
            print(f"✗ Error loading model: {str(e)}")
            print(f"\nTroubleshooting:")
            print(f"  1. Check internet connection")
            print(f"  2. Try a different model: {self.RECOMMENDED_MODELS['mvp_fast']}")
            print(f"  3. Clear cache: rm -rf ~/.cache/torch/sentence_transformers/")
            raise
    
    def list_recommended_models(self):
        """Print list of recommended models for different use cases."""
        print("\n" + "=" * 70)
        print("  RECOMMENDED MODELS FOR RESOLEARN")
        print("=" * 70)
        
        print("\n🚀 For MVP (Fast & Lightweight):")
        print(f"  • all-MiniLM-L6-v2         384 dims, very fast, 90MB")
        print(f"    Usage: ModelLoader().load_text_model('mvp_fast')")
        print(f"  • paraphrase-MiniLM-L6-v2  384 dims, good paraphrasing, 90MB")
        print(f"    Usage: ModelLoader().load_text_model('mvp_quality')")
        
        print("\n⚡ For Production (Better Quality):")
        print(f"  • all-mpnet-base-v2        768 dims, high quality, 420MB")
        print(f"    Usage: ModelLoader().load_text_model('production')")
        print(f"  • paraphrase-mpnet-base-v2 768 dims, best overall, 420MB")
        
        print("\n🌍 For Multilingual (French/Arabic support):")
        print(f"  • distiluse-base-multilingual-cased-v2  512 dims, 50+ languages")
        print(f"    Usage: ModelLoader().load_text_model('multilingual')")
        print(f"  • paraphrase-multilingual-mpnet-base-v2 768 dims, best quality")
        
        print("\n💻 For Code (TPs/Programming exercises):")
        print(f"  • microsoft/codebert-base  768 dims, trained on code")
        print(f"    Usage: ModelLoader().load_text_model('code')")
        
        print("\n💡 Recommendation for ResoLearn MVP:")
        print(f"  Start with: 'all-MiniLM-L6-v2' (fast, good quality, small)")
        print(f"  Upgrade to: 'all-mpnet-base-v2' (better quality for production)")
        print("=" * 70 + "\n")
    
    def check_model_exists(self, model_name: str) -> bool:
        """
        Check if model is already downloaded.
        
        Args:
            model_name: Model name to check
            
        Returns:
            True if model exists locally
        """
        try:
            # Get cache folder
            import sentence_transformers
            cache_folder = sentence_transformers.util.get_cache_folder()
            
            # Model folder name (replace / with _)
            model_folder = model_name.replace('/', '_')
            model_path = Path(cache_folder) / model_folder
            
            return model_path.exists()
        except Exception:
            return False
    
    def get_model_info(self, model_name: str):
        """
        Get information about a model.
        
        Args:
            model_name: Model name
        """
        print(f"\n{'=' * 70}")
        print(f"  MODEL INFO: {model_name}")
        print('=' * 70)
        
        # Check if it's an alias
        if model_name in self.RECOMMENDED_MODELS:
            actual_name = self.RECOMMENDED_MODELS[model_name]
            print(f"Alias: {model_name} → {actual_name}")
            model_name = actual_name
        
        # Check if loaded
        cache_key = f"{model_name}_None"
        if cache_key in self.loaded_models:
            model = self.loaded_models[cache_key]
            print(f"\nStatus: ✓ LOADED")
            print(f"Embedding dimension: {model.get_sentence_embedding_dimension()}")
            print(f"Max sequence length: {model.max_seq_length}")
            print(f"Device: {model.device}")
        else:
            print(f"\nStatus: Not loaded in memory")
        
        # Check if downloaded
        exists = self.check_model_exists(model_name)
        print(f"Downloaded: {'✓ Yes' if exists else '✗ No (will download on first use)'}")
        
        # Estimate size
        sizes = {
            'all-MiniLM-L6-v2': '90 MB',
            'paraphrase-MiniLM-L6-v2': '90 MB',
            'all-mpnet-base-v2': '420 MB',
            'distiluse-base-multilingual-cased-v2': '500 MB',
            'microsoft/codebert-base': '500 MB'
        }
        
        if model_name in sizes:
            print(f"Estimated size: {sizes[model_name]}")
        
        print('=' * 70 + "\n")
    
    def preload_models(self, model_list: list = None):
        """
        Pre-load multiple models.
        
        Args:
            model_list: List of model names (uses defaults if None)
        """
        if model_list is None:
            model_list = ['mvp_fast']  # Default for MVP
        
        print(f"\n⏳ Pre-loading {len(model_list)} model(s)...")
        
        for model_name in model_list:
            print(f"\n{'─' * 70}")
            try:
                self.load_text_model(model_name)
                print(f"✓ {model_name} ready")
            except Exception as e:
                print(f"✗ {model_name} failed: {e}")
        
        print(f"\n✅ Pre-loading complete: {len(self.loaded_models)} model(s) loaded\n")
    
    def clear_cache(self):
        """Clear loaded models from memory."""
        count = len(self.loaded_models)
        self.loaded_models.clear()
        print(f"✓ Cleared {count} model(s) from memory")
    
    def get_cache_size(self) -> str:
        """
        Get total size of cached models.
        
        Returns:
            Human-readable size string
        """
        try:
            import sentence_transformers
            cache_folder = Path(sentence_transformers.util.get_cache_folder())
            
            if not cache_folder.exists():
                return "0 MB"
            
            total_size = sum(
                f.stat().st_size 
                for f in cache_folder.rglob('*') 
                if f.is_file()
            )
            
            # Convert to MB
            size_mb = total_size / (1024 * 1024)
            
            if size_mb > 1024:
                return f"{size_mb / 1024:.2f} GB"
            else:
                return f"{size_mb:.2f} MB"
            
        except Exception:
            return "Unknown"
    
    def cleanup_cache(self):
        """
        Remove all downloaded models from cache.
        WARNING: This will require re-downloading models.
        """
        try:
            import sentence_transformers
            import shutil
            
            cache_folder = Path(sentence_transformers.util.get_cache_folder())
            
            if not cache_folder.exists():
                print("No cache to clean")
                return
            
            size_before = self.get_cache_size()
            
            print(f"⚠️  WARNING: This will delete all cached models ({size_before})")
            confirm = input("Type 'yes' to confirm: ")
            
            if confirm.lower() == 'yes':
                shutil.rmtree(cache_folder)
                print(f"✓ Cache cleaned (freed {size_before})")
                print("Models will be re-downloaded on next use")
            else:
                print("Cleanup cancelled")
                
        except Exception as e:
            print(f"✗ Error cleaning cache: {e}")


# Example usage and testing
if __name__ == "__main__":
    print("=" * 70)
    print("  MODEL LOADER DEMO")
    print("=" * 70)
    
    # Initialize loader
    loader = ModelLoader()
    
    # Show recommended models
    loader.list_recommended_models()
    
    # Load default model for MVP
    print("\n" + "=" * 70)
    print("  LOADING MVP MODEL")
    print("=" * 70)
    
    model = loader.load_text_model('mvp_fast')
    
    # Test encoding
    print("\n" + "=" * 70)
    print("  TESTING ENCODING")
    print("=" * 70)
    
    test_texts = [
        "Graph algorithms are important in computer science",
        "BFS explores vertices level by level",
        "The weather is sunny today"
    ]
    
    embeddings = model.encode(test_texts)
    print(f"\n✓ Encoded {len(test_texts)} texts")
    print(f"  Embedding shape: {embeddings.shape}")
    print(f"  Sample embedding (first 5 values): {embeddings[0][:5]}")
    
    # Get model info
    loader.get_model_info('mvp_fast')
    
    # Show cache size
    print(f"Total cache size: {loader.get_cache_size()}")
    
    print("\n" + "=" * 70)
    print("  DEMO COMPLETE")
    print("=" * 70)
    print("\n💡 Tips:")
    print("  • Use 'mvp_fast' for quick development")
    print("  • Upgrade to 'production' for better quality")
    print("  • Models are cached (only downloaded once)")
    print("  • Cache location: ~/.cache/torch/sentence_transformers/")
    print()