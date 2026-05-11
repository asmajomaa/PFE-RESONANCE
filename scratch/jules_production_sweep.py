import requests
import os
import time

# --- Configuration ---
API_URL = "http://localhost:8000"
JULES_TOKEN = "AQ.Ab8RN6KGN18RibAMfs5BbGS5zuSvdFdPSfX3ZCb9zimkD2gOHw"

def test_security_hardening():
    print(" Testing Security Hardening...")
    
    # 1. Test Ingest without token (Should fail 403)
    try:
        res = requests.post(f"{API_URL}/ingest", json={"text": "Fail test", "title": "SecTest"})
        print(f" Ingest without token: {res.status_code} (Expected 403/422 if no header)")
    except Exception as e:
        print(f" Connection failed as expected or handled: {e}")

    # 2. Test Ingest with correct token
    headers = {"X-Jules-Token": JULES_TOKEN}
    payload = {
        "text": "Quantum Entanglement is a physical phenomenon that occurs when a pair or group of particles is generated, interact, or share spatial proximity in a way such that the quantum state of each particle of the pair or group cannot be described independently of the state of the others.",
        "title": "Quantum Entanglement",
        "content_type": "theory"
    }
    res = requests.post(f"{API_URL}/ingest", json=payload, headers=headers)
    if res.status_code == 200:
        print(" Ingest with Jules Token successful!")
        node_id = res.json().get("node_id")
        return node_id
    else:
        print(f" Ingest failed: {res.status_code} - {res.text}")
        return None

def test_quiz_generation(node_id):
    if not node_id: return
    print(f" Testing Quiz Generation for Node {node_id}...")
    res = requests.get(f"{API_URL}/quiz/{node_id}")
    if res.status_code == 200:
        data = res.json()
        print(f" Quiz Generated: {len(data.get('questions', []))} questions found.")
        # Verify structure
        for q in data['questions']:
            print(f"   - Question: {q['question'][:50]}...")
            print(f"   - Options: {q['options']}")
            print(f"   - Correct Answer: {q['correct_answer']}")
        return data
    else:
        print(f" Quiz generation failed: {res.status_code}")
        return None

def test_mastery_update(node_id):
    if not node_id: return
    print(f" Testing Mastery Update for Node {node_id}...")
    headers = {"X-Jules-Token": JULES_TOKEN}
    payload = {
        "student_id": "jules_system_agent",
        "node_id": str(node_id),
        "score": 0.95
    }
    res = requests.post(f"{API_URL}/mastery/update", json=payload, headers=headers)
    if res.status_code == 200:
        print("Mastery Update successful!")
    else:
        print(f" Mastery Update failed: {res.status_code} - {res.text}")

if __name__ == "__main__":
    # Note: Backend must be running
    node_id = test_security_hardening()
    if node_id:
        test_quiz_generation(node_id)
        test_mastery_update(node_id)
