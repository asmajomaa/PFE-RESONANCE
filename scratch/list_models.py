import os
from anthropic import Anthropic
from dotenv import load_dotenv

def list_models():
    load_dotenv()
    api_key = os.getenv("ANTHROPIC_API_KEY")
    client = Anthropic(api_key=api_key)
    
    try:
        print("Fetching available models...")
        models = client.models.list()
        for m in models:
            print(f"- {m.id}")
    except Exception as e:
        print(f"FAILED to list models: {e}")

if __name__ == "__main__":
    list_models()
