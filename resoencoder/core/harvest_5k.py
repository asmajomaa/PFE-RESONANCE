"""
Resonance Engine - Mass Harvest Script (v4.2 Agentic Edition)
=============================================================

Orchestrates the generation of 5,000 pedagogical samples using:
1. Agentic RAG (Multi-hop reasoning).
2. Dual-Provider Rotation (Gemini + OpenRouter).
3. Parallel Workers with Adaptive Throttling.
"""

import asyncio
import os
import sys
import json
import time
import hashlib
import pandas as pd
from datetime import datetime
from enum import Enum
from typing import Any, List, Dict
from pathlib import Path
from dotenv import load_dotenv

sys.path.append(str(Path(__file__).parent.parent.parent))

from resoencoder.core.content_generator import ContentGenerator, GenerationConfig

# Robust JSON Encoder for complex pedagogical types
class EnhancedJSONEncoder(json.JSONEncoder):
    def default(self, obj):
        if isinstance(obj, datetime):
            return obj.isoformat()
        if isinstance(obj, Enum):
            return obj.value
        if hasattr(obj, 'model_dump'): # Pydantic v2
            return obj.model_dump()
        if hasattr(obj, 'dict'): # Pydantic v1
            return obj.dict()
        return super().default(obj)

load_dotenv()

# --- Configuration ---
TARGET_SAMPLES = 100  # Scaling up for production
CONCURRENCY = 2
COURSES = [
    "Thermodynamics & Heat Transfer",
    "Control Systems Engineering",
    "Distributed Systems & Cloud Computing",
    "Compiler Design & Formal Languages",
    "Materials Science for Engineers",
    "Deep Learning & Neural Networks",
    "Operating Systems Architecture",
    "Signal Processing & Communications",
    "Quantum Computing & Information",
    "Robotics & Mechatronics",
    "Database Internals & Optimization",
    "Computer Graphics & Physically Based Rendering"
]

BANDS = ["fundamental", "procedural", "analytical", "applicative", "creative"]

async def worker(queue: asyncio.Queue, generator: ContentGenerator, results: List[Dict]):
    """Worker that processes concepts from the queue."""
    while True:
        item = await queue.get()
        try:
            print(f"    [PROCESS] {item['course']} - {item['band']}...")
            result = await generator.generate_exercise(
                text=item['text'],
                band=item['band'],
                difficulty=6.5
            )
            results.append({
                "course": item['course'],
                "band": item['band'],
                "concept": item['text'],
                "exercise": result.to_dict()
            })
            print(f"    [SUCCESS] {item['course']} - {item['band']}")
            
            # Incremental Save
            if len(results) % 5 == 0:
                with open("harvest_results_pilot.json", "w", encoding="utf-8") as f:
                    json.dump(results, f, indent=2, cls=EnhancedJSONEncoder)
                print(f"    [SAVE] Flushed {len(results)} samples to disk.")
                
        except Exception as e:
            print(f"    [ERROR] {item['course']}: {e}")
        finally:
            queue.task_done()
            await asyncio.sleep(3) # Throttle for RPM

async def main():
    print("=" * 70)
    print("RESONANCE ENGINE - MASS HARVEST (PILOT: 50 SAMPLES)")
    print("=" * 70)

    # --- PROVIDER INITIALIZATION (Optimized for Current Quota) ---
    gemini_key = os.getenv("GOOGLE_API_KEY", "").strip()
    
    config = GenerationConfig(
        use_agentic_loop=True, 
        enable_caching=True,
        fallback_providers=[] # No fallbacks needed for this burst
    )
    
    generator = ContentGenerator(
        api_key=gemini_key, 
        provider_type="gemini", 
        model_name="models/gemini-flash-latest",
        config=config
    )
    CONCURRENCY = 1 # Slow but guaranteed to succeed

    # Prepare Queue from Pre-seeded Database (Fail-safe)
    queue = asyncio.Queue()
    import json
    try:
        with open("resoencoder/core/preseeded_concepts.json", "r") as f:
            preseeded = json.load(f)
        print(f"Loading {sum(len(v) for v in preseeded.values())} pre-seeded concepts...")
        for course, concepts in preseeded.items():
            for i, text in enumerate(concepts):
                band = BANDS[i % len(BANDS)]
                await queue.put({"text": text, "band": band, "course": course})
    except Exception as e:
        print(f"Failed to load pre-seeded concepts: {e}. Falling back to API (Paced)...")
        # Fallback to API generation
        from resoencoder.core.concept_generator import ConceptGenerator
        from resoencoder.etl.llm_labeler import OpenRouterProvider
        or_key = os.getenv("OPENROUTER_API_KEY")
        or_config = ProviderConfig(api_key=SecretStr(or_key), model_name="meta-llama/llama-3.2-3b-instruct:free")
        concept_gen = ConceptGenerator(OpenRouterProvider(or_config))
        
        concepts_per_course = TARGET_SAMPLES // len(COURSES)
        for course in COURSES:
            try:
                course_concepts = await concept_gen.generate_concepts(course, count=concepts_per_course)
                for i, text in enumerate(course_concepts):
                    band = BANDS[i % len(BANDS)]
                    await queue.put({"text": text, "band": band, "course": course})
                await asyncio.sleep(5)
            except Exception as ex:
                print(f"    [FAIL] {course}: {ex}")

    print(f"Queue populated with {queue.qsize()} tasks.")
    
    # Start Workers
    results = []
    tasks = []
    for _ in range(CONCURRENCY):
        tasks.append(asyncio.create_task(worker(queue, generator, results)))

    await queue.join()
    
    # Wait for workers to finish
    for t in tasks:
        t.cancel()

    # Save results
    output_file = "harvest_results_pilot.json"
    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)

    print("\n" + "=" * 70)
    print(f"HARVEST COMPLETE: {len(results)}/{TARGET_SAMPLES} samples saved to {output_file}")
    print(f"Stats: {generator.get_statistics()}")
    print("=" * 70)

if __name__ == "__main__":
    asyncio.run(main())
