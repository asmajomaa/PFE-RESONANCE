import requests
import traceback
import sys

try:
    response = requests.post(
        "http://localhost:8000/ingest",
        json={"text": "This is a test document with more than fifty characters to avoid the minimum length exception in the endpoint.", "content_type": "theory"},
        headers={"Content-Type": "application/json"}
    )
    print("Status:", response.status_code)
    print("Response:", response.text)
except Exception as e:
    traceback.print_exc()
