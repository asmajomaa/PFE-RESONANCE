import polars as pl
from pathlib import Path
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("merge_shards")

def merge_shards(shard_dir: str, output_path: str):
    shard_path = Path(shard_dir)
    shards = list(shard_path.glob("shard_*.parquet"))
    
    if not shards:
        logger.error(f"No shards found in {shard_dir}")
        return
    
    logger.info(f"Merging {len(shards)} shards...")
    
    dfs = []
    for s in shards:
        try:
            df = pl.read_parquet(s)
            dfs.append(df)
        except Exception as e:
            logger.warning(f"Failed to read {s}: {e}")
            
    if not dfs:
        logger.error("No valid dataframes found")
        return
        
    master_df = pl.concat(dfs)
    logger.info(f"Total samples: {len(master_df)}")
    
    master_df.write_parquet(output_path)
    logger.info(f"Master dataset saved to {output_path}")

if __name__ == "__main__":
    merge_shards("data/processed/shards", "educational_dataset_production.parquet")
