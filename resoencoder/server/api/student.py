import os
import logging
from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from typing import Dict, Any, Optional, List

from resoencoder.agents.student_agent import StudentAgent
from resoencoder.core.mastery_manager import MasteryManager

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

@router.get("/session/{student_id}")
async def get_student_session(student_id: str, cohort_id: str = "default-cohort"):
    """Fetch the active session for a specific student."""
    agent = StudentAgent()
    if not agent.client:
        raise HTTPException(status_code=503, detail="Supabase connection not available")
        
    try:
        response = agent.client.table("student_sessions") \
            .select("*") \
            .eq("student_id", student_id) \
            .eq("cohort_id", cohort_id) \
            .execute()
            
        if response.data:
            return {"success": True, "session": response.data[0]}
            
        # Return a fresh default session if none exists yet
        return {
            "success": True,
            "session": {
                "student_id": student_id,
                "cohort_id": cohort_id,
                "active_node_id": None,
                "path": [],
                "priority_concepts": []
            }
        }
    except Exception as e:
        logger.error(f"Failed to fetch student session: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/session")
async def update_student_session(request: StudentSessionRequest):
    """Upsert student session values directly."""
    agent = StudentAgent()
    if not agent.client:
        raise HTTPException(status_code=503, detail="Supabase connection not available")
        
    try:
        # Check if session already exists
        response = agent.client.table("student_sessions") \
            .select("*") \
            .eq("student_id", request.student_id) \
            .eq("cohort_id", request.cohort_id) \
            .execute()
            
        existing = response.data[0] if response.data else None
        
        if existing:
            update_data = {}
            if request.active_node_id is not None:
                update_data["active_node_id"] = request.active_node_id
                # Append to path if not already the last element
                path = existing.get("path") or []
                if not path or path[-1] != request.active_node_id:
                    path.append(request.active_node_id)
                update_data["path"] = path
                
            if request.priority_concepts is not None:
                update_data["priority_concepts"] = request.priority_concepts
                
            update_data["updated_at"] = "now()"
            
            res = agent.client.table("student_sessions") \
                .update(update_data) \
                .eq("id", existing["id"]) \
                .execute()
        else:
            path = [request.active_node_id] if request.active_node_id else []
            insert_data = {
                "student_id": request.student_id,
                "cohort_id": request.cohort_id,
                "active_node_id": request.active_node_id,
                "path": path,
                "priority_concepts": request.priority_concepts or []
            }
            res = agent.client.table("student_sessions").insert(insert_data).execute()
            
        return {"success": True, "message": "Session updated successfully"}
    except Exception as e:
        logger.error(f"Failed to upsert student session: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/mastery")
async def update_student_mastery(request: MasteryUpdateRequest):
    """Record student mastery levels dynamically based on score interactions."""
    mm = MasteryManager()
    result = mm.update_student_progress(request.student_id, request.node_id, request.score)
    if not result.get("success"):
        raise HTTPException(status_code=500, detail=result.get("error", "Failed to update mastery"))
    return result

@router.get("/roadmap/{student_id}")
async def get_student_roadmap(student_id: str):
    """Fetch the roadmap containing all mastered nodes for a student."""
    mm = MasteryManager()
    result = mm.get_student_roadmap(student_id)
    if not result.get("success"):
        raise HTTPException(status_code=500, detail=result.get("error", "Failed to fetch roadmap"))
    return result
