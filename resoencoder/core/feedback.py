import pandas as pd
import os
from typing import Dict, Any, List, Optional
import logging

class FeedbackManager:
    """Hardened Bayesian Truth Serum for teacher feedback.
    Weights teacher overrides by their historical accuracy relative to the Anchor Set.
    """
    
    def __init__(self, log_path: str = "data/experience_log.csv"):
        self.log_path = log_path
        self.trust_scores: Dict[str, float] = {} # teacher_id -> trust_score
        self._load_trust_scores()

    def _load_trust_scores(self):
        """Mock load: In production, this fetches from Supabase."""
        # For now, default all teachers to 0.5
        pass

    def add_feedback(self, teacher_id: str, document_id: str, original_label: str, new_label: str, confidence_in_override: float):
        """Log teacher feedback with trust-weighting."""
        trust = self.trust_scores.get(teacher_id, 0.5)
        
        # Bayesian Update (Simplified):
        # In a real system, we compare this new_label vs a Critic (Gemini Pro) 
        # to update the teacher's Trust Score.
        
        entry = {
            "teacher_id": teacher_id,
            "doc_id": document_id,
            "original": original_label,
            "override": new_label,
            "teacher_conf": confidence_in_override,
            "trust_weight": trust,
            "timestamp": pd.Timestamp.now()
        }
        
        df = pd.DataFrame([entry])
        header = not os.path.exists(self.log_path)
        df.to_csv(self.log_path, mode='a', header=header, index=False)
        
        logging.info(f"Feedback logged from {teacher_id} (Trust: {trust:.2f})")

    def get_high_trust_samples(self, threshold: float = 0.7) -> pd.DataFrame:
        """Retrieve samples for retraining that exceed trust threshold."""
        if not os.path.exists(self.log_path):
            return pd.DataFrame()
        df = pd.read_csv(self.log_path)
        return df[df["trust_weight"] >= threshold]

# Singleton
feedback_manager = FeedbackManager()
