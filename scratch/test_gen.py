import asyncio
import os
from resoencoder.core.content_generator import ContentGenerator
from resoencoder.core.content_generator import QuizContent

async def test_gen():
    print('Testing generation...')
    try:
        # Load the existing gemini key if it exists in the environment
        api_key = os.getenv("GOOGLE_API_KEY", "mock-key")
        gen = ContentGenerator(
            api_key=api_key, 
            provider_type='gemini'
        )
        
        print('Requesting quiz generation...')
        result = await gen._generate_with_fallback(
            messages=[
                {'role': 'system', 'content': 'You are a test.'},
                {'role': 'user', 'content': 'Generate a simple valid JSON quiz about photosynthesis with 1 question. schema: {"title": "title", "pedagogical_focus": "focus", "questions": [{"question": "q", "options": ["A", "B", "C", "D"], "correct_answer": "A", "explanation": "This is a detailed explanation that is long enough to pass validation.", "bloom_level": "remember"}]}'}
            ],
            request_id='test-1'
        )
        print('Raw Result Content:', result['content'])
        
        # Test pydantic parsing
        try:
            parsed = QuizContent.parse_raw(result['content'])
            print('Pydantic Validation: PASS, Title:', parsed.title)
        except Exception as pydantic_err:
            print('Pydantic Validation Failed:', pydantic_err)
            
    except Exception as e:
        print('Generation test failed:', e)

if __name__ == "__main__":
    asyncio.run(test_gen())
