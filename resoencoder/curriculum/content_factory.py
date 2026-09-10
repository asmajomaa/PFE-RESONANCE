"""
resoencoder/curriculum/content_factory.py
==========================================
Batch content generation for the MVP roadmap. For every chapter in every
curriculum JSON (resoencoder/curriculum/data/), generates one summary, one
quiz, and 3 exercises via the existing ContentGenerator/ResonanceEngine —
the same code path the live /summary, /quiz, /exercises endpoints use, just
run offline in bulk and cached to `precreated_content` instead of served
per-request.

Idempotent by default: a chapter that already has all three content types
in the DB is skipped. Pass --force to regenerate everything.

Usage:
    python -m resoencoder.curriculum.content_factory
    python -m resoencoder.curriculum.content_factory --level 7eme --subject math
    python -m resoencoder.curriculum.content_factory --force
"""

import argparse
import asyncio
import logging
import sys
from pathlib import Path
from typing import Optional

PROJECT_ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from resoencoder.core.engine import create_resonance_engine
from resoencoder.core.supabase_factory import make_supabase_client
from resoencoder.curriculum.schema import LEVELS, SUBJECTS, iter_all_curricula

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("content_factory")

CONTENT_TYPES = ("summary", "quiz", "exercise")


def _existing_content_types(client, concept_id: str) -> set:
    res = (
        client.table("precreated_content")
        .select("content_type")
        .eq("concept_id", concept_id)
        .execute()
    )
    return {row["content_type"] for row in (res.data or [])}


def _upsert_content(client, concept_id: str, content_type: str, payload: dict) -> None:
    client.table("precreated_content").upsert(
        {
            "concept_id": concept_id,
            "content_type": content_type,
            "payload": payload,
        },
        on_conflict="concept_id,content_type",
    ).execute()


async def _generate_for_chapter(engine, client, level: str, subject: str, chapter) -> None:
    existing = _existing_content_types(client, chapter.concept_id)
    missing = [t for t in CONTENT_TYPES if t not in existing]
    if not missing:
        logger.info("  [skip] %s — already has all content", chapter.concept_id)
        return

    # Grounding text: prefer a real excerpt if provided, else fall back to a
    # curriculum-context stub so the LLM still has *something* to anchor on.
    # This is the known MVP gap — backfill source_text from real manuels
    # before wide launch to improve factual grounding.
    grounding = chapter.source_text.strip() or (
        f"Chapitre du programme officiel tunisien de {subject} pour le niveau "
        f"{level} (college), trimestre 1: « {chapter.title} ». "
        f"Explique les notions cles de ce chapitre pour un eleve de {level}."
    )

    node_id = engine.ingest_text(
        grounding,
        metadata={"title": chapter.title, "level": level, "subject": subject},
    )

    if "summary" in missing:
        result = await engine.generate_summary(node_id, num_sentences=4)
        _upsert_content(client, chapter.concept_id, "summary", result)
        logger.info("  [ok] %s — summary", chapter.concept_id)

    if "quiz" in missing:
        result = await engine.generate_quiz(node_id, num_questions=8)
        _upsert_content(client, chapter.concept_id, "quiz", result)
        logger.info("  [ok] %s — quiz (%d questions)", chapter.concept_id, result.get("num_questions", 0))

    if "exercise" in missing:
        exercises = await engine.generate_exercises(node_id, num_exercises=3)
        _upsert_content(client, chapter.concept_id, "exercise", {"exercises": exercises})
        logger.info("  [ok] %s — %d exercises", chapter.concept_id, len(exercises))


async def run(level: Optional[str], subject: Optional[str], trimester: int, force: bool) -> None:
    client = make_supabase_client()
    if client is None:
        logger.error("No Supabase client — check SUPABASE_URL / SUPABASE_SERVICE_ROLE_KEY.")
        sys.exit(1)

    if force:
        logger.warning("--force set: existing precreated_content will be regenerated, not just filled in.")

    engine = create_resonance_engine()

    curricula = list(iter_all_curricula(trimester))
    if level:
        curricula = [c for c in curricula if c.level == level]
    if subject:
        curricula = [c for c in curricula if c.subject == subject]

    if not curricula:
        logger.warning("Nothing to generate — check --level/--subject filters and curriculum/data/.")
        return

    total_chapters = sum(len(c.chapters) for c in curricula)
    logger.info("Generating content for %d chapters across %d roadmaps...", total_chapters, len(curricula))

    for curriculum in curricula:
        logger.info("=== %s / %s (T%d) ===", curriculum.level, curriculum.subject, curriculum.trimester)
        for chapter in curriculum.chapters:
            if force:
                for ct in CONTENT_TYPES:
                    client.table("precreated_content").delete().eq(
                        "concept_id", chapter.concept_id
                    ).eq("content_type", ct).execute()
            await _generate_for_chapter(engine, client, curriculum.level, curriculum.subject, chapter)

    logger.info("Content factory run complete.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Batch-generate roadmap content (summary/quiz/exercises).")
    parser.add_argument("--level", choices=LEVELS, default=None)
    parser.add_argument("--subject", choices=SUBJECTS, default=None)
    parser.add_argument("--trimester", type=int, default=1)
    parser.add_argument("--force", action="store_true", help="Regenerate content that already exists.")
    args = parser.parse_args()

    asyncio.run(run(args.level, args.subject, args.trimester, args.force))
