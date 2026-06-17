import logging
from typing import Dict, Any
from resoencoder.core.supabase_factory import make_supabase_client

logger = logging.getLogger("mastery_manager")

class MasteryManager:
    """
    Handles persistence of student mastery levels in Supabase.
    Integrates with ResonanceEngine's resonance scores to calculate progress.

    Mastery is tracked per (student, concept) with Bayesian Knowledge Tracing (BKT):
      P(L0)  prior probability the student already knows the concept
      P(T)   probability of learning the concept after a practice opportunity
      P(G)   probability of guessing correctly when not known
      P(S)   probability of slipping (wrong) even when known
    """

    # Standard default BKT parameters (can later be learned per-concept via EM).
    P_L0 = 0.20
    P_T  = 0.30
    P_G  = 0.25
    P_S  = 0.10
    MASTERY_THRESHOLD = 0.80   # >= => mastered
    GAP_THRESHOLD     = 0.50   # <  => learning gap

    def __init__(self):
        self.client = make_supabase_client()
        # In-memory fallback so adaptivity works even if Supabase is unreachable
        # (this network blocks some external services). Keyed by (student, node).
        self._local: Dict[tuple, Dict[str, Any]] = {}
        if self.client:
            logger.info("MasteryManager: Supabase client initialized.")
        else:
            logger.warning("MasteryManager: Supabase credentials missing. Mastery tracking will be local-only.")

    # ── Bayesian Knowledge Tracing ───────────────────────────────────────────
    def _bkt_update(self, prior: float, score: float) -> float:
        """One BKT opportunity. `score` in [0,1] is the (soft) correctness signal.

        Posterior is a score-weighted blend of the correct/incorrect BKT
        conditionals, followed by the learning transition. This supports both
        binary answers (score in {0,1}) and fractional quiz scores.
        """
        p_l = min(max(prior, 1e-6), 1 - 1e-6)
        s = min(max(score, 0.0), 1.0)
        # Condition on observed response
        post_correct = (p_l * (1 - self.P_S)) / (p_l * (1 - self.P_S) + (1 - p_l) * self.P_G)
        post_incorrect = (p_l * self.P_S) / (p_l * self.P_S + (1 - p_l) * (1 - self.P_G))
        cond = s * post_correct + (1 - s) * post_incorrect
        # Learning transition (the act of practising teaches the concept)
        return float(cond + (1 - cond) * self.P_T)

    def update_with_bkt(self, student_id: str, node_id: str, score: float) -> Dict[str, Any]:
        """Update a concept's mastery using BKT given a quiz/exercise score in [0,1]."""
        node_id = str(node_id)
        prior = self._get_mastery(student_id, node_id)
        if prior is None:
            prior = self.P_L0
        new_mastery = self._bkt_update(prior, score)
        self._persist(student_id, node_id, new_mastery, score)
        return {
            "success": True,
            "student_id": student_id,
            "node_id": node_id,
            "prior_mastery": round(prior, 4),
            "new_mastery": round(new_mastery, 4),
            "mastered": new_mastery >= self.MASTERY_THRESHOLD,
            "method": "bkt",
        }

    # ── Read / persist helpers (Supabase + local fallback) ───────────────────
    def _get_mastery(self, student_id: str, node_id: str) -> Any:
        key = (student_id, str(node_id))
        if self.client:
            try:
                resp = self.client.table("student_mastery").select("mastery_score") \
                    .eq("student_id", student_id).eq("node_id", str(node_id)).execute()
                if resp.data:
                    return float(resp.data[0]["mastery_score"])
            except Exception as e:
                logger.warning(f"Mastery read failed, using local cache: {e}")
        row = self._local.get(key)
        return row["mastery_score"] if row else None

    def _persist(self, student_id: str, node_id: str, mastery: float, last_score: float) -> None:
        key = (student_id, str(node_id))
        prev = self._local.get(key, {})
        count = prev.get("interaction_count", 0) + 1
        record = {"mastery_score": round(mastery, 4), "interaction_count": count,
                  "last_resonance": round(last_score, 4)}
        self._local[key] = record  # always keep a local copy
        if not self.client:
            return
        try:
            existing = self.client.table("student_mastery").select("id") \
                .eq("student_id", student_id).eq("node_id", str(node_id)).execute()
            if existing.data:
                self.client.table("student_mastery").update({**record, "updated_at": "now()"}) \
                    .eq("student_id", student_id).eq("node_id", str(node_id)).execute()
            else:
                self.client.table("student_mastery") \
                    .insert({"student_id": student_id, "node_id": str(node_id), **record}).execute()
        except Exception as e:
            logger.warning(f"Mastery persist to Supabase failed (kept local): {e}")

    def get_mastery_map(self, student_id: str) -> Dict[str, float]:
        """Return {node_id: mastery_score} for a student (Supabase + local cache merged)."""
        out: Dict[str, float] = {}
        roadmap = self.get_student_roadmap(student_id)
        if isinstance(roadmap, dict) and roadmap.get("success"):
            for m in roadmap.get("mastery", []):
                try:
                    out[str(m["node_id"])] = float(m["mastery_score"])
                except (KeyError, TypeError, ValueError):
                    continue
        for (sid, nid), row in self._local.items():
            if sid == student_id:
                out[nid] = row["mastery_score"]   # local is freshest
        return out

    def get_gaps(self, student_id: str, threshold: Any = None) -> Dict[str, Any]:
        """Concepts whose mastery is below the gap threshold (learning gaps)."""
        thr = self.GAP_THRESHOLD if threshold is None else float(threshold)
        roadmap = self.get_student_roadmap(student_id)
        mastery = roadmap.get("mastery", []) if roadmap.get("success") else []
        # merge local cache (covers offline-written mastery)
        seen = {str(m["node_id"]): float(m["mastery_score"]) for m in mastery}
        for (sid, nid), row in self._local.items():
            if sid == student_id:
                seen[nid] = row["mastery_score"]
        gaps = [{"node_id": nid, "mastery_score": round(score, 4)}
                for nid, score in seen.items() if score < thr]
        gaps.sort(key=lambda g: g["mastery_score"])
        return {"success": True, "student_id": student_id, "threshold": thr, "gaps": gaps}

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
