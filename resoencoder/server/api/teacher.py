import os
import json
import logging
from fastapi import APIRouter, HTTPException, Depends, Body
from typing import Dict, Any, Optional, List
from pydantic import BaseModel

from resoencoder.core.regex_parser import RegexCommandParser
from resoencoder.agents.student_agent import StudentAgent

logger = logging.getLogger("api_teacher")

router = APIRouter(prefix="/api/teacher", tags=["Teacher"])

class TeacherCommandRequest(BaseModel):
    message: Optional[str] = None
    structured_command: Optional[Dict[str, Any]] = None
    cohort_id: str = "default-cohort"
    teacher_id: str = "default-teacher"

@router.get("/commands")
async def get_teacher_commands(cohort_id: str = "default-cohort"):
    """Get the history of commands executed by teachers."""
    # Use the app-level singleton — same instance whose run_loop() consumes Redis
    from resoencoder.server.main import student_agent
    agent = student_agent
    if not agent.client:
        return {"commands": []}
    try:
        response = agent.client.table("teacher_commands") \
            .select("*") \
            .eq("cohort_id", cohort_id) \
            .order("created_at", desc=True) \
            .limit(50) \
            .execute()
        return {"commands": response.data or []}
    except Exception as e:
        logger.error(f"Failed to fetch teacher commands: {e}")
        return {"commands": [], "error": str(e)}

@router.post("/command")
async def handle_teacher_command(
    request: TeacherCommandRequest,
    # Import engine from main to fetch active node context for matching
):
    """
    Handle natural language or structured JSON commands from the teacher.
    Uses Regex Command Parser for cost mitigation.
    """
    from resoencoder.server.main import engine
    if not engine:
        raise HTTPException(status_code=503, detail="Resonance Engine not initialized")

    cohort_id = request.cohort_id
    command_payload = None
    command_type = None

    # Retrieve current graph nodes for matching
    G = engine.graph.graph
    active_nodes = []
    for node_id in G.nodes():
        node_attr = G.nodes[node_id]
        metadata = node_attr.get('metadata', {})
        active_nodes.append({
            "id": int(node_id),
            "label": metadata.get('section_title', metadata.get('title', f"Node {node_id}")),
            "primary_concept": metadata.get('resonance_band', 'unknown')
        })

    # Case A: Structured Command sent directly from UI (clicks, sliders)
    if request.structured_command:
        command_payload = request.structured_command.get("payload", {})
        command_type = request.structured_command.get("command_type")
        logger.info(f"Teacher API: Direct structured command received: {command_type}")

    # Case B: Natural Language message sent from chat input
    elif request.message:
        text = request.message.strip()
        # 1. Regex & Keyword cost-mitigation check (FREE ROUTE)
        parser = RegexCommandParser()
        matched = parser.parse_command(text, active_nodes)
        
        if matched:
            command_type = matched["command_type"]
            command_payload = matched["payload"]
            logger.info(f"Teacher API: Local parser successfully resolved command: {command_type}")
        else:
            # 2. LLM Call via Anthropic Claude (PAID ROUTE)
            logger.info("Teacher API: Falling back to Anthropic Claude for NLP command parsing...")
            prompt = f"""
            You are a pedagogical command parser. Your job is to translate a teacher's instruction into a single, valid JSON command matching this structure:
            {{
                "command_type": "NAVIGATE_NODE" | "FOCUS_CONCEPTS" | "START_QUIZ" | "STOP_QUIZ",
                "payload": {{ ... }}
            }}

            ACTIVE GRAPH NODES AVAILABLE:
            {json.dumps(active_nodes, indent=2)}

            TEACHER INSTRUCTION: "{text}"

            JSON OUTPUT (No markdown, no fences):
            """
            
            try:
                # Use engine's configured Anthropic provider directly
                provider_name = engine.generator._primary_provider
                provider = engine.generator._providers.get(provider_name)
                
                if not provider:
                    raise ValueError(f"No active provider for {provider_name}")
                
                response = await provider.generate([
                    {"role": "user", "content": prompt}
                ], temperature=0.0)
                
                content = response.get("content", "")
                parsed = engine.generator._extract_json(content)
                command_type = parsed.get("command_type")
                command_payload = parsed.get("payload", {})
            except Exception as llm_err:
                logger.error(f"Teacher API: Anthropic parsing failed: {llm_err}")
                raise HTTPException(status_code=500, detail=f"NLP Parsing Error: {str(llm_err)}")

    if not command_type:
        raise HTTPException(status_code=400, detail="Could not resolve command type from input.")

    # 3. Queue command to Redis for background StudentAgent loop if available, else sync execute fallback
    queued = False
    execution_result = None

    try:
        from resoencoder.server.main import redis_cache
        if redis_cache and redis_cache.available:
            await redis_cache._client.lpush("teacher:commands", json.dumps({
                "cohort_id": cohort_id,
                "command_type": command_type,
                "payload": command_payload
            }))
            logger.info("Teacher API: Command successfully queued in Redis.")
            queued = True
        else:
            logger.info("Teacher API: Redis unavailable. Executing command synchronously...")
            from resoencoder.server.main import student_agent
            execution_result = await student_agent.process_teacher_command(cohort_id, command_type, command_payload)
    except Exception as err:
        logger.warning(f"Teacher API: Failed queue/process command: {err}. Executing synchronously...")
        try:
            from resoencoder.server.main import student_agent
            execution_result = await student_agent.process_teacher_command(cohort_id, command_type, command_payload)
        except Exception as fallback_err:
            logger.error(f"Teacher API: Synchronous fallback failed: {fallback_err}")
            raise HTTPException(status_code=500, detail=f"Failed to process command: {str(fallback_err)}")

    return {
        "success": True,
        "resolved_command": {
            "command_type": command_type,
            "payload": command_payload
        },
        "queued": queued,
        "execution": execution_result
    }
