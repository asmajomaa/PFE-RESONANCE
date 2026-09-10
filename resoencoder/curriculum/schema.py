"""
resoencoder/curriculum/schema.py
=================================
Data shape for the Tunisian collège curriculum (7ème/8ème/9ème), trimester 1,
covering Math / Physics / SVT for the MVP launch.

Curriculum JSONs live in resoencoder/curriculum/data/ as
"{level}_{subject}_t{trimester}.json" and must be verified against the
current official manuel scolaire (CNP) before content_factory.py runs
against them — chapter names/order here are a starting draft, not a
verified source.
"""

import json
from pathlib import Path
from typing import List, Literal

from pydantic import BaseModel, Field

DATA_DIR = Path(__file__).parent / "data"

Level = Literal["7eme", "8eme", "9eme"]
Subject = Literal["math", "physics", "svt"]

LEVELS: List[Level] = ["7eme", "8eme", "9eme"]
SUBJECTS: List[Subject] = ["math", "physics", "svt"]


class Chapter(BaseModel):
    """One roadmap stop. `concept_id` is the stable key used across
    path_nodes and precreated_content — never regenerate it once content
    has been produced for it, or the join breaks."""

    concept_id: str = Field(..., description="Stable key, e.g. '7eme-math-ch1'")
    title: str = Field(..., description="Chapter title as it appears in the manuel")
    order_index: int = Field(..., ge=0)
    source_text: str = Field(
        default="",
        description=(
            "Optional grounding text (a real excerpt/summary from the manuel). "
            "If empty, content_factory.py generates directly from title + "
            "curriculum context instead of grounding in real source text — "
            "fine for MVP speed, but source_text should be backfilled before "
            "wide launch for factual accuracy."
        ),
    )


class SubjectCurriculum(BaseModel):
    level: Level
    subject: Subject
    trimester: int = 1
    chapters: List[Chapter]


def _path_for(level: Level, subject: Subject, trimester: int = 1) -> Path:
    return DATA_DIR / f"{level}_{subject}_t{trimester}.json"


def load_curriculum(level: Level, subject: Subject, trimester: int = 1) -> SubjectCurriculum:
    path = _path_for(level, subject, trimester)
    if not path.exists():
        raise FileNotFoundError(f"No curriculum file at {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    return SubjectCurriculum.model_validate(data)


def iter_all_curricula(trimester: int = 1):
    """Yield every (level, subject) curriculum available on disk for a trimester."""
    for level in LEVELS:
        for subject in SUBJECTS:
            path = _path_for(level, subject, trimester)
            if path.exists():
                yield load_curriculum(level, subject, trimester)
