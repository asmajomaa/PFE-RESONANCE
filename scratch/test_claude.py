import os
import asyncio
from dotenv import load_dotenv

async def test_claude():
    print("--- Resonance Engine: Claude Integration Test ---")
    load_dotenv()
    
    api_key = os.getenv("ANTHROPIC_API_KEY")
    provider = "anthropic"
    
    if not api_key:
        print("ERROR: ANTHROPIC_API_KEY not found in .env")
        return

    from resoencoder.core.content_generator import ContentGenerator, GenerationConfig
    config = GenerationConfig(fallback_providers=[])
    
    models_to_try = ["claude-sonnet-4-6", "claude-opus-4-7", "claude-haiku-4-5-20251001"]
    
    for model in models_to_try:
        print(f"\n--- Testing Model: {model} ---")
        generator = ContentGenerator(
            api_key=api_key,
            provider_type=provider,
            model_name=model,
            config=config
        )
        
        prompt = "Explain the concept of 'Recursion' using an analogy related to classical music."
        
        print(f"Sending query to Claude ({model})...")
        try:
            response = await generator.generate_reasoning(prompt)
            print(f"\n--- Claude Response ({model}) ---")
            print(response)
            print(f"\nSUCCESS: Claude {model} is working!")
            return
        except Exception as e:
            print(f"FAILED for {model}: {e}")

if __name__ == "__main__":
    asyncio.run(test_claude())
