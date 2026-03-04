import polars as pl
import sys
import io

def main():
    # Fix encoding for Windows console
    if sys.platform == 'win32':
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
    
    path = 'educational_dataset_calibrated.parquet'
    try:
        df = pl.read_parquet(path)
        print(f"Dataset Shape: {df.shape}")
        print(f"\nSchema:\n{df.schema}")
        
        if "label_rejected" in df.columns:
            print("\nLabel Rejection Stats:")
            print(df.select(pl.col("label_rejected")).to_series().value_counts())
        
        print("\nSource Stats:")
        print(df.select(pl.col("source")).to_series().value_counts())
        
        print("\nMetadata (First Row):")
        print(df.select("metadata").head(1).to_dicts())
        
        print("\nSample Labels (First 3):")
        cols_to_show = ["id", "labels", "label_confidence"]
        available_cols = [c for c in cols_to_show if c in df.columns]
        print(df.select(available_cols).head(3).to_dicts())
        
        # Check for extracted content
        if "table_count" in df.columns:
            print(f"\nTotal Tables: {df.select(pl.col('table_count')).sum().item()}")
        if "image_count" in df.columns:
            print(f"Total Images: {df.select(pl.col('image_count')).sum().item()}")
            
    except Exception as e:
        print(f"Error reading parquet: {e}")

if __name__ == "__main__":
    main()