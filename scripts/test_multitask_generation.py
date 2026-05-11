"""
Resonance Engine: Multi-Task Generation Test Suite
===================================================
Comprehensive evaluation of the engine's generative capabilities across:
  1. Exercise Generation (5 Bloom's levels)
  2. Quiz Generation (multi-format)
  3. Summarization (multi-granularity)

Uses: RAG retrieval from gold_rag_index + ContentGenerator (Gemini) + Pydantic validation.
"""

import asyncio
import json
import logging
import os
import sys
import time
from pathlib import Path
from datetime import datetime
from typing import Dict, Any, List

# Ensure dotenv is loaded before anything else
from dotenv import load_dotenv
load_dotenv()

# Project imports
sys.path.append(str(Path(__file__).parent.parent))

from resoencoder.core.encoder import ResonanceEncoder, EncoderConfig
from resoencoder.core.vectordb_manager import VectorDBManager
from resoencoder.core.content_generator import (
    ContentGenerator, GenerationConfig, ContentType, GenerationResult
)

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    force=True
)
logger = logging.getLogger("multitask_test")

# ---------------------------------------------------------------------------
# Test Input Material
# ---------------------------------------------------------------------------
SOURCE_CONTENT = (
    "The derivative represents the instantaneous rate of change of a function "
    "at a specific point. Geometrically, it corresponds to the slope of the "
    "tangent line to the curve at that point. For a function f(x), the derivative "
    "f'(x) is defined as the limit: f'(x) = lim(h->0) [f(x+h) - f(x)] / h. "
    "Key applications include finding velocity from position, optimizing functions, "
    "and analyzing rates of change in real-world contexts. Common rules include "
    "the power rule, product rule, quotient rule, and chain rule."
)

SOURCE_METADATA = {
    "course": "MATH 101: Calculus I",
    "topic": "Introduction to Derivatives",
    "content_type": "theory",
    "difficulty_level": "intermediate",
    "prerequisites": ["limits", "function notation", "basic algebra"],
    "learning_objectives": [
        "Define the derivative conceptually and formally",
        "Compute derivatives using basic rules",
        "Interpret derivatives in applied contexts"
    ]
}

# ---------------------------------------------------------------------------
# Exercise Specifications (Bloom's Taxonomy Ladder)
# ---------------------------------------------------------------------------
EXERCISE_SPECS = [
    {
        "id": "EX_001",
        "type": "computational",
        "cognitive_level": "fundamental",
        "bloom_verb": "Remembering",
        "prompt_hint": "Apply the power rule to find the derivative of a polynomial function",
        "difficulty": 2.0,
        "estimated_time": 5
    },
    {
        "id": "EX_002",
        "type": "conceptual",
        "cognitive_level": "fundamental",
        "bloom_verb": "Understanding",
        "prompt_hint": "Explain the geometric meaning of the derivative at a point",
        "difficulty": 3.0,
        "estimated_time": 8
    },
    {
        "id": "EX_003",
        "type": "applied",
        "cognitive_level": "applicative",
        "bloom_verb": "Applying",
        "prompt_hint": "Solve a real-world rate-of-change problem using derivatives",
        "difficulty": 5.0,
        "estimated_time": 12
    },
    {
        "id": "EX_004",
        "type": "analytical",
        "cognitive_level": "analytical",
        "bloom_verb": "Analyzing",
        "prompt_hint": "Compare derivatives of related functions and explain the relationship",
        "difficulty": 6.0,
        "estimated_time": 15
    },
    {
        "id": "EX_005",
        "type": "creative",
        "cognitive_level": "creative",
        "bloom_verb": "Creating",
        "prompt_hint": "Design a real-world scenario where derivative-based optimization is essential",
        "difficulty": 8.0,
        "estimated_time": 20
    }
]

# ---------------------------------------------------------------------------
# Quiz Specifications
# ---------------------------------------------------------------------------
QUIZ_SPECS = [
    {
        "id": "QZ_001",
        "format": "multiple_choice",
        "cognitive_level": "fundamental",
        "prompt_hint": "Create a multiple-choice question testing the definition of a derivative",
        "difficulty": 2.0
    },
    {
        "id": "QZ_002",
        "format": "short_answer",
        "cognitive_level": "procedural",
        "prompt_hint": "Create a short-answer question requiring step-by-step derivative computation",
        "difficulty": 4.0
    },
    {
        "id": "QZ_003",
        "format": "true_false_justify",
        "cognitive_level": "analytical",
        "prompt_hint": "Create a true/false question with justification about derivative properties",
        "difficulty": 5.0
    }
]

# ---------------------------------------------------------------------------
# Summary Specifications
# ---------------------------------------------------------------------------
SUMMARY_SPECS = [
    {
        "id": "SUM_001",
        "granularity": "executive",
        "cognitive_level": "fundamental",
        "description": "High-level overview suitable for course catalog",
        "difficulty": 2.0
    },
    {
        "id": "SUM_002",
        "granularity": "study_guide",
        "cognitive_level": "procedural",
        "description": "Detailed study guide with worked examples",
        "difficulty": 5.0
    },
    {
        "id": "SUM_003",
        "granularity": "expert",
        "cognitive_level": "analytical",
        "description": "Expert-level synthesis with theoretical depth",
        "difficulty": 7.0
    }
]


# ---------------------------------------------------------------------------
# Test Runner
# ---------------------------------------------------------------------------

class MultiTaskTestRunner:
    """Orchestrates the full multi-task generation test."""

    def __init__(self):
        self.results: Dict[str, List[Dict[str, Any]]] = {
            "exercises": [],
            "quizzes": [],
            "summaries": []
        }
        self.metrics = {
            "total_tasks": 0,
            "successful": 0,
            "failed": 0,
            "total_tokens": 0,
            "total_time_seconds": 0.0,
            "validation_pass": 0,
            "validation_fail": 0
        }

    async def setup(self):
        """Initialize all engine components."""
        logger.info("=" * 70)
        logger.info("RESONANCE ENGINE: MULTI-TASK GENERATION TEST SUITE")
        logger.info("=" * 70)

        # 1. Encoder (for RAG retrieval embedding)
        logger.info("[1/3] Initializing ResonanceEncoder (CUDA)...")
        self.encoder = ResonanceEncoder(EncoderConfig(
            model_name="all-MiniLM-L6-v2",
            device="cuda"
        ))

        # 2. VectorDB (for RAG context retrieval)
        logger.info("[2/3] Connecting to gold_rag_index...")
        self.db_mgr = VectorDBManager(
            db_path=Path("data/vector_db"),
            table_name="gold_rag_index",
            embedding_dim=384
        )
        await self.db_mgr.initialize()
        stats = await self.db_mgr.stats()
        logger.info(f"   Index loaded: {stats.get('rows', 0)} records")

        # 3. ContentGenerator (Gemini primary)
        logger.info("[3/3] Initializing ContentGenerator (Gemini)...")
        api_key = os.getenv("GOOGLE_API_KEY")
        if not api_key:
            raise RuntimeError("GOOGLE_API_KEY not found in environment")

        gen_config = GenerationConfig(
            temperature=0.7,
            max_tokens=4096,
            primary_provider="gemini",
            fallback_providers=["groq"],
            enable_caching=False,  # Fresh generations for testing
            require_factuality_check=False,  # Speed up testing
            min_quality_threshold=0.5
        )
        self.generator = ContentGenerator(
            api_key=api_key,
            provider_type="gemini",
            model_name="gemini-2.5-flash",
            config=gen_config
        )
        
        # Add OpenRouter provider if key is available
        or_key = os.getenv("OPENROUTER_API_KEY")
        if or_key:
            from resoencoder.etl.llm_labeler import ProviderConfig as SProviderConfig
            from pydantic import SecretStr
            or_config = SProviderConfig(
                api_key=SecretStr(or_key),
                model_name=os.getenv("OPENROUTER_MODEL", "google/gemma-2-9b-it:free"),
                temperature=0.7,
                max_tokens=4096
            )
            self.generator._init_provider("openrouter", or_config)
            if "openrouter" not in self.generator.config.fallback_providers:
                self.generator.config.fallback_providers.append("openrouter")
        logger.info("   All components initialized successfully.\n")

    async def _retrieve_rag_context(self, query: str, top_k: int = 3) -> List[Dict]:
        """Retrieve relevant pedagogical context from the RAG index."""
        from resoencoder.core.encoder import DocumentInput
        sigs = self.encoder.encode_documents([DocumentInput(text=query)])
        emb = sigs[0].embedding
        query_vector = emb.tolist() if hasattr(emb, 'tolist') else list(emb)

        results = await self.db_mgr._search_async(
            query_vector=query_vector,
            top_k=top_k
        )
        return results

    # -------------------------------------------------------------------
    # Task 1: Exercise Generation
    # -------------------------------------------------------------------
    async def run_exercise_generation(self):
        """Generate 5 exercises across Bloom's taxonomy levels."""
        logger.info("=" * 70)
        logger.info("TASK 1: EXERCISE GENERATION (5 Bloom's Levels)")
        logger.info("=" * 70)

        for spec in EXERCISE_SPECS:
            task_start = time.time()
            self.metrics["total_tasks"] += 1
            logger.info(f"\n--- {spec['id']}: {spec['bloom_verb']} ({spec['cognitive_level']}) ---")

            # RAG context retrieval
            rag_context = await self._retrieve_rag_context(spec["prompt_hint"])
            rag_text = "\n".join([r.get("text", "")[:200] for r in rag_context[:2]])

            # Build enriched prompt
            enriched_text = (
                f"Course: {SOURCE_METADATA['course']}\n"
                f"Topic: {SOURCE_METADATA['topic']}\n\n"
                f"SOURCE MATERIAL:\n{SOURCE_CONTENT}\n\n"
                f"RAG CONTEXT (similar learning outcomes from dataset):\n{rag_text}\n\n"
                f"SPECIFIC INSTRUCTION: {spec['prompt_hint']}\n"
                f"Exercise Type: {spec['type']}\n"
                f"Target Bloom's Level: {spec['bloom_verb']}"
            )

            try:
                result = await self.generator.generate_exercise(
                    text=enriched_text,
                    band=spec["cognitive_level"],
                    difficulty=spec["difficulty"],
                    estimated_time=spec["estimated_time"]
                )

                elapsed = time.time() - task_start
                self.metrics["total_time_seconds"] += elapsed

                # Extract token usage
                tokens = result.token_usage
                total_tokens = tokens.get("input_tokens", 0) + tokens.get("output_tokens", 0)
                self.metrics["total_tokens"] += total_tokens

                if result.is_valid():
                    self.metrics["successful"] += 1
                    self.metrics["validation_pass"] += 1
                    status = "PASS"
                else:
                    self.metrics["successful"] += 1  # Generated but with issues
                    self.metrics["validation_fail"] += 1
                    status = "WARN"

                # Log result
                content = result.content
                if hasattr(content, 'problem'):
                    logger.info(f"  Status: {status} | Time: {elapsed:.1f}s | Tokens: {total_tokens}")
                    logger.info(f"  Problem: {content.problem[:150]}...")
                    logger.info(f"  Solution: {content.solution[:150]}...")
                    logger.info(f"  Rubric Items: {len(content.rubric)}")
                    logger.info(f"  Hints: {len(content.hints)}")
                    logger.info(f"  Common Mistakes: {len(content.common_mistakes)}")
                else:
                    logger.info(f"  Status: {status} | Time: {elapsed:.1f}s | Tokens: {total_tokens}")
                    logger.info(f"  Raw content: {str(content)[:200]}...")

                self.results["exercises"].append({
                    "spec_id": spec["id"],
                    "bloom_level": spec["bloom_verb"],
                    "status": status,
                    "elapsed_seconds": round(elapsed, 2),
                    "tokens_used": total_tokens,
                    "content": result.to_dict(),
                    "validation_errors": result.validation_errors
                })

            except Exception as e:
                elapsed = time.time() - task_start
                self.metrics["failed"] += 1
                self.metrics["total_time_seconds"] += elapsed
                logger.error(f"  FAILED: {e}")
                self.results["exercises"].append({
                    "spec_id": spec["id"],
                    "bloom_level": spec["bloom_verb"],
                    "status": "FAIL",
                    "error": str(e),
                    "elapsed_seconds": round(elapsed, 2)
                })

    # -------------------------------------------------------------------
    # Task 2: Quiz Generation
    # -------------------------------------------------------------------
    async def run_quiz_generation(self):
        """Generate quiz items in multiple formats."""
        logger.info("\n" + "=" * 70)
        logger.info("TASK 2: QUIZ GENERATION (3 Formats)")
        logger.info("=" * 70)

        for spec in QUIZ_SPECS:
            task_start = time.time()
            self.metrics["total_tasks"] += 1
            logger.info(f"\n--- {spec['id']}: {spec['format']} ({spec['cognitive_level']}) ---")

            # RAG context
            rag_context = await self._retrieve_rag_context(spec["prompt_hint"])
            rag_text = "\n".join([r.get("text", "")[:200] for r in rag_context[:2]])

            enriched_text = (
                f"Course: {SOURCE_METADATA['course']}\n"
                f"Topic: {SOURCE_METADATA['topic']}\n\n"
                f"SOURCE MATERIAL:\n{SOURCE_CONTENT}\n\n"
                f"RAG CONTEXT:\n{rag_text}\n\n"
                f"QUIZ FORMAT: {spec['format']}\n"
                f"INSTRUCTION: {spec['prompt_hint']}"
            )

            try:
                result = await self.generator.generate_exercise(
                    text=enriched_text,
                    band=spec["cognitive_level"],
                    difficulty=spec["difficulty"]
                )

                elapsed = time.time() - task_start
                self.metrics["total_time_seconds"] += elapsed
                tokens = result.token_usage
                total_tokens = tokens.get("input_tokens", 0) + tokens.get("output_tokens", 0)
                self.metrics["total_tokens"] += total_tokens

                if result.is_valid():
                    self.metrics["successful"] += 1
                    self.metrics["validation_pass"] += 1
                    status = "PASS"
                else:
                    self.metrics["successful"] += 1
                    self.metrics["validation_fail"] += 1
                    status = "WARN"

                content = result.content
                if hasattr(content, 'problem'):
                    logger.info(f"  Status: {status} | Time: {elapsed:.1f}s | Tokens: {total_tokens}")
                    logger.info(f"  Question: {content.problem[:150]}...")
                    logger.info(f"  Answer: {content.solution[:150]}...")
                else:
                    logger.info(f"  Status: {status} | Time: {elapsed:.1f}s")
                    logger.info(f"  Raw: {str(content)[:200]}...")

                self.results["quizzes"].append({
                    "spec_id": spec["id"],
                    "format": spec["format"],
                    "status": status,
                    "elapsed_seconds": round(elapsed, 2),
                    "tokens_used": total_tokens,
                    "content": result.to_dict(),
                    "validation_errors": result.validation_errors
                })

            except Exception as e:
                elapsed = time.time() - task_start
                self.metrics["failed"] += 1
                self.metrics["total_time_seconds"] += elapsed
                logger.error(f"  FAILED: {e}")
                self.results["quizzes"].append({
                    "spec_id": spec["id"],
                    "format": spec["format"],
                    "status": "FAIL",
                    "error": str(e),
                    "elapsed_seconds": round(elapsed, 2)
                })

    # -------------------------------------------------------------------
    # Task 3: Summarization
    # -------------------------------------------------------------------
    async def run_summarization(self):
        """Generate summaries at multiple granularity levels."""
        logger.info("\n" + "=" * 70)
        logger.info("TASK 3: SUMMARIZATION (3 Granularity Levels)")
        logger.info("=" * 70)

        for spec in SUMMARY_SPECS:
            task_start = time.time()
            self.metrics["total_tasks"] += 1
            logger.info(f"\n--- {spec['id']}: {spec['granularity']} ({spec['cognitive_level']}) ---")

            # RAG context
            rag_context = await self._retrieve_rag_context(
                f"derivative calculus {spec['granularity']}"
            )
            rag_text = "\n".join([r.get("text", "")[:200] for r in rag_context[:2]])

            context_str = (
                f"Granularity: {spec['granularity']}\n"
                f"Description: {spec['description']}\n"
                f"RAG Context:\n{rag_text}"
            )

            try:
                result = await self.generator.generate_summary(
                    text=SOURCE_CONTENT,
                    band=spec["cognitive_level"],
                    context=context_str,
                    difficulty=spec["difficulty"]
                )

                elapsed = time.time() - task_start
                self.metrics["total_time_seconds"] += elapsed
                tokens = result.token_usage
                total_tokens = tokens.get("input_tokens", 0) + tokens.get("output_tokens", 0)
                self.metrics["total_tokens"] += total_tokens

                if result.is_valid():
                    self.metrics["successful"] += 1
                    self.metrics["validation_pass"] += 1
                    status = "PASS"
                else:
                    self.metrics["successful"] += 1
                    self.metrics["validation_fail"] += 1
                    status = "WARN"

                content = result.content
                if hasattr(content, 'key_takeaway'):
                    logger.info(f"  Status: {status} | Time: {elapsed:.1f}s | Tokens: {total_tokens}")
                    logger.info(f"  Key Takeaway: {content.key_takeaway}")
                    logger.info(f"  Deep Dive Length: {len(content.deep_dive)} chars")
                    logger.info(f"  Check Question: {content.check_question[:120]}...")
                    logger.info(f"  Key Terms: {content.key_terms}")
                else:
                    logger.info(f"  Status: {status} | Time: {elapsed:.1f}s")
                    logger.info(f"  Raw: {str(content)[:200]}...")

                self.results["summaries"].append({
                    "spec_id": spec["id"],
                    "granularity": spec["granularity"],
                    "status": status,
                    "elapsed_seconds": round(elapsed, 2),
                    "tokens_used": total_tokens,
                    "content": result.to_dict(),
                    "validation_errors": result.validation_errors
                })

            except Exception as e:
                elapsed = time.time() - task_start
                self.metrics["failed"] += 1
                self.metrics["total_time_seconds"] += elapsed
                logger.error(f"  FAILED: {e}")
                self.results["summaries"].append({
                    "spec_id": spec["id"],
                    "granularity": spec["granularity"],
                    "status": "FAIL",
                    "error": str(e),
                    "elapsed_seconds": round(elapsed, 2)
                })

    # -------------------------------------------------------------------
    # Report
    # -------------------------------------------------------------------
    def generate_report(self):
        """Print final test report and save results."""
        logger.info("\n" + "=" * 70)
        logger.info("FINAL TEST REPORT")
        logger.info("=" * 70)

        logger.info(f"  Total Tasks:        {self.metrics['total_tasks']}")
        logger.info(f"  Successful:         {self.metrics['successful']}")
        logger.info(f"  Failed:             {self.metrics['failed']}")
        logger.info(f"  Validation Pass:    {self.metrics['validation_pass']}")
        logger.info(f"  Validation Warn:    {self.metrics['validation_fail']}")
        logger.info(f"  Total Tokens Used:  {self.metrics['total_tokens']}")
        logger.info(f"  Total Time:         {self.metrics['total_time_seconds']:.1f}s")

        success_rate = (
            self.metrics["successful"] / max(1, self.metrics["total_tasks"])
        ) * 100
        logger.info(f"  Success Rate:       {success_rate:.1f}%")

        # Breakdown by task type
        for task_type in ["exercises", "quizzes", "summaries"]:
            items = self.results[task_type]
            passed = sum(1 for i in items if i.get("status") == "PASS")
            warned = sum(1 for i in items if i.get("status") == "WARN")
            failed = sum(1 for i in items if i.get("status") == "FAIL")
            logger.info(f"\n  [{task_type.upper()}] Pass: {passed} | Warn: {warned} | Fail: {failed}")
            for item in items:
                status_icon = {"PASS": "[OK]", "WARN": "[!!]", "FAIL": "[XX]"}.get(item["status"], "[??]")
                logger.info(f"    {status_icon} {item['spec_id']} - {item.get('elapsed_seconds', 0):.1f}s")

        logger.info("\n" + "=" * 70)

        # Save full results to JSON
        output_path = Path("data/test_results")
        output_path.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        results_file = output_path / f"multitask_test_{timestamp}.json"

        with open(results_file, "w", encoding="utf-8") as f:
            json.dump({
                "timestamp": datetime.now().isoformat(),
                "source_metadata": SOURCE_METADATA,
                "metrics": self.metrics,
                "results": self.results
            }, f, indent=2, default=str)

        logger.info(f"Full results saved to: {results_file}")
        return self.metrics


async def main():
    runner = MultiTaskTestRunner()
    await runner.setup()
    await runner.run_exercise_generation()
    await runner.run_quiz_generation()
    await runner.run_summarization()
    runner.generate_report()


if __name__ == "__main__":
    asyncio.run(main())
