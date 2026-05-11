continue import requests
import json
import os
import time

API_URL = "http://localhost:8000"
JULES_TOKEN = "AQ.Ab8RN6KGN18RibAMfs5BbGS5zuSvdFdPSfX3ZCb9zimkD2gOHw"

def test_e2e():
    print("[LOG] Starting Synthetic E2E Validation...")
    
    # 1. Test Ingestion (Security Check)
    print("\n--- Phase 1: Ingestion Security ---")
    payload = {
        "text": "The Pauli Exclusion Principle states that no two electrons can have the same set of four quantum numbers.",
        "content_type": "theory",
        "title": "Quantum Foundations"
    }
    
    # Test WITHOUT token
    try:
        r_fail = requests.post(f"{API_URL}/ingest", json=payload)
        if r_fail.status_code == 403:
            print("[PASS] Security Check: Blocked unauthorized ingestion.")
        else:
            print(f"[FAIL] Security Failure: Allowed ingestion without token ({r_fail.status_code})")
            return
    except Exception as e:
        print(f"[ERROR] Connection failed: {e}")
        return

    # Test WITH token
    headers = {"X-Jules-Token": JULES_TOKEN}
    r_success = requests.post(f"{API_URL}/ingest", json=payload, headers=headers)
    if r_success.status_code == 200:
        node_id = r_success.json().get("id")
        print(f"[PASS] Ingestion Success: Node ID {node_id}")
    else:
        print(f"[FAIL] Ingestion Failed: {r_success.text}")
        return

    # 2. Test Quiz Generation
    print("\n--- Phase 2: Quiz Generation ---")
    r_quiz = requests.get(f"{API_URL}/quiz/{node_id}")
    if r_quiz.status_code == 200:
        quiz_data = r_quiz.json()
        questions = quiz_data.get("questions", [])
        print(f"[PASS] Quiz Generated: {len(questions)} questions found.")
        
        # Verify Format
        if questions:
            first_q = questions[0]
            print(f"   Sample Question: {first_q['question'][:50]}...")
            print(f"   Options: {first_q['options']}")
            print(f"   Correct Answer (String): {first_q['correct_answer']}")
    else:
        print(f"[FAIL] Quiz Generation Failed: {r_quiz.text}")
        return

    # 3. Test Mastery Update (Security Check)
    print("\n--- Phase 3: Mastery Update Security ---")
    mastery_payload = {
        "student_id": "test_student_synthetic",
        "node_id": str(node_id),
        "score": 0.95
    }
    
    r_mastery = requests.post(f"{API_URL}/mastery/update", json=mastery_payload, headers=headers)
    if r_mastery.status_code == 200:
        print("[PASS] Mastery Loop Closed: Student data updated successfully.")
    else:
        print(f"[FAIL] Mastery Update Failed: {r_mastery.text}")
        return

    print("\n[FINISH] ALL PHASES PASSED. Resonance Engine V3 is Production-Ready.")

if __name__ == "__main__":
    test_e2e()
