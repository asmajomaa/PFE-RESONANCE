import os
import asyncio
import google.generativeai as genai
from groq import AsyncGroq
from dotenv import load_dotenv

load_dotenv()

async def test_gemini():
    print("\n--- Testing Gemini ---")
    api_key = os.getenv("GOOGLE_API_KEY")
    if not api_key:
        print("No GOOGLE_API_KEY found")
        return
    
    genai.configure(api_key=api_key)
    try:
        print("Available Gemini models:")
        for m in genai.list_models():
            print(f" - {m.name}")
            if 'generateContent' in m.supported_generation_methods:
                print(f"   [Supports Generation]")
    except Exception as e:
        print(f"FAILED to list models: {e}")

    models = ["gemini-2.0-flash", "gemini-2.5-flash", "gemini-flash-latest"]
    for m in models:
        try:
            model = genai.GenerativeModel(m)
            response = model.generate_content("Hello")
            print(f"SUCCESS: {m} is working!")
            return
        except Exception as e:
            print(f"FAILED: {m} - {e}")

async def test_groq():
    print("\n--- Testing Groq ---")
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        print("No GROQ_API_KEY found")
        return
    
    try:
        client = AsyncGroq(api_key=api_key)
        response = await client.chat.completions.create(
            model="llama3-8b-8192",
            messages=[{"role": "user", "content": "Hello"}],
        )
        print("SUCCESS: Groq is working!")
    except Exception as e:
        print(f"FAILED: Groq - {e}")

async def test_xai():
    print("\n--- Testing xAI ---")
    api_key = os.getenv("XAI_API_KEY")
    if not api_key:
        print("No XAI_API_KEY found")
        return
    
    try:
        from openai import AsyncOpenAI
        client = AsyncOpenAI(api_key=api_key, base_url="https://api.x.ai/v1")
        models = await client.models.list()
        print("Available xAI models:")
        for m in models.data:
            print(f" - {m.id}")
        
        # Try first one
        if models.data:
            target = models.data[0].id
            response = await client.chat.completions.create(
                model=target,
                messages=[{"role": "user", "content": "Hello"}],
            )
            print(f"SUCCESS: xAI working with {target}!")
    except Exception as e:
        print(f"FAILED: xAI - {e}")

if __name__ == "__main__":
    asyncio.run(test_gemini())
    asyncio.run(test_groq())
    asyncio.run(test_xai())
