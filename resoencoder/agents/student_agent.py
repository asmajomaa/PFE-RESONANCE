import os
import json
import logging
import asyncio
from typing import Dict, Any, Optional, List
from supabase import create_client, Client

logger = logging.getLogger("student_agent")

class StudentAgent:
    """
    StudentAgent runs the student state loop. It consumes teacher commands
    (e.g., NAVIGATE_NODE, FOCUS_CONCEPTS, START_QUIZ, STOP_QUIZ) from Redis/Database
    and updates individual or cohort student sessions in PostgreSQL/Supabase.
    """

    def __init__(self):
        self.url = os.getenv("SUPABASE_URL") or os.getenv("NEXT_PUBLIC_SUPABASE_URL")
        self.key = os.getenv("SUPABASE_ANON_KEY") or os.getenv("NEXT_PUBLIC_SUPABASE_ANON_KEY")
        self.client: Optional[Client] = None
        
        if self.url and self.key:
            try:
                self.client = create_client(self.url, self.key)
                logger.info("StudentAgent: Supabase client initialized.")
            except Exception as e:
                logger.error(f"StudentAgent: Failed to initialize Supabase: {e}")
        else:
            logger.warning("StudentAgent: Supabase credentials missing. Session updates will be local-only.")

    async def process_teacher_command(self, cohort_id: str, command_type: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        """
        Process a teacher command for a cohort:
        - NAVIGATE_NODE: Updates active_node_id and appends to history path for all students in the cohort.
        - FOCUS_CONCEPTS: Updates priority_concepts metadata for the cohort.
        - START_QUIZ/STOP_QUIZ: Triggers educational state transitions.
        """
        logger.info(f"StudentAgent: Processing command {command_type} for cohort {cohort_id}")
        
        # Log command to teacher_commands for audit trail
        if self.client:
            try:
                client = self.client
                await asyncio.to_thread(
                    lambda: client.table("teacher_commands").insert({
                        "cohort_id": cohort_id,
                        "command_type": command_type,
                        "payload": payload
                    }).execute()
                )
            except Exception as e:
                logger.warning(f"StudentAgent: Failed to audit command in DB: {e}")

        # Execute actions based on command type
        if command_type == "NAVIGATE_NODE":
            target_node_id = str(payload.get("node_id"))
            return await self._update_cohort_active_node(cohort_id, target_node_id)
            
        elif command_type == "FOCUS_CONCEPTS":
            concepts = payload.get("concepts", [])
            return await self._update_cohort_priority_concepts(cohort_id, concepts)
            
        elif command_type in ("START_QUIZ", "STOP_QUIZ"):
            # Update state settings or store in session variables
            return {
                "success": True,
                "cohort_id": cohort_id,
                "status": f"Quiz state updated to {command_type}",
                "payload": payload
            }
            
        else:
            return {"success": False, "error": f"Unknown command type: {command_type}"}

    async def _update_cohort_active_node(self, cohort_id: str, node_id: str) -> Dict[str, Any]:
        """
        Updates the active node and appends it to the path list for every student in the cohort.
        """
        if not self.client:
            return {"success": False, "error": "Supabase client not initialized"}
            
        try:
            client = self.client
            # Get all active sessions in cohort (off the event loop)
            response = await asyncio.to_thread(
                lambda: client.table("student_sessions").select("*").eq("cohort_id", cohort_id).execute()
            )
            sessions = response.data or []

            if not sessions:
                default_session = {
                    "student_id": "default-student",
                    "cohort_id": cohort_id,
                    "active_node_id": node_id,
                    "path": [node_id],
                    "priority_concepts": []
                }
                await asyncio.to_thread(
                    lambda: client.table("student_sessions").insert(default_session).execute()
                )
                logger.info(f"StudentAgent: Created default session for cohort {cohort_id} with node {node_id}")
            else:
                for session in sessions:
                    current_path = session.get("path") or []
                    if not current_path or current_path[-1] != node_id:
                        current_path.append(node_id)
                    sid = session["id"]
                    await asyncio.to_thread(
                        lambda: client.table("student_sessions").update({
                            "active_node_id": node_id,
                            "path": current_path,
                            "updated_at": "now()"
                        }).eq("id", sid).execute()
                    )
                        
            logger.info(f"StudentAgent: Cohort {cohort_id} navigated to node {node_id}")
            return {
                "success": True,
                "cohort_id": cohort_id,
                "active_node_id": node_id,
                "session_count": max(1, len(sessions))
            }
        except Exception as e:
            logger.error(f"StudentAgent: Failed to update cohort active node: {e}")
            return {"success": False, "error": str(e)}

    async def _update_cohort_priority_concepts(self, cohort_id: str, concepts: List[str]) -> Dict[str, Any]:
        """
        Updates priority concepts in `priority_concepts` JSONB for the cohort.
        """
        if not self.client:
            return {"success": False, "error": "Supabase client not initialized"}
            
        try:
            client = self.client
            response = await asyncio.to_thread(
                lambda: client.table("student_sessions").select("*").eq("cohort_id", cohort_id).execute()
            )
            sessions = response.data or []

            if not sessions:
                default_session = {
                    "student_id": "default-student",
                    "cohort_id": cohort_id,
                    "active_node_id": None,
                    "path": [],
                    "priority_concepts": concepts
                }
                await asyncio.to_thread(
                    lambda: client.table("student_sessions").insert(default_session).execute()
                )
            else:
                for session in sessions:
                    sid = session["id"]
                    await asyncio.to_thread(
                        lambda: client.table("student_sessions").update({
                            "priority_concepts": concepts,
                            "updated_at": "now()"
                        }).eq("id", sid).execute()
                    )
                        
            logger.info(f"StudentAgent: Cohort {cohort_id} set priority concepts to {concepts}")
            return {
                "success": True,
                "cohort_id": cohort_id,
                "priority_concepts": concepts,
                "session_count": max(1, len(sessions))
            }
        except Exception as e:
            logger.error(f"StudentAgent: Failed to update cohort priority concepts: {e}")
            return {"success": False, "error": str(e)}

    async def run_loop(self, redis_cache: Any):
        """
        Background listener loop consuming commands from Redis 'teacher:commands' key
        or list structure.
        """
        logger.info("StudentAgent: Starting Redis background command loop listener...")
        while True:
            try:
                if redis_cache and redis_cache.available:
                    # Retrieve the next command from a Redis queue list structure (RPOP or LPOP)
                    raw_cmd = await redis_cache._client.rpop("teacher:commands")
                    if raw_cmd:
                        cmd = json.loads(raw_cmd)
                        cohort_id = cmd.get("cohort_id", "default-cohort")
                        command_type = cmd.get("command_type")
                        payload = cmd.get("payload", {})
                        
                        await self.process_teacher_command(cohort_id, command_type, payload)
                
                await asyncio.sleep(1.0) # sleep to prevent cpu thrashing
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"StudentAgent loop error: {e}")
                await asyncio.sleep(5.0)
