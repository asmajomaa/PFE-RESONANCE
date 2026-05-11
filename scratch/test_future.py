import os
import sys
from anthropic import Anthropic
from dotenv import load_dotenv

# Fix windows encoding for output
sys.stdout.reconfigure(encoding='utf-8')

def test_future_claude():
    load_dotenv()
    api_key = os.getenv("ANTHROPIC_API_KEY")
    client = Anthropic(api_key=api_key)
    
    model = "claude-sonnet-4-6"
    
    print(f"--- Resonance Engine: Testing Future Claude ({model}) ---")
    try:
        message = client.messages.create(
            model=model,
            max_tokens=1000,
            messages=[
                {"role": "user", "content": "Explain the concept of 'Recursion' using an analogy related to classical music."}
            ]
        )
        print(f"SUCCESS: {model}")
        print("\n--- Claude Response ---")
        print(message.content[0].text)
        print("\n" + "="*50)
        print("VERIFIED: Your Claude key is active and supports the latest v4.6 models.")
    except Exception as e:
        print(f"FAILED: {e}")

if __name__ == "__main__":
    test_future_claude()
