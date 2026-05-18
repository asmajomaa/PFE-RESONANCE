import requests
import traceback

try:
    response = requests.post(
        "http://localhost:8000/upload",
        files={"file": ("test.txt", "This is a test document with more than fifty characters to avoid the minimum length exception in the endpoint.")},
        data={"content_type": "theory", "difficulty": 5.0}
    )
    print("Status:", response.status_code)
    print("Response:", response.text)
except Exception as e:
    traceback.print_exc()
