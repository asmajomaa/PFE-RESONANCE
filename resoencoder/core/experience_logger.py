"""
resoencoder/core/experience_logger.py
=====================================
The "Memory" of the Resonance Engine.

When a teacher corrects a classification (e.g., changes a node from
"analytical" to "procedural"), this module persists that correction
to a local CSV file. These corrections accumulate over time and are
consumed by the Sleep Cycle (sleep_cycle.py) to retrain the SetFit model.

This is the core of the Continuous Learning Flywheel.
"""

import csv
import os
import threading
import time
from pathlib import Path
from typing import Optional
import logging

logger = logging.getLogger("experience_logger")

EXPERIENCE_LOG_PATH = Path("data/experience_log.csv")
EXPERIENCE_COLUMNS = ["timestamp", "text", "original_band", "corrected_band", "teacher_id", "course_id"]


class ExperienceLogger:
    """Thread-safe logger for teacher corrections."""

    def __init__(self, log_path: Optional[Path] = None):
        self.log_path = log_path or EXPERIENCE_LOG_PATH
        self._lock = threading.Lock()
        self._ensure_file()

    def _ensure_file(self):
        """Create the CSV with headers if it doesn't exist."""
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        if not self.log_path.exists():
            with open(self.log_path, "w", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                writer.writerow(EXPERIENCE_COLUMNS)
            logger.info(f"Created experience log at {self.log_path}")

    def log_correction(
        self,
        text: str,
        original_band: str,
        corrected_band: str,
        teacher_id: str = "anonymous",
        course_id: str = "unknown",
    ) -> bool:
        """Append a teacher correction to the experience log."""
        valid_bands = {"fundamental", "procedural", "analytical", "applicative", "creative"}
        if corrected_band not in valid_bands:
            logger.warning(f"Invalid band '{corrected_band}'. Must be one of {valid_bands}")
            return False

        with self._lock:
            try:
                with open(self.log_path, "a", newline="", encoding="utf-8") as f:
                    writer = csv.writer(f)
                    writer.writerow([
                        time.strftime("%Y-%m-%dT%H:%M:%S"),
                        text,
                        original_band,
                        corrected_band,
                        teacher_id,
                        course_id,
                    ])
                logger.info(f"Logged correction: '{text[:40]}...' {original_band} -> {corrected_band}")
                return True
            except Exception as e:
                logger.error(f"Failed to log correction: {e}")
                return False

    def get_correction_count(self) -> int:
        """Return total number of corrections accumulated."""
        if not self.log_path.exists():
            return 0
        with self._lock:
            with open(self.log_path, "r", encoding="utf-8") as f:
                return max(0, sum(1 for _ in f) - 1)  # minus header

    def get_all_corrections(self) -> list:
        """Read all corrections as list of dicts."""
        if not self.log_path.exists():
            return []
        with self._lock:
            with open(self.log_path, "r", encoding="utf-8") as f:
                reader = csv.DictReader(f)
                return list(reader)
