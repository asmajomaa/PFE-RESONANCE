import os
import logging
from typing import Dict, Any, Optional
try:
    from supabase import create_client, Client
    SUPABASE_AVAILABLE = True
except ImportError:
    SUPABASE_AVAILABLE = False
    from typing import Any
    create_client = Any # type: ignore
    Client = Any # type: ignore

logger = logging.getLogger("mastery_manager")

class MasteryManager:
    """
    Handles persistence of student mastery levels in Supabase.
    Integrates with ResonanceEngine's resonance scores to calculate progress.
    """
    
    def __init__(self):
        self.url = os.getenv("NEXT_PUBLIC_SUPABASE_URL")
        self.key = os.getenv("NEXT_PUBLIC_SUPABASE_ANON_KEY")
        self.client: Optional[Client] = None
        
        if self.url and self.key:
            try:
                self.client = create_client(self.url, self.key)
                logger.info("MasteryManager: Supabase client initialized.")
            except Exception as e:
                logger.error(f"MasteryManager: Failed to initialize Supabase: {e}")
        else:
            logger.warning("MasteryManager: Supabase credentials missing. Mastery tracking will be local-only.")

    def update_student_progress(
        self, 
        student_id: str, 
        node_id: str, 
        resonance_score: float
    ) -> Dict[str, Any]:
        """
        Updates the mastery score for a specific student and concept.
        
        Algorithm:
        New Mastery = (Old Mastery * 0.7) + (Resonance Score * 0.3)
        This ensures progress is incremental and rewards consistent high resonance.
        """
        if not self.client:
            return {"success": False, "error": "Supabase client not initialized"}
            
        try:
            # 1. Fetch existing mastery
            response = self.client.table("student_mastery") \
                .select("*") \
                .eq("student_id", student_id) \
                .eq("node_id", node_id) \
                .execute()
            
            existing = response.data[0] if response.data else None
            
            if existing:
                old_score = existing.get("mastery_score", 0.0)
                count = existing.get("interaction_count", 1)
                # Exponential moving average for mastery
                new_score = (old_score * 0.7) + (resonance_score * 0.3)
                
                update_data = {
                    "mastery_score": round(new_score, 4),
                    "interaction_count": count + 1,
                    "last_resonance": resonance_score,
                    "updated_at": "now()"
                }
                
                self.client.table("student_mastery") \
                    .update(update_data) \
                    .eq("student_id", student_id) \
                    .eq("node_id", node_id) \
                    .execute()
            else:
                # First time interaction
                insert_data = {
                    "student_id": student_id,
                    "node_id": node_id,
                    "mastery_score": round(resonance_score, 4),
                    "interaction_count": 1,
                    "last_resonance": resonance_score
                }
                self.client.table("student_mastery").insert(insert_data).execute()
                new_score = resonance_score
            
            return {
                "success": True, 
                "student_id": student_id, 
                "node_id": node_id, 
                "new_mastery": new_score
            }
            
        except Exception as e:
            logger.error(f"Failed to update mastery: {e}")
            return {"success": False, "error": str(e)}

    def get_student_roadmap(self, student_id: str) -> Dict[str, Any]:
        """Fetch all mastered concepts for a student to build a visual roadmap."""
        if not self.client:
            return {"success": False, "error": "Supabase client not initialized"}
            
        try:
            response = self.client.table("student_mastery") \
                .select("node_id, mastery_score") \
                .eq("student_id", student_id) \
                .execute()
            return {"success": True, "mastery": response.data}
        except Exception as e:
            return {"success": False, "error": str(e)}
