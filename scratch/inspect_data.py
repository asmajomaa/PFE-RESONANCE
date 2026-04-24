import polars as pl
import os

path = r"c:\Users\ROG\OneDrive\resonance_engin\resonance_engin\data\processed\resonance_v1.parquet"
if os.path.exists(path):
    df = pl.read_parquet(path)
    print(f"Row count: {len(df)}")
    print(f"Columns: {df.columns}")
    print(df.head())
else:
    print(f"File not found: {path}")
