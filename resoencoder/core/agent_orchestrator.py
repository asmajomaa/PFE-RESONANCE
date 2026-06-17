"""
Pedagogical Orchestrator - Agentic RAG Control Loop
===================================================

A lightweight ReAct (Reason-Act) orchestrator for multi-hop pedagogical reasoning.
Enables the Resonance Engine to:
1. Decompose complex queries into sub-tasks.
2. Coordinate multi-source retrieval (Graph, Vector DB, Vision).
3. Synthesize high-fidelity LaTeX/JSON content.
"""

import logging
import json
import re
import time
import os
from typing import Any, Dict, List, Optional, Callable
from dataclasses import dataclass, field
import asyncio

VISUAL_ENABLED = os.getenv("RESONANCE_VISUAL_ENABLED", "true").lower() != "false"

@dataclass
class Tool:
    """Represents a tool the agent can call."""
    name: str
    description: str
    func: Callable
    parameters: Dict[str, Any]

class PedagogicalOrchestrator:
    """The central agentic brain coordinating pedagogical reasoning."""
    
    def __init__(self, labeler: Any, generator: Any):
        self.labeler = labeler
        self.generator = generator
        self.logger = logging.getLogger("pedagogical_orchestrator")
        self.tools: Dict[str, Tool] = {}
        self.memory: List[Dict[str, str]] = []
        
        # Register core pedagogical tools
        self._register_default_tools()

    def _register_default_tools(self):
        """Register the built-in pedagogical tools."""
        self.tools["SearchGraph"] = Tool(
            name="SearchGraph",
            description="Find similar concepts and their resonance connections in the knowledge field.",
            func=self._tool_search_graph,
            parameters={"query": "str"}
        )
        self.tools["VisualAnalyze"] = Tool(
            name="VisualAnalyze",
            description="Analyze a diagram or image and return its LaTeX/Pedagogical description.",
            func=self._tool_visual_analyze,
            parameters={"image_url": "str"}
        )
        self.tools["SynthesizeLesson"] = Tool(
            name="SynthesizeLesson",
            description="Final tool: Synthesizes a multi-part lesson/exam based on collected evidence.",
            func=self._tool_synthesize,
            parameters={"concept": "str", "evidence": "list"}
        )

    # --- Tool Implementation Stubs ---
    async def _tool_search_graph(self, query: str) -> str:
        self.logger.info(f"Tool Action: Searching graph for '{query}'")
        return f"GRAPH_RESULTS: Found connections between '{query}' and prerequisites."

    async def _tool_visual_analyze(self, image_url: str) -> str:
        self.logger.info(f"Tool Action: Analyzing visual at '{image_url}'")
        return "VISION_RESULTS: Diagram shows a 2D vector addition scenario."

    async def _tool_synthesize(self, concept: str, evidence: List[str]) -> Dict[str, Any]:
        self.logger.info(f"Tool Action: Synthesizing final content for '{concept}'")
        return await self.generator.generate_exam(concept, difficulty=7.0)

    # --- ReAct Logic ---
    async def reason(self, task: str, max_hops: int = 3, has_visuals: bool = True) -> Dict[str, Any]:
        """Execute the ReAct loop: Thought -> Action -> Observation.

        max_hops bounds the number of (slow) LLM reasoning calls. The IntentRouter
        already answers common student questions with zero LLM calls, so this loop is
        the rare fallback for genuinely multi-step queries; 3 hops keeps it responsive.
        """
        # Dynamic tool filtering based on actual visuals and global enable flag
        active_tools = {}
        for k, v in self.tools.items():
            if k == "VisualAnalyze" and (not has_visuals or not VISUAL_ENABLED):
                continue
            active_tools[k] = v.description

        system_prompt = f"""
SYSTEM: You are the Resonance Pedagogical Orchestrator. 
GOAL: Solve the user's task by breaking it down and using tools.

AVAILABLE TOOLS:
{json.dumps(active_tools, indent=2)}

FORMAT:
Thought: Describe what you need to do.
Action: ToolName(args)
Observation: Result of the tool.
... (repeat if needed)
Final Answer: The result.

TASK: {task}
"""
        history = [{"role": "system", "content": system_prompt}]
        
        for hop in range(max_hops):
            # 1. Thought & Action
            content = await self.generator.generate_reasoning(task, history)
            
            self.logger.info(f"Hop {hop} Reasoning:\n{content}")
            
            # Parse Action: Action: ToolName(args)
            action_match = re.search(r"Action:\s*(\w+)\((.*)\)", content)
            if not action_match:
                history.append({"role": "assistant", "content": content})
                self.memory = history
                if "Final Answer:" in content:
                    return {"result": content.split("Final Answer:")[1].strip()}
                # If no tool and no final answer, just return the content as a best effort
                return {"result": content.strip()}
                
            tool_name = action_match.group(1)
            tool_args = action_match.group(2)
            
            # 2. Execute Action
            if tool_name in self.tools:
                obs = await self.tools[tool_name].func(tool_args.strip("'\""))
                history.append({"role": "assistant", "content": content})
                history.append({"role": "user", "content": f"Observation: {obs}"})
            else:
                history.append({"role": "assistant", "content": f"Error: Tool {tool_name} not found."})
                
        self.memory = history # Persist history for engine analysis
        return {"error": "Max hops reached without synthesis."}
