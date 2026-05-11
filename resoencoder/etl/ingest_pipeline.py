import argparse
import base64
import io
import json
import logging
import os
import re
import time
import sys
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

import cv2
import imagehash
import numpy as np
import pypdfium2 as pdfium
import polars as pl
import yaml
from datasketch import MinHash, MinHashLSH
from PIL import Image
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from rich.console import Console
from rich.logging import RichHandler

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(message)s",
    datefmt="[%X]",
    handlers=[RichHandler(rich_tracebacks=True)],
)
logger = logging.getLogger("resonance_etl")
console = Console()

# =============================================================================
# CONFIGURATION & MODELS
# =============================================================================

class PipelineSettings(BaseSettings):
    """Global ETL pipeline settings."""
    model_config = SettingsConfigDict(
        env_prefix="RESONANCE_", 
        case_sensitive=False,
        extra='ignore'
    )
    
    config_path: Path = Path("config/production_50k.yaml")
    license_path: Path = Path("config/licenses.json")
    output_dir: Path = Path("data/processed/shards")
    temp_dir: Path = Path("data/tmp")
    hf_token: Optional[SecretStr] = None
    
    quality_gate_strict: bool = True


@dataclass
class Record:
    """A standardized multimodal record."""
    id: str
    modality: str
    image_data: Optional[bytes] = None
    text_prompt: Optional[str] = None
    text_response: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "modality": self.modality,
            "image_data": base64.b64encode(self.image_data).decode("utf-8") if self.image_data else None,
            "text_prompt": self.text_prompt,
            "text_response": self.text_response,
            "metadata": json.dumps(self.metadata),
        }


# =============================================================================
# QUALITY GATES
# =============================================================================

class QualityGate:
    """Automated quality assurance system."""
    
    def __init__(self, config: Dict[str, Any]):
        self.img_cfg = config.get("image", {})
        self.min_res = self.img_cfg.get("min_resolution", [512, 512])
        self.blur_threshold = self.img_cfg.get("max_blur_laplacian", 100.0)
        self.min_text_len = config.get("text", {}).get("min_length", 50)
        
    def validate_image(self, image_bytes: bytes) -> Tuple[bool, str]:
        try:
            nparr = np.frombuffer(image_bytes, np.uint8)
            img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
            if img is None: return False, "Corrupted"
            h, w = img.shape[:2]
            if w < self.min_res[0] or h < self.min_res[1]: return False, f"LowRes {w}x{h}"
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            fm = cv2.Laplacian(gray, cv2.CV_64F).var()
            if fm < self.blur_threshold: return False, "Blurry"
            return True, "OK"
        except Exception as e: return False, f"Error: {e}"

    def validate_text(self, text: str) -> Tuple[bool, str]:
        if not text or len(text) < self.min_text_len: return False, "Short"
        return True, "OK"


# =============================================================================
# PII SCRUBBER
# =============================================================================

class PIIScrubber:
    def __init__(self, entities: Optional[List[str]] = None):
        self.entities = entities or ["EMAIL", "PHONE"]
        self.patterns = {
            "EMAIL": r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+",
            "PHONE": r"(\+\d{1,2}\s)?\(?\d{3}\)?[\s.-]\d{3}[\s.-]\d{4}",
        }
        
    def scrub(self, text: str) -> str:
        if not text: return text
        
        # 0. Protect LaTeX Formulas
        latex_matches = re.findall(r"(\$.*?\$|\$\$.*?\$\$)", text, flags=re.DOTALL)
        for i, match in enumerate(latex_matches):
            text = text.replace(match, f"___LATEX_PROTECTED_{i}___")
            
        # 1. Scrub PII
        for entity, pattern in self.patterns.items():
            text = re.sub(pattern, f"[{entity}]", text)
            
        # 2. Restore LaTeX
        for i, match in enumerate(latex_matches):
            text = text.replace(f"___LATEX_PROTECTED_{i}___", match)
            
        return text


# =============================================================================
# PEDAGOGICAL FILTER
# =============================================================================

class PedagogicalFilter:
    """Scrub non-academic noise (social media talk, administrative fragments)."""
    
    def __init__(self):
        self.noise_patterns = [
            r"thanks for (watching|reading|the video)",
            r"click the link below",
            r"subscribe for more",
            r"follow us on (twitter|facebook|instagram)",
            r"check out my (channel|blog)",
            r"administrative (note|notice):",
            r"this video is sponsored by",
            r"copyright \d{4}",
            
        ]
        
    def clean(self, text: str) -> str:
        if not text: return text
        for pattern in self.noise_patterns:
            text = re.sub(pattern, "", text, flags=re.IGNORECASE)
        return text.strip()


# =============================================================================
# SHARDED INGESTOR
# =============================================================================

class ShardedIngestor:
    """Ingests data into shards to avoid file locks and network-induced data loss."""
    
    def __init__(self, settings: PipelineSettings):
        self.settings = settings
        self.settings.output_dir.mkdir(parents=True, exist_ok=True)
        self.config = self._load_config(settings.config_path)
        self.qa = QualityGate(self.config.get("quality_gates", {}))
        self.scrubber = PIIScrubber()
        self.ped_filter = PedagogicalFilter()
        self.records: List[Dict[str, Any]] = []
        self.quality_buffer: List[Dict[str, Any]] = [] # Soft rejection pool
        self.stats = {"total": 0, "qa_rejected": 0, "passed": 0}
        
    def _load_config(self, path: Path) -> Dict[str, Any]:
        with open(path, "r") as f:
            return yaml.safe_load(f) if path.suffix == ".yaml" else json.load(f)

    def get_max_index(self, source_key: str) -> int:
        """Scan shards to find the highest index processed."""
        max_idx = -1
        for shard in self.settings.output_dir.glob(f"shard_{source_key}_*.parquet"):
            try:
                df = pl.read_parquet(shard, columns=["metadata"])
                idxs = [json.loads(m).get("index", -1) for m in df["metadata"].to_list()]
                if idxs: max_idx = max(max_idx, max(idxs))
            except: continue
        return max_idx

    def process_record(self, rec: Record):
        self.stats["total"] += 1
        
        # 1. Validation Logic: Image
        if rec.image_data:
            ok, _ = self.qa.validate_image(rec.image_data)
            if not ok: 
                self.stats["qa_rejected"] += 1
                self.quality_buffer.append(rec.to_dict())  # Soft rejection
                return
        
        # 2. Validation Logic: Text
        if rec.text_prompt:
            ok, _ = self.qa.validate_text(rec.text_prompt)
            if not ok:
                self.stats["qa_rejected"] += 1
                self.quality_buffer.append(rec.to_dict())  # Soft rejection
                return
            
            # Apply Pedagogical and PII filtering
            rec.text_prompt = self.ped_filter.clean(rec.text_prompt)
            rec.text_prompt = self.scrubber.scrub(rec.text_prompt)
            
            if rec.text_response: 
                rec.text_response = self.ped_filter.clean(rec.text_response)
                rec.text_response = self.scrubber.scrub(rec.text_response)
        elif not rec.image_data:
            # Reject if neither image nor text is present
            self.stats["qa_rejected"] += 1
            self.quality_buffer.append(rec.to_dict())
            return

        # 3. Success Threshold
        self.stats["passed"] += 1
        self.records.append(rec.to_dict())
        
        if len(self.records) >= 50: self.flush(rec.metadata.get("source", "unknown"))

    def flush(self, source_key: str):
        if not self.records: return
        df = pl.DataFrame(self.records)
        shard_id = str(uuid.uuid4())[:8]
        shard_path = self.settings.output_dir / f"shard_{source_key}_{shard_id}.parquet"
        df.write_parquet(shard_path)
        self.records = []
        logger.info(f"Flushed Shard {shard_id}. Processed: {self.stats['total']}, Passed: {self.stats['passed']}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, default="config/production_50k.yaml")
    parser.add_argument("--limit", type=int, default=None, help="Stop after this many records total")
    args = parser.parse_args()
    
    settings = PipelineSettings(config_path=args.config)
    ingestor = ShardedIngestor(settings)
    hf_token = os.getenv("HF_TOKEN")
    total_processed = 0
    
    from datasets import load_dataset
    
    for src_cfg in ingestor.config.get("sources", []):
        if src_cfg.get("source") != "huggingface": continue
        
        source_key = src_cfg["key"]
        max_idx = ingestor.get_max_index(source_key)
        logger.info(f"Source {source_key}: Resuming from index {max_idx + 1}")
        
        # Outer retry loop for network errors
        for attempt in range(100):
            try:
                ds = load_dataset(
                    src_cfg["source_id"], 
                    name=src_cfg.get("config"), 
                    split=src_cfg.get("split", "train"), 
                    streaming=True, 
                    token=hf_token
                )
                for i, item in enumerate(ds):
                    if i <= max_idx: continue
                    if i >= src_cfg.get("target_records", 50000): break
                    if args.limit and total_processed >= args.limit: break
                    
                    mapping = src_cfg.get("field_mapping", {})
                    
                    # Resolve Text Content
                    text_field = mapping.get("text", "text")
                    text_content = item.get(text_field) or item.get("prompt") or item.get("question")
                    
                    # Resolve Response/Solution Content
                    resp_field = mapping.get("response", "response")
                    resp_content = item.get(resp_field) or item.get("label") or item.get("solution") or item.get("explanation")
                    
                    # Resolve Image Data (Support ScienceQA/BloomVQA formats)
                    image_data = item.get("image") or item.get("image_data")
                    if isinstance(image_data, Image.Image):
                        buf = io.BytesIO()
                        image_data.save(buf, format=image_data.format or 'PNG')
                        image_data = buf.getvalue()

                    modality = "image_text" if image_data else "text_only"
                    rec = Record(
                        id=f"{source_key}-{i}",
                        modality=modality,
                        image_data=image_data,
                        text_prompt=text_content,
                        text_response=str(resp_content) if resp_content is not None else None,
                        metadata={
                            "source": source_key, 
                            "index": i,
                            "original_fields": list(item.keys())
                        }
                    )
                    ingestor.process_record(rec)
                    max_idx = i # Update local max index
                    total_processed += 1
                if args.limit and total_processed >= args.limit: break
                break # Finished source
            except Exception as e:
                logger.error(f"Error on attempt {attempt}: {e}")
                ingestor.flush(source_key)
                time.sleep(10)
    
    ingestor.flush("final")
    logger.info("Ingestion Session Complete.")


if __name__ == "__main__":
    main()
