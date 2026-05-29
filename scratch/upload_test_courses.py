import os
import requests

API_URL = "http://localhost:8000"
ROOM_ID = "1"  # "Neural Network Synapse Mapping" from the front-end mock/storage

test_files = [
    {
        "name": "Math ( Distributions )",
        "path": r"c:\Users\ROG\OneDrive\resonance_engin\resonance_engin\data\prob_stats_course\ch03_distributions.txt",
        "type": "theory"
    },
    {
        "name": "Machine Learning ( Intro )",
        "path": r"c:\Users\ROG\OneDrive\resonance_engin\resonance_engin\data\ml_course\ch01_introduction_to_ml.txt",
        "type": "theory"
    },
    {
        "name": "Data Science ( NumPy )",
        "path": r"c:\Users\ROG\OneDrive\resonance_engin\resonance_engin\data\python_ds_course\ch01_numpy_and_vectorized_computation.txt",
        "type": "theory"
    }
]

print("Starting direct full-stack ingestion test...")

for item in test_files:
    path = item["path"]
    name = item["name"]
    content_type = item["type"]
    
    if not os.path.exists(path):
        print(f"File not found: {path}")
        continue
        
    print(f"Ingesting {name} from {os.path.basename(path)}...")
    
    try:
        with open(path, "rb") as f:
            files = {
                "file": (os.path.basename(path), f, "text/plain")
            }
            data = {
                "content_type": content_type,
                "room_id": ROOM_ID
            }
            
            response = requests.post(f"{API_URL}/upload", files=files, data=data)
            
            if response.status_code == 200:
                result = response.json()
                print(f"Ingestion successful! Node ID: {result.get('id')} | Title: {result.get('title')}")
            else:
                print(f"Ingestion failed with status {response.status_code}: {response.text}")
                
    except Exception as e:
        print(f"Connection error: {e}")

print("Ingestion test finished!")
