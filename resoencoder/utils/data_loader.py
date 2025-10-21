import json
import pickle
import pandas as pd
from typing import Dict, List, Any, Optional, Union
import os
from pathlib import Path

class EducationalDataLoader:
    """
    Data loader for educational content and resonance data
    """
    
    def __init__(self, data_dir: str = "./data"):
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
    
    def save_resonance_data(self, data: Dict[str, Any], filename: str) -> bool:
        """Save resonance data to JSON file"""
        try:
            filepath = self.data_dir / f"{filename}.json"
            
            # Convert tensors to lists for JSON serialization
            serializable_data = self._make_serializable(data)
            
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(serializable_data, f, indent=2, ensure_ascii=False)
            
            print(f"✅ Resonance data saved: {filepath}")
            return True
            
        except Exception as e:
            print(f"❌ Error saving data: {e}")
            return False
    
    def load_resonance_data(self, filename: str) -> Optional[Dict[str, Any]]:
        """Load resonance data from JSON file"""
        try:
            filepath = self.data_dir / f"{filename}.json"
            
            with open(filepath, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            print(f"✅ Resonance data loaded: {filepath}")
            return data
            
        except Exception as e:
            print(f"❌ Error loading data: {e}")
            return None
    
    def save_embeddings(self, embeddings: Dict[str, Any], filename: str) -> bool:
        """Save embeddings using pickle for tensor preservation"""
        try:
            filepath = self.data_dir / f"{filename}.pkl"
            
            with open(filepath, 'wb') as f:
                pickle.dump(embeddings, f)
            
            print(f"✅ Embeddings saved: {filepath}")
            return True
            
        except Exception as e:
            print(f"❌ Error saving embeddings: {e}")
            return False
    
    def load_embeddings(self, filename: str) -> Optional[Dict[str, Any]]:
        """Load embeddings from pickle file"""
        try:
            filepath = self.data_dir / f"{filename}.pkl"
            
            with open(filepath, 'rb') as f:
                embeddings = pickle.load(f)
            
            print(f"✅ Embeddings loaded: {filepath}")
            return embeddings
            
        except Exception as e:
            print(f"❌ Error loading embeddings: {e}")
            return None
    
    def _make_serializable(self, data: Any) -> Any:
        """Convert non-serializable objects to serializable formats"""
        if isinstance(data, dict):
            return {k: self._make_serializable(v) for k, v in data.items()}
        elif isinstance(data, list):
            return [self._make_serializable(item) for item in data]
        elif hasattr(data, 'tolist'):  # numpy arrays and torch tensors
            return data.tolist()
        elif hasattr(data, 'detach'):  # torch tensors
            return data.detach().numpy().tolist()
        else:
            return data
    
    def export_to_csv(self, data: List[Dict[str, Any]], filename: str) -> bool:
        """Export resonance data to CSV for analysis"""
        try:
            filepath = self.data_dir / f"{filename}.csv"
            
            # Flatten nested structures
            flattened_data = []
            for item in data:
                flat_item = self._flatten_dict(item)
                flattened_data.append(flat_item)
            
            df = pd.DataFrame(flattened_data)
            df.to_csv(filepath, index=False)
            
            print(f"✅ Data exported to CSV: {filepath}")
            return True
            
        except Exception as e:
            print(f"❌ Error exporting to CSV: {e}")
            return False
    
    def _flatten_dict(self, d: Dict[str, Any], parent_key: str = '', sep: str = '_') -> Dict[str, Any]:
        """Flatten nested dictionary"""
        items = []
        for k, v in d.items():
            new_key = f"{parent_key}{sep}{k}" if parent_key else k
            if isinstance(v, dict):
                items.extend(self._flatten_dict(v, new_key, sep=sep).items())
            else:
                items.append((new_key, v))
        return dict(items)
    
    def load_educational_content(self, filepath: str) -> Optional[Dict[str, Any]]:
        """Load educational content from various formats"""
        path = Path(filepath)
        
        if not path.exists():
            print(f"❌ File not found: {filepath}")
            return None
        
        try:
            if path.suffix.lower() == '.json':
                with open(path, 'r', encoding='utf-8') as f:
                    return json.load(f)
            elif path.suffix.lower() == '.txt':
                with open(path, 'r', encoding='utf-8') as f:
                    return {'content': f.read(), 'format': 'text'}
            else:
                print(f"❌ Unsupported file format: {path.suffix}")
                return None
                
        except Exception as e:
            print(f"❌ Error loading file: {e}")
            return None
    
    def get_data_stats(self) -> Dict[str, Any]:
        """Get statistics about stored data"""
        data_files = list(self.data_dir.glob("*.json"))
        embedding_files = list(self.data_dir.glob("*.pkl"))
        
        return {
            'total_data_files': len(data_files),
            'total_embedding_files': len(embedding_files),
            'data_files': [f.name for f in data_files],
            'embedding_files': [f.name for f in embedding_files],
            'data_directory': str(self.data_dir)
        }

# Factory function
def create_data_loader(data_dir: str = "./data") -> EducationalDataLoader:
    return EducationalDataLoader(data_dir)