import requests
import time

BASE_URL = "http://localhost:8000"

def test_broadcast():
    print("--- Testing Broadcast Creation ---")
    payload = {
        "label": "Quantum Phase Persistence Test",
        "teacher": "Dr. Aris Thorne",
        "node_id": "1"
    }
    headers = {
        "X-Jules-Token": "AQ.Ab8RN6KGN18RibAMfs5BbGS5zuSvdFdPSfX3ZCb9zimkD2gOHw"
    }
    r = requests.post(f"{BASE_URL}/broadcast", json=payload, headers=headers)
    print(f"Status: {r.status_code}")
    print(f"Response: {r.json()}")
    
    print("\n--- Verifying Broadcast Exists ---")
    r = requests.get(f"{BASE_URL}/broadcasts")
    broadcasts = r.json()
    print(f"Total Broadcasts: {len(broadcasts)}")
    for b in broadcasts:
        print(f" - {b.get('label')}")

if __name__ == "__main__":
    test_broadcast()
