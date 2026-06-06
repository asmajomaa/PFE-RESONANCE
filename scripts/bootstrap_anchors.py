import pandas as pd
import numpy as np
import os

def bootstrap_anchors():
    """Create a dummy gold_anchors.parquet to initialize the system.
    In production, this should be populated with 500 validated samples.
    """
    os.makedirs("data", exist_ok=True)
    
    # Dummy Anchor Data
    data = {
        "text": ["What is a variable?", "Explain the for loop syntax.", "Optimize this O(n^2) loop."],
        "final_label": ["fundamental", "procedural", "analytical"],
        "confidence": [1.0, 1.0, 1.0],
        "primary_concept": ["Variables", "Loops", "Optimization"]
    }
    
    df = pd.DataFrame(data)
    df.to_parquet("data/gold_anchors.parquet")
    print("[OK] Created data/gold_anchors.parquet (Bootstrap)")

if __name__ == "__main__":
    bootstrap_anchors()
