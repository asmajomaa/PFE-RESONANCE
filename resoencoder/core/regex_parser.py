import re
import logging
from typing import Dict, Any, Optional, List

logger = logging.getLogger("regex_parser")

class RegexCommandParser:
    """
    Parser that utilizes high-performance, free regex and keyword matching
    to resolve 90% of routine teacher commands, bypassing paid LLM calls.
    """
    
    def __init__(self):
        # Compiled patterns for ultra-low latency execution
        self.goto_pattern = re.compile(
            r"\b(?:go\s+to|navigate\s+to|focus\s+on|show\s+node|open|select)\s+[\'\"]?([a-zA-Z0-9\s_\-\.\:\,\(\)\/\+]+)[\'\"]?", 
            re.IGNORECASE
        )
        self.stop_quiz_pattern = re.compile(
            r"\b(?:stop|end|cancel|close|finish)\s+(?:the\s+|current\s+|active\s+|our\s+)*(?:quiz|assessment|exercise|test)\b", 
            re.IGNORECASE
        )
        self.start_quiz_pattern = re.compile(
            r"\b(?:start|launch|give|generate|run)\s+(?:the\s+|current\s+|active\s+|our\s+)*(?:quiz|assessment|exercise|test)\s+(?:on|about|for)?\s*[\'\"]?([a-zA-Z0-9\s_\-\.\:\,\(\)\/\+]+)?[\'\"]?", 
            re.IGNORECASE
        )
        self.focus_concepts_pattern = re.compile(
            r"\b(?:focus\s+concepts|prioritize|study)\s+([a-zA-Z0-9\s_\-\.\:\,\(\)\/\+\,]+)", 
            re.IGNORECASE
        )

    def fuzzy_match_node(self, target_label: str, nodes: List[Dict[str, Any]]) -> Optional[int]:
        """
        Fuzzy match a string identifier to active nodes in the Neo4j/in-memory graph.
        """
        target_clean = target_label.strip().lower()
        if not target_clean:
            return None
            
        best_match = None
        best_score = 0.0
        
        for node in nodes:
            node_id = node.get("id")
            label = str(node.get("label", "")).strip().lower()
            pc = str(node.get("primary_concept", "")).strip().lower()
            
            if target_clean.isdigit() and int(target_clean) == node_id:
                return node_id
                
            if target_clean == label or target_clean == pc:
                return node_id
                
            score = 0.0
            if target_clean in label:
                score = len(target_clean) / len(label)
            elif label in target_clean:
                score = len(label) / len(target_clean)
                
            if score > best_score and score >= 0.4:
                best_score = score
                best_match = node_id
                
        return best_match

    def parse_command(self, text: str, active_nodes: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        """
        Attempt to parse a command from the input text using local regex.
        """
        text_clean = text.strip()
        
        goto_match = self.goto_pattern.search(text_clean)
        if goto_match:
            node_identifier = goto_match.group(1).strip()
            node_id = self.fuzzy_match_node(node_identifier, active_nodes)
            if node_id is not None:
                logger.info(f"Regex Parser matched 'go to node': {node_identifier} -> ID {node_id}")
                return {
                    "command_type": "NAVIGATE_NODE",
                    "payload": {
                        "node_id": str(node_id),
                        "node_label": node_identifier
                    }
                }
                
        if self.stop_quiz_pattern.search(text_clean):
            logger.info("Regex Parser matched 'stop quiz' command")
            return {
                "command_type": "STOP_QUIZ",
                "payload": {}
            }
            
        start_quiz_match = self.start_quiz_pattern.search(text_clean)
        if start_quiz_match:
            topic = start_quiz_match.group(1)
            topic_str = topic.strip() if topic else ""
            node_id = self.fuzzy_match_node(topic_str, active_nodes) if topic_str else None
            
            logger.info(f"Regex Parser matched 'start quiz' command for topic: {topic_str}")
            return {
                "command_type": "START_QUIZ",
                "payload": {
                    "topic": topic_str,
                    "node_id": str(node_id) if node_id is not None else None
                }
            }
            
        focus_match = self.focus_concepts_pattern.search(text_clean)
        if focus_match:
            concepts_raw = focus_match.group(1)
            concepts = [c.strip() for c in concepts_raw.split(",") if c.strip()]
            logger.info(f"Regex Parser matched 'focus concepts' command: {concepts}")
            return {
                "command_type": "FOCUS_CONCEPTS",
                "payload": {
                    "concepts": concepts
                }
            }
            
        return None
