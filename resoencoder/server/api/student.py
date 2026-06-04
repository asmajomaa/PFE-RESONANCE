import asyncio
import logging
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Dict, Any, Optional, List

logger = logging.getLogger("api_student")

router = APIRouter(prefix="/api/student", tags=["Student"])


class StudentSessionRequest(BaseModel):
    student_id: str
    cohort_id: str
    active_node_id: Optional[str] = None
    priority_concepts: Optional[List[str]] = None


class MasteryUpdateRequest(BaseModel):
    student_id: str
    node_id: str
    score: float


def _get_agent():
    """Return the process-wide StudentAgent singleton."""
    from resoencoder.server.main import student_agent
    return student_agent

def _get_mastery():
    """Return the process-wide MasteryManager singleton."""
    from resoencoder.server.main import mastery_manager
    return mastery_manager


@router.get("/session/{student_id}")
async def get_student_session(student_id: str, cohort_id: str = "default-cohort"):
    """Fetch the active session for a specific student."""
    agent = _get_agent()
    if not agent.client:
        raise HTTPException(status_code=503, detail="Supabase connection not available")

    try:
        client = agent.client
        response = await asyncio.to_thread(
            lambda: client.table("student_sessions")
            .select("*")
            .eq("student_id", student_id)
            .eq("cohort_id", cohort_id)
            .execute()
        )

        if response.data:
            return {"success": True, "session": response.data[0]}

        return {
            "success": True,
            "session": {
                "student_id": student_id,
                "cohort_id": cohort_id,
                "active_node_id": None,
                "path": [],
                "priority_concepts": [],
            },
        }
    except Exception as e:
        logger.error(f"Failed to fetch student session: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/session")
async def update_student_session(request: StudentSessionRequest):
    """Upsert student session values directly."""
    agent = _get_agent()
    if not agent.client:
        raise HTTPException(status_code=503, detail="Supabase connection not available")

    try:
        client = agent.client
        response = await asyncio.to_thread(
            lambda: client.table("student_sessions")
            .select("*")
            .eq("student_id", request.student_id)
            .eq("cohort_id", request.cohort_id)
            .execute()
        )
        existing = response.data[0] if response.data else None

        if existing:
            update_data: Dict[str, Any] = {}
            if request.active_node_id is not None:
                update_data["active_node_id"] = request.active_node_id
                path = existing.get("path") or []
                if not path or path[-1] != request.active_node_id:
                    path.append(request.active_node_id)
                update_data["path"] = path
            if request.priority_concepts is not None:
                update_data["priority_concepts"] = request.priority_concepts
            update_data["updated_at"] = "now()"
            eid = existing["id"]
            await asyncio.to_thread(
                lambda: client.table("student_sessions")
                .update(update_data)
                .eq("id", eid)
                .execute()
            )
        else:
            path = [request.active_node_id] if request.active_node_id else []
            insert_data = {
                "student_id": request.student_id,
                "cohort_id": request.cohort_id,
                "active_node_id": request.active_node_id,
                "path": path,
                "priority_concepts": request.priority_concepts or [],
            }
            await asyncio.to_thread(
                lambda: client.table("student_sessions").insert(insert_data).execute()
            )

        return {"success": True, "message": "Session updated successfully"}
    except Exception as e:
        logger.error(f"Failed to upsert student session: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/mastery")
async def update_student_mastery(request: MasteryUpdateRequest):
    """Record student mastery levels dynamically based on score interactions."""
    mm = _get_mastery()
    result = mm.update_student_progress(request.student_id, request.node_id, request.score)
    if not result.get("success"):
        raise HTTPException(status_code=500, detail=result.get("error", "Failed to update mastery"))
    return result


@router.get("/roadmap/{student_id}")
async def get_student_roadmap(student_id: str):
    """Fetch the roadmap containing all mastered nodes for a student."""
    mm = _get_mastery()
    result = mm.get_student_roadmap(student_id)
    if not result.get("success"):
        raise HTTPException(status_code=500, detail=result.get("error", "Failed to fetch roadmap"))
    return result
