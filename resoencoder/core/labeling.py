import logging
from typing import Dict, Any, List, Optional, Tuple
from dataclasses import dataclass
import numpy as np

@dataclass
class LabelConsensus:
    text: str
    proposed_band: str
    confidence: float
    is_consensus: bool
    critic_feedback: str
    final_label: Optional[str] = None

class ActorCriticLabeler:
    """Hardened Actor-Critic v2 Labeler for pedagogical data.
    Actor: SetFit (Fast inference)
    Critic: Gemini (Deep reasoning)
    """
    
    def __init__(self, actor: Any, critic: Any):
        self.actor = actor # ResonanceEncoder
        self.critic = critic # Gemini/Flash wrapper
        self.logger = logging.getLogger("actor_critic_labeler")

    async def label_document(self, text: str) -> LabelConsensus:
        """Label a document using the consensus loop."""
        # 1. Actor Proposes (SetFit)
        from .encoder import DocumentInput
        actor_result = self.actor.encode_documents([DocumentInput(text=text)])[0]
        proposed_band = actor_result.primary_concept # Bloom's band
        actor_confidence = actor_result.confidence
        
        # 2. Critic Validates (Gemini)
        critic_prompt = f"""
        TASK: Validate the pedagogical difficulty of the following text.
        TEXT: {text}
        
        PROPOSED CATEGORY: {proposed_band}
        
        CRITIQUE CRITERIA:
        - Fundamental: Definitions, facts, simple recall.
        - Procedural: How-to, algorithms, following steps.
        - Analytical: Comparing, contrasting, explaining 'why'.
        - Applicative: Solving new problems using existing tools.
        - Creative: Synthesizing new ideas, high-order design.
        
        RESPONSE FORMAT (JSON):
        {{
            "is_correct": bool,
            "corrected_category": "string or null",
            "reasoning": "string"
        }}
        """
        
        critic_resp = await self.critic.generate_json(critic_prompt)
        is_correct = critic_resp.get("is_correct", False)
        corrected = critic_resp.get("corrected_category")
        
        # 3. Consensus Logic
        is_consensus = is_correct and (corrected is None or corrected == proposed_band)
        
        final_label = proposed_band if is_consensus else corrected
        
        return LabelConsensus(
            text=text,
            proposed_band=proposed_band,
            confidence=actor_confidence,
            is_consensus=is_consensus,
            critic_feedback=critic_resp.get("reasoning", ""),
            final_label=final_label
        )

    async def batch_label(self, documents: List[str]) -> List[LabelConsensus]:
        """Process a batch of documents."""
        results = []
        for doc in documents:
            results.append(await self.label_document(doc))
        return results
