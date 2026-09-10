"""
resoencoder/curriculum/path_builder.py
=======================================
Reads the curriculum JSONs in resoencoder/curriculum/data/ and upserts them
into `learning_paths` + `path_nodes` (Supabase). Idempotent — re-running
after editing a curriculum file updates titles/order without duplicating
rows, keyed on (level, subject, trimester) and (path_id, concept_id).

Usage:
    python -m resoencoder.curriculum.path_builder
    python -m resoencoder.curriculum.path_builder --trimester 1
"""

import argparse
import logging
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from resoencoder.core.supabase_factory import make_supabase_client
from resoencoder.curriculum.schema import iter_all_curricula

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("path_builder")


def build_paths(trimester: int = 1) -> None:
    client = make_supabase_client()
    if client is None:
        logger.error("No Supabase client — check SUPABASE_URL / SUPABASE_SERVICE_ROLE_KEY.")
        sys.exit(1)

    curricula = list(iter_all_curricula(trimester))
    if not curricula:
        logger.warning("No curriculum files found for trimester %d in curriculum/data/.", trimester)
        return

    for curriculum in curricula:
        path_row = (
            client.table("learning_paths")
            .upsert(
                {
                    "level": curriculum.level,
                    "subject": curriculum.subject,
                    "trimester": curriculum.trimester,
                },
                on_conflict="level,subject,trimester",
            )
            .execute()
        )
        # upsert doesn't reliably return the row on all supabase-py versions —
        # re-select to get a stable id either way.
        existing = (
            client.table("learning_paths")
            .select("id")
            .eq("level", curriculum.level)
            .eq("subject", curriculum.subject)
            .eq("trimester", curriculum.trimester)
            .single()
            .execute()
        )
        path_id = existing.data["id"]

        for chapter in curriculum.chapters:
            client.table("path_nodes").upsert(
                {
                    "path_id": path_id,
                    "concept_id": chapter.concept_id,
                    "title": chapter.title,
                    "order_index": chapter.order_index,
                },
                on_conflict="path_id,concept_id",
            ).execute()

        logger.info(
            "%s / %s (T%d): %d chapters synced",
            curriculum.level,
            curriculum.subject,
            curriculum.trimester,
            len(curriculum.chapters),
        )

    logger.info("Done — %d roadmaps built.", len(curricula))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Build/sync learning path roadmaps from curriculum JSONs.")
    parser.add_argument("--trimester", type=int, default=1)
    args = parser.parse_args()
    build_paths(trimester=args.trimester)
