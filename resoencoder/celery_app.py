"""
resoencoder/celery_app.py
==========================
Celery application instance configuration for the Resonance Engine.

It uses Redis as the task broker and backend for task state persistence.
Discovers tasks dynamically from the 'resoencoder/tasks' directory.
"""

import os
from pathlib import Path
import sys

# Ensure project root is on Python path
sys.path.insert(0, str(Path(__file__).parent.parent))

try:
    from celery import Celery
    CELERY_AVAILABLE = True
except ImportError:
    CELERY_AVAILABLE = False
    # No-op mock for imports in non-celery environments
    class MockConf:
        def update(self, *args, **kwargs):
            pass
    class Celery:
        def __init__(self, *args, **kwargs):
            self.conf = MockConf()
        def task(self, *args, **kwargs):
            def decorator(func):
                return func
            return decorator

# ─────────────────────────────────────────────────────────────────────────────
# Celery App Initialization
# ─────────────────────────────────────────────────────────────────────────────
redis_url = os.getenv("REDIS_URL", "redis://localhost:6379/0")

app = Celery(
    "resonance_tasks",
    broker=redis_url,
    backend=redis_url,
    include=[
        "resoencoder.tasks.ingest_task",
        "resoencoder.tasks.agent_tasks",   # assessment, graph-regen, focus-concepts
    ]
)

# ─────────────────────────────────────────────────────────────────────────────
# Celery Settings
# ─────────────────────────────────────────────────────────────────────────────
app.conf.update(
    # Serialize tasks to JSON
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    
    # Task execution reliability
    task_acks_late=True,                 # Ack task only AFTER completion
    task_reject_on_worker_lost=True,     # Requeue task if worker crashes
    worker_prefetch_multiplier=1,        # Fetch 1 task at a time (highly dynamic GPU tasks)
    
    # Task result expiration
    result_expires=86400,                # Clean up results after 24 hours
    
    # Rate limit and concurrency settings
    worker_max_tasks_per_child=50,       # Recreate worker process to prevent GPU memory leaks
)

if __name__ == "__main__":
    app.start()
