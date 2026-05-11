import os
from anthropic import Anthropic
from dotenv import load_dotenv

def test_raw_anthropic():
    load_dotenv()
    api_key = os.getenv("ANTHROPIC_API_KEY")
    print(f"Using Key: {api_key[:10]}...")
    
    client = Anthropic(api_key=api_key)
    
    # Try the most likely models
    models = ["claude-3-5-sonnet-20241022", "claude-3-5-sonnet-20240620", "claude-3-haiku-20240307"]
    
    for model in models:
        print(f"\n--- Testing {model} ---")
        try:
            message = client.messages.create(
                model=model,
                max_tokens=100,
                messages=[
                    {"role": "user", "content": "Hello"}
                ]
            )
            print(f"SUCCESS: {model}")
            print(f"Response: {message.content[0].text}")
            return
        except Exception as e:
            print(f"FAILED: {e}")

if __name__ == "__main__":
    test_raw_anthropic()
