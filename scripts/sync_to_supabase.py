"""
scripts/sync_to_supabase.py

Synchronizes local SOTA multimodal metadata and vectors to Supabase.
Bridges the 'Laptop Hosting' with 'Supabase Linking' architecture.
"""

import os
import json
import asyncio
from pathlib import Path
from typing import List, Dict, Any
import numpy as np # type: ignore
from supabase import create_client, Client # type: ignore
from pydantic import SecretStr, ConfigDict, Field # type: ignore
try:
    from pydantic_settings import BaseSettings # type: ignore
except ImportError:
    from pydantic import BaseSettings # type: ignore

class SupabaseConfig(BaseSettings):
    url: str = os.getenv("SUPABASE_URL", "")
    key: SecretStr = os.getenv("SUPABASE_SERVICE_KEY", "")
    
    model_config = ConfigDict(env_prefix="RESONANCE_")

async def sync_dataset(supabase: Client, dataset_path: Path):
    """Sync a specific dataset manifest to Supabase."""
    manifest_path = dataset_path / "manifest.json"
    if not manifest_path.exists():
        print(f"Manifest not found: {manifest_path}")
        return

    with open(manifest_path, 'r') as f:
        manifest = json.load(f)

    # In a real scenario, we'd iterate over the data files
    # and generate embeddings/metadata for each record.
    # This is a stub for the sync logic.
    print(f"Syncing dataset: {manifest.get('dataset_key')}")
    
    # Example batch upsert
    # data = [
    #     {
    #         "node_id": "tablet_001",
    #         "content": "Example table content...",
    #         "embedding": [0.1, 0.2, ...],
    #         "local_path": "/path/to/image.png",
    #         "metadata": {"source": "tablet", "type": "table"}
    #     }
    # ]
    # supabase.table("resonance_documents").upsert(data).execute()

async def main():
    config = SupabaseConfig()
    if not config.url or not config.key:
        print("Missing SUPABASE_URL or RESONANCE_SUPABASE_SERVICE_KEY")
        return

    supabase: Client = create_client(config.url, config.key.get_secret_value())
    
    data_dir = Path("./data/sota_multimodal")
    if not data_dir.exists():
        print(f"Data directory not found: {data_dir}")
        return

    for dataset_dir in data_dir.iterdir():
        if dataset_dir.is_dir():
            await sync_dataset(supabase, dataset_dir)

if __name__ == "__main__":
    asyncio.run(main())
