import os
import requests
from dotenv import load_dotenv

def diagnostic_test():
    load_dotenv()
    api_key = os.getenv("ANTHROPIC_API_KEY")
    
    url = "https://api.anthropic.com/v1/messages"
    headers = {
        "x-api-key": api_key,
        "anthropic-version": "2023-06-01",
        "content-type": "application/json"
    }
    data = {
        "model": "claude-3-haiku-20240307",
        "max_tokens": 10,
        "messages": [{"role": "user", "content": "Hi"}]
    }
    
    print(f"URL: {url}")
    print(f"Key Prefix: {api_key[:12]}...")
    
    response = requests.post(url, headers=headers, json=data)
    
    print(f"Status Code: {response.status_code}")
    print(f"Headers: {response.headers}")
    print(f"Body: {response.text}")

if __name__ == "__main__":
    diagnostic_test()
