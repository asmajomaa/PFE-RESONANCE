"""
One-time pre-fetch of PaddleOCR inference models into the PaddleX cache.

Why this exists: this network does TLS interception, so PaddleX's built-in
downloader fails certificate verification against every model hoster (BOS,
HuggingFace, AIStudio, ModelScope). We mirror the project's established
`verify=False` pattern (same as supabase_factory / the LLM SSL bypass) to fetch
the model tarballs once and extract them where PaddleOCR looks for local models.

After this runs, PaddleOCR finds the models locally and never hits the network.

Run:  .venv/Scripts/python scripts/prefetch_paddle_models.py
"""
from __future__ import annotations

import io
import os
import sys
import tarfile
from pathlib import Path

import httpx

BOS_BASE = "https://paddle-model-ecology.bj.bcebos.com/paddlex/official_inference_model/paddle3.0.0"

# Minimal PP-OCRv5 pipeline: text detection + text recognition only.
# (Doc-orientation / unwarping / textline-orientation are disabled in paddle_ocr.py.)
MODELS = [
    # v6 medium: what PaddleOCR 3.7 loads by default for en text detection + recognition.
    # These are the models paddle_ocr.py actually uses (with enable_mkldnn=False).
    "PP-OCRv6_medium_det",
    "PP-OCRv6_medium_rec",
    # Formula recognition (image equation -> LaTeX), used by doc_structure.py.
    "PP-FormulaNet-S",
]

CACHE_DIR = Path(os.path.expanduser("~")) / ".paddlex" / "official_models"


def fetch_and_extract(model: str) -> None:
    target = CACHE_DIR / model
    if target.exists() and any(target.iterdir()):
        print(f"[skip] {model} already present at {target}")
        return

    url = f"{BOS_BASE}/{model}_infer.tar"
    print(f"[get ] {model} <- {url}")
    with httpx.Client(verify=False, follow_redirects=True, timeout=120) as client:
        resp = client.get(url)
        resp.raise_for_status()
        data = resp.content
    print(f"[ok  ] downloaded {len(data)} bytes, extracting...")

    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(data)) as tar:
        tar.extractall(CACHE_DIR)

    # The tar may extract to "<model>_infer/" or "<model>/". Normalize to "<model>/".
    if not target.exists():
        alt = CACHE_DIR / f"{model}_infer"
        if alt.exists():
            alt.rename(target)
    print(f"[done] {model} -> {target}")


def main() -> int:
    print(f"PaddleX model cache: {CACHE_DIR}")
    for m in MODELS:
        try:
            fetch_and_extract(m)
        except Exception as e:
            print(f"[FAIL] {m}: {e}")
            return 1
    print("All models present.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
