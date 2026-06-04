"""
resoencoder/tasks/agent_tasks.py
=================================
Celery tasks for teacher-triggered agentic operations.

These run asynchronously in the Celery worker process — decoupled from the
FastAPI request/response cycle.

Tasks:
  generate_assessment_task  — generate quiz/exam via ContentGenerator
  regenerate_graph_task     — re-embed and recompute resonance for nodes
  focus_concepts_task       — notify cohort of updated priority concepts
"""

import os
import logging
import json
from typing import Any, Dict, List, Optional

from resoencoder.celery_app import app

logger = logging.getLogger("agent_tasks")


# ─────────────────────────────────────────────────────────────────────────────
# Helper: get a Supabase client for task-side DB writes
# ─────────────────────────────────────────────────────────────────────────────

def _get_supabase():
    """Return a Supabase client or None if credentials are missing."""
    from resoencoder.core.supabase_factory import make_supabase_client
    return make_supabase_client()


# ─────────────────────────────────────────────────────────────────────────────
# Task 1: Generate an assessment (quiz / exam) for a cohort
# ─────────────────────────────────────────────────────────────────────────────

@app.task(
    name="generate_assessment_task",
    bind=True,
    max_retries=2,
    default_retry_delay=10,
    acks_late=True,
)
def generate_assessment_task(
    self,
    cohort_id: str,
    topic: str,
    node_id: Optional[str] = None,
    difficulty: float = 5.0,
    assessment_type: str = "quiz",
) -> Dict[str, Any]:
    """
    Generate a quiz or exam for a teacher cohort.

    Parameters
    ----------
    cohort_id       : Target cohort identifier.
    topic           : Concept or topic string to generate questions for.
    node_id         : Optional specific graph node to focus on.
    difficulty      : Difficulty score 1–10 (default 5.0).
    assessment_type : "quiz" | "exam" | "flashcard".

    Returns
    -------
    dict with keys: success, cohort_id, topic, questions (list), error
    """
    import asyncio

    logger.info(f"[generate_assessment_task] cohort={cohort_id} topic='{topic}' type={assessment_type}")

    try:
        # Lazy import to avoid loading heavy ML models at import time
        from resoencoder.core.engine import create_resonance_engine

        async def _run():
            engine = create_resonance_engine()
            await engine.initialize()

            if assessment_type == "quiz":
                result = await engine.generator.generate_quiz(topic, difficulty=difficulty)
            elif assessment_type == "exam":
                result = await engine.generator.generate_exam(topic, difficulty=difficulty)
            elif assessment_type == "flashcard":
                result = await engine.generator.generate_flashcard(topic)
            else:
                result = await engine.generator.generate_quiz(topic, difficulty=difficulty)

            return result

        result = asyncio.run(_run())

        # Store result in Supabase so frontend can poll for it
        sb = _get_supabase()
        if sb:
            try:
                sb.table("teacher_commands").insert({
                    "cohort_id": cohort_id,
                    "command_type": "ASSESSMENT_READY",
                    "payload": {
                        "topic": topic,
                        "node_id": node_id,
                        "assessment_type": assessment_type,
                        "result": result,
                    }
                }).execute()
            except Exception as db_err:
                logger.warning(f"Failed to store assessment result: {db_err}")

        logger.info(f"[generate_assessment_task] Done for cohort={cohort_id}")
        return {
            "success": True,
            "cohort_id": cohort_id,
            "topic": topic,
            "assessment_type": assessment_type,
            "result": result,
        }

    except Exception as exc:
        logger.error(f"[generate_assessment_task] Failed: {exc}")
        raise self.retry(exc=exc)


# ─────────────────────────────────────────────────────────────────────────────
# Task 2: Re-embed and recompute resonance for a set of graph nodes
# ─────────────────────────────────────────────────────────────────────────────

@app.task(
    name="regenerate_graph_task",
    bind=True,
    max_retries=1,
    default_retry_delay=30,
    acks_late=True,
)
def regenerate_graph_task(
    self,
    node_ids: List[str],
    tenant_id: str,
    course_id: str,
) -> Dict[str, Any]:
    """
    Re-embed specified nodes and recompute their resonance edges.

    Used after a teacher edits content so the graph reflects the new
    embeddings without a full re-ingestion.

    Parameters
    ----------
    node_ids  : List of node IDs to re-process.
    tenant_id : Tenant identifier.
    course_id : Course identifier.
    """
    import asyncio

    logger.info(f"[regenerate_graph_task] {len(node_ids)} nodes tenant={tenant_id} course={course_id}")

    try:
        from resoencoder.core.engine import create_resonance_engine

        async def _run():
            engine = create_resonance_engine()
            await engine.initialize()

            results = []
            G = engine.graph.graph

            for node_id in node_ids:
                if node_id not in G.nodes:
                    logger.warning(f"Node {node_id} not in graph — skipping.")
                    continue
                node_attr = G.nodes[node_id]
                text = node_attr.get("metadata", {}).get("text", "")
                if not text:
                    continue

                # Re-encode
                new_embedding = await engine.encoder.encode_async(text)
                engine.graph.embeddings[node_id] = new_embedding
                results.append(node_id)

            # Recompute resonance edges for affected nodes
            if results:
                engine.graph.compute_resonance_edges(results)
                engine.save(engine.graph.config.save_dir)

            return results

        updated = asyncio.run(_run())
        logger.info(f"[regenerate_graph_task] Updated {len(updated)} nodes")
        return {"success": True, "updated_nodes": updated, "tenant_id": tenant_id}

    except Exception as exc:
        logger.error(f"[regenerate_graph_task] Failed: {exc}")
        raise self.retry(exc=exc)


# ─────────────────────────────────────────────────────────────────────────────
# Task 3: Broadcast focus concepts event to a cohort via Redis
# ─────────────────────────────────────────────────────────────────────────────

@app.task(
    name="focus_concepts_task",
    bind=False,
    acks_late=True,
)
def focus_concepts_task(
    cohort_id: str,
    concepts: List[str],
) -> Dict[str, Any]:
    """
    Push a FOCUS_CONCEPTS event into the Redis events channel so the
    SSE stream delivers it to connected frontend clients in real-time.
    """
    import redis as redis_lib

    logger.info(f"[focus_concepts_task] cohort={cohort_id} concepts={concepts}")

    redis_url = os.getenv("REDIS_URL", "redis://localhost:6379/0")
    try:
        r = redis_lib.from_url(redis_url, decode_responses=True)
        event_payload = json.dumps({
            "event": "FOCUS_CONCEPTS",
            "cohort_id": cohort_id,
            "concepts": concepts,
        })
        r.lpush(f"events:{cohort_id}", event_payload)
        logger.info(f"[focus_concepts_task] Event pushed for cohort={cohort_id}")
        return {"success": True, "cohort_id": cohort_id, "concepts": concepts}
    except Exception as exc:
        logger.error(f"[focus_concepts_task] Redis push failed: {exc}")
        return {"success": False, "error": str(exc)}
