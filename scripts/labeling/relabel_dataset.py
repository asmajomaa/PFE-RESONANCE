
import pandas as pd
import numpy as np
import torch
from pathlib import Path
import sys
import os

# Add current dir to path
sys.path.append(os.getcwd())

from resoencoder.core.encoder import ResonanceEncoder, DocumentInput, EncoderConfig

def relabel():
    print("🎨 Re-labeling dataset with High-Contrast Cognitive Projections...")
    
    # 1. Load the existing boring dataset
    df = pd.read_parquet('educational_dataset_labeled.parquet')
    
    # 2. Initialize the Sharp Encoder
    config = EncoderConfig(device="cuda", batch_size=32)
    encoder = ResonanceEncoder(config=config)
    
    # 3. Re-calculate labels for each text
    text_col = 'text_prompt' if 'text_prompt' in df.columns else 'text'
    texts = df[text_col].tolist()
    
    # We use encode_documents which uses the sharp CSP
    new_data = []
    chunk_size = 500
    
    for i in range(0, len(texts), chunk_size):
        chunk_texts = texts[i : i + chunk_size]
        docs = [DocumentInput(text=t) for t in chunk_texts]
        sigs = encoder.encode_documents(docs, show_progress=False)
        for sig in sigs:
            new_data.append({
                'fundamental': sig.concept_distribution['fundamental'],
                'procedural': sig.concept_distribution['procedural'],
                'analytical': sig.concept_distribution['analytical'],
                'applicative': sig.concept_distribution['applicative'],
                'creative': sig.concept_distribution['creative'],
                'difficulty': sig.difficulty,
                'primary_concept': sig.primary_concept
            })
        print(f"   Processed {min(i + chunk_size, len(texts))}/{len(texts)}...")

    # 4. Update the dataframe
    new_df = pd.DataFrame(new_data)
    for col in new_df.columns:
        df[col] = new_df[col].values
        
    # 5. Save the High-Contrast dataset
    df.to_parquet('educational_dataset_labeled.parquet')
    print("✅ Dataset re-labeled successfully! Ready for High-Contrast training.")

if __name__ == "__main__":
    relabel()
