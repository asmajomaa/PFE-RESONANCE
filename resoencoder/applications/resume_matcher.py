
import numpy as np
from typing import Dict, Any, List, Tuple
from ..core.engine import ResonanceEngine

class ResumeResonanceEngine(ResonanceEngine):
    """
    Specialized Resonance Engine for HR & Recruitment.
    Matches Candidates (Resumes) to Job Descriptions (IDs) based on
    Cognitive Frequency Alignment, not just keyword matching.
    """

    def analyze_fit(self, resume_text: str, job_description: str) -> Dict[str, Any]:
        """
        Calculates the resonance fit between a resume and a job.
        Returns a detailed report including the 'Spectral Shift' (Over/Under-qualified).
        """
        # 1. Encode both inputs into Resonance Signatures
        # We use 'theory' mode for Job logic (it's the ground truth) 
        # and 'exercise' mode for Resume (it's the application/action), 
        # or just 'theory' for both for simplicity. Let's use 'theory'.
        resume_sig = self.encoder.encode_text(resume_text, content_type='theory')
        job_sig = self.encoder.encode_text(job_description, content_type='theory')

        # 2. Calculate Base Resonance (The Standard Engine Score)
        # This accounts for Semantic Similarity + Harmonic Match
        base_match = self.calculator.calculate_resonance(resume_sig, job_sig)
        resonance_score = base_match['score']

        # 3. HR-Specific Analysis: "Spectral Shift"
        # We analyze the Frequency Profiles to detect Dissonance.
        res_profile = resume_sig['frequency_profile'] # Shape (64,)
        job_profile = job_sig['frequency_profile']

        # Calculate 'Spectral Centroid' (Center of Mass of the frequency)
        # Low Centroid = Fundamental/Procedural (Junior/Execution)
        # High Centroid = Abstract/Creative (Senior/Strategy)
        bands = np.arange(len(res_profile))
        res_centroid = np.sum(res_profile * bands) / (np.sum(res_profile) + 1e-9)
        job_centroid = np.sum(job_profile * bands) / (np.sum(job_profile) + 1e-9)

        # Shift: Positive = Resume is "Higher Frequency" than Job (Overqualified?)
        #        Negative = Resume is "Lower Frequency" than Job (Underqualified?)
        spectral_shift = res_centroid - job_centroid

        # 4. Interpret the Shift
        status = "Perfect Fit"
        recommendation = "Hire"
        
        # Thresholds (tunable via Brain Plasticity in future)
        if spectral_shift > 5.0:
            status = "Overqualified (Blue Shift)"
            recommendation = "Risk of boredom. Offer leadership role."
        elif spectral_shift < -5.0:
            status = "Underqualified (Red Shift)"
            recommendation = "High training cost required."
        elif resonance_score < 0.4:
            status = "Dissonant"
            recommendation = "Reject - Fundamental skills missing."

        return {
            "match_score": float(resonance_score),  # 0 to 1
            "fit_status": status,
            "recommendation": recommendation,
            "metrics": {
                "resume_centroid": float(res_centroid),
                "job_centroid": float(job_centroid),
                "spectral_shift": float(spectral_shift),
                "semantic_similarity": float(base_match['components']['conceptual_similarity']),
                "harmonic_match": float(base_match['components']['harmonic_match'])
            }
        }
