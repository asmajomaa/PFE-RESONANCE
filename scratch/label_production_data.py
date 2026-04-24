import polars as pl
import torch
from pathlib import Path
import sys
import logging
from tqdm import tqdm

# Add project root to path
sys.path.append(str(Path(__file__).parent.parent))

from resoencoder.core.encoder import ResonanceEncoder, DocumentInput

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("label_production_data")

def label_data(input_path: str, output_path: str):
    logger.info(f"Loading raw production data from {input_path}...")
    df = pl.read_parquet(input_path)
    logger.info(f"Loaded {len(df)} samples.")
    
    # Initialize Encoder (CSP mode)
    # We set frequency_analyzer=None to trigger CSP logic in encode_documents
    encoder = ResonanceEncoder(device='cuda', frequency_analyzer=None)
    
    # Process in batches to avoid memory blowup
    batch_size = 64
    all_labels = []
    all_difficulties = []
    
    texts = df["text_prompt"].to_list()
    
    logger.info("Generating Pedagogical Labels via CSP...")
    for i in tqdm(range(0, len(texts), batch_size)):
        batch_texts = texts[i:i+batch_size]
        # Truncate text to fit Pydantic limits (100k)
        docs = [DocumentInput(text=t[:99000] if t else "") for t in batch_texts]
        
        # This triggers the internal CSP logic in encoder.py
        signatures = encoder.encode_documents(docs, show_progress=False)
        
        for sig in signatures:
            all_labels.append(sig.concept_distribution)
            all_difficulties.append(sig.difficulty)
            
    # Convert labels list of dicts to columns
    label_df = pl.DataFrame(all_labels)
    
    # Merge back horizontally
    df = pl.concat([df, label_df], how="horizontal")
    df = df.with_columns([
        pl.Series("difficulty", all_difficulties)
    ])
    
    logger.info(f"Saving labeled dataset to {output_path}...")
    df.write_parquet(output_path)
    logger.info("Done.")

if __name__ == "__main__":
    label_data("educational_dataset_production.parquet", "educational_dataset_labeled.parquet")
