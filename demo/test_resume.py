
import sys
import os
import torch

# Add parent to path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from resoencoder.applications.resume_matcher import ResumeResonanceEngine

def test_resume_matching():
    print("👔 Initializing Resume Resonance Engine...")
    engine = ResumeResonanceEngine(frequency_dim=64)

    # 1. Define Valid Profiles
    senior_job = """
    We are looking for a Lead AI Architect. 
    Responsibilities:
    - Design scalable neural network architectures.
    - Define technical strategy for the resonance engine.
    - Optimize high-dimensional vector spaces.
    """
    
    # Candidate 1: Real Senior (Resonant)
    senior_resume = """
    Experience: 10 years in Deep Learning.
    - Architected distributed training systems using Triton.
    - Developed novel spectral transformation layers.
    - Led a team of 15 PhD researchers.
    """

    # Candidate 2: Junior (Dissonant - Red Shift)
    junior_resume = """
    I am a computer science student.
    - I know how to run Python scripts.
    - I fixed a bug in a neural network once.
    - I am eager to learn about architecture.
    """
    
    # Candidate 3: Keyword Stuffer (High Semantic, Low Harmonic?)
    # Often keyword stuffers use the right words but in disjointed context.
    # Our engine might catch this if the frequency pattern is erratic.
    stuffer_resume = """
    AI Architect strategy optimization. Neural network scalable design.
    High dimensional vector spaces. Resonance engine technical strategy.
    """

    print("\n🔍 Analyzing Candidates for 'Lead AI Architect'...")
    
    candidates = [
        ("Senior", senior_resume),
        ("Junior", junior_resume),
        ("Stuffer", stuffer_resume)
    ]

    for name, text in candidates:
        print(f"\n--- Candidate: {name} ---")
        analysis = engine.analyze_fit(text, senior_job)
        
        score = analysis['match_score']
        status = analysis['fit_status']
        rec = analysis['recommendation']
        shift = analysis['metrics']['spectral_shift']
        
        print(f"Match Score: {score:.3f}")
        print(f"Status:      {status}")
        print(f"Spectral Shift: {shift:.3f}")
        print(f"Recommendation: {rec}")

if __name__ == "__main__":
    test_resume_matching()
