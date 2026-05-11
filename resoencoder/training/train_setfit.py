"""
resoencoder/training/train_setfit.py

This script replaces the broken synthetic training pipeline.
It uses the SetFit (Sentence Transformer Fine-tuning) framework to teach 
our base encoder (all-MiniLM-L6-v2) how to recognize Bloom's Taxonomy 
using a small subset of the Monash expert dataset.

Execution time: ~10 minutes on CPU.
"""

import os
import pandas as pd
import numpy as np
from datasets import Dataset
import logging

try:
    from setfit import SetFitModel, Trainer, TrainingArguments
except ImportError:
    print("Error: setfit not installed. Please run: pip install setfit")
    exit(1)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Mappings from Bloom's Taxonomy to Resonance Bands
BAND_MAP = {
    "Remember": "fundamental",
    "Understand": "fundamental",
    "Apply": "procedural",
    "Analyze": "analytical",
    "Evaluate": "applicative",
    "Create": "creative"
}

def load_and_format_data(csv_path: str, samples_per_class: int = 150) -> Dataset:
    """Loads the Monash CSV and formats it into (text, label) pairs for SetFit."""
    logger.info(f"Loading data from {csv_path}...")
    df = pd.read_csv(csv_path)
    
    formatted_data = []
    blooms_cols = ["Remember", "Understand", "Apply", "Analyze", "Evaluate", "Create"]
    
    for _, row in df.iterrows():
        text = str(row["Learning_outcome"]).strip()
        if not text or text == "nan":
            continue
            
        # Find which Bloom's level is marked '1' or '1.0'
        for col in blooms_cols:
            if pd.notna(row[col]) and str(row[col]).strip() in ["1", "1.0", "True", "1.00"]:
                resonance_band = BAND_MAP[col]
                formatted_data.append({"text": text, "label": resonance_band})
                break # Take the first matching label

    mapped_df = pd.DataFrame(formatted_data)
    logger.info(f"Total valid samples extracted: {len(mapped_df)}")
    
    # We only need a tiny amount of data for SetFit (Few-Shot)
    # Group by label and sample
    sampled_df = mapped_df.groupby('label').apply(
        lambda x: x.sample(n=min(len(x), samples_per_class), random_state=42)
    ).reset_index(drop=True)
    
    logger.info(f"Sampled down to {len(sampled_df)} items for rapid Few-Shot training.")
    print(sampled_df["label"].value_counts())
    
    return Dataset.from_pandas(sampled_df)

def train_setfit_model():
    """Trains the SetFit model and saves it to disk."""
    csv_path = "data/raw/pedagogical/monash_edm2022_bloom_taxonomy.csv"
    if not os.path.exists(csv_path):
        logger.error(f"Dataset not found at {csv_path}")
        return
        
    dataset = load_and_format_data(csv_path, samples_per_class=50)
    
    # Split into train and test
    train_test = dataset.train_test_split(test_size=0.2, seed=42)
    train_dataset = train_test['train']
    test_dataset = train_test['test']
    
    # Load the base model we want to upgrade
    base_model_name = "sentence-transformers/all-MiniLM-L6-v2"
    logger.info(f"Loading base model: {base_model_name}")
    
    model = SetFitModel.from_pretrained(
        base_model_name,
        labels=["fundamental", "procedural", "analytical", "applicative", "creative"]
    )
    
    args = TrainingArguments(
        batch_size=16,
        num_epochs=1,
        evaluation_strategy="epoch",
        save_strategy="epoch",
        load_best_model_at_end=True,
    )
    
    logger.info("🚀 Starting SetFit contrastive training...")
    trainer = Trainer(
        model=model,
        args=args,
        train_dataset=train_dataset,
        eval_dataset=test_dataset,
        metric="accuracy"
    )
    
    trainer.train()
    
    metrics = trainer.evaluate()
    logger.info(f"✅ Training complete. Final Metrics: {metrics}")
    
    output_dir = "models/setfit_resonance_v1"
    os.makedirs(output_dir, exist_ok=True)
    model.save_pretrained(output_dir)
    logger.info(f"💾 Upgraded model saved to {output_dir}")

if __name__ == "__main__":
    train_setfit_model()
