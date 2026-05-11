import os
import numpy as np
import logging
import pickle

# Setup Logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger("build_anchors")

from resoencoder.core.encoder import ResonanceEncoder, EncoderConfig

# Bloom's Taxonomy High-Quality Anchor Phrases
ANCHOR_PHRASES = {
    "Fundamental": [
        "Define the concept of",
        "What is the definition of",
        "Identify the key parts of",
        "List the basic elements of",
        "Describe the main characteristics",
        "Explain the fundamental theory behind",
        "Recall the facts about",
        "Summarize the core idea of",
        "State the rule for",
        "Recognize the pattern in"
    ],
    "Procedural": [
        "Calculate the value of",
        "Apply the formula to solve",
        "Demonstrate how to use",
        "Execute the procedure for",
        "Implement the algorithm in",
        "Use this method to find",
        "Show the step-by-step process",
        "Solve the equation using",
        "Perform the calculation",
        "Illustrate the application of"
    ],
    "Analytical": [
        "Analyze the relationship between",
        "Compare and contrast these two",
        "Categorize the different types of",
        "Examine the structure of",
        "Deconstruct the argument into",
        "Identify the underlying causes",
        "Differentiate between the concepts",
        "Investigate the mechanism of",
        "Break down the problem into",
        "Determine the correlation between"
    ],
    "Evaluative": [
        "Evaluate the effectiveness of",
        "Critique the proposed solution",
        "Justify your choice of method",
        "Assess the validity of the claim",
        "Argue for or against the use of",
        "Judge the quality based on",
        "Recommend the best approach for",
        "Defend your position on",
        "Appraise the impact of",
        "Measure the performance against"
    ],
    "Creative": [
        "Design a new system to",
        "Invent a novel solution for",
        "Create an original model of",
        "Formulate a hypothesis about",
        "Construct a framework that",
        "Develop a comprehensive plan",
        "Propose an alternative strategy",
        "Synthesize these ideas into",
        "Generate a creative approach to",
        "Build a prototype that demonstrates"
    ]
}

def build_band_anchors():
    config = EncoderConfig(model_name="nomic-ai/nomic-embed-text-v1.5", device="cuda", enable_cache=False)
    encoder = ResonanceEncoder(config)
    
    # Initialize cache directory
    cache_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), ".encoder_cache")
    os.makedirs(cache_dir, exist_ok=True)
    
    band_anchors = {}
    
    for band, phrases in ANCHOR_PHRASES.items():
        logger.info(f"Computing anchor for band: {band} ({len(phrases)} phrases)")
        # Get embeddings for all phrases in this band
        embeddings = encoder.compute_embeddings(phrases)
        
        # Compute the mean vector
        mean_vector = np.mean(embeddings, axis=0)
        
        # L2 Normalize the mean vector to ensure cosine similarity calculation works correctly later
        norm = np.linalg.norm(mean_vector)
        if norm > 0:
            mean_vector = mean_vector / norm
            
        band_anchors[band] = mean_vector
        
    output_path = os.path.join(cache_dir, "band_anchors.pkl")
    with open(output_path, "wb") as f:
        pickle.dump(band_anchors, f)
        
    logger.info(f"Successfully saved 5 Cognitive Band Anchors to {output_path}")

if __name__ == "__main__":
    build_band_anchors()
