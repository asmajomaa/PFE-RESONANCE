"""
resoencoder/core/concept_generator.py
======================================
Diverse pedagogical concept generator for mass harvesting.
"""

import os
import json
import logging
from typing import List, Dict
from pydantic import BaseModel, Field, field_validator
from resoencoder.etl.llm_labeler import BaseLLMProvider, GeminiProvider

logger = logging.getLogger("concept_generator")

class ConceptList(BaseModel):
    concepts: List[str] = Field(..., min_length=5, max_length=50)

class ConceptGenerator:
    """Generates unique and diverse pedagogical concepts for a given course."""
    
    def __init__(self, provider: BaseLLMProvider):
        self.provider = provider

    async def generate_concepts(self, course: str, count: int = 20, existing_concepts: List[str] = None) -> List[str]:
        """Generates a list of diverse concepts for a course, avoiding duplicates."""
        
        prompt = f"""
        Generate a list of {count} unique, high-fidelity pedagogical concepts for a university-level ENGINEERING course on '{course}'.
        
        Requirements:
        1. Engineering Rigor: Concepts should involve technical specifications, physical laws, or industrial standards (e.g., ISO, IEEE).
        2. Application: Focus on real-world engineering challenges, system design, or failure analysis (e.g., 'Analyzing thermal runaway in lithium-ion battery packs' instead of just 'Battery chemistry').
        3. Diversity: Ensure coverage across all Bloom's levels (e.g., from fundamental 'First Law of Thermodynamics' to creative 'Designing a zero-emission propulsion system').
        4. No Duplicates: Do not include these existing concepts: {existing_concepts or []}
        
        Format your response as a JSON object with a 'concepts' key containing a list of strings.
        """
        
        try:
            print(f"    [ConceptGen] Requesting concepts for: {course}...")
            # Wrap prompt in message list for protocol compliance
            messages = [{"role": "user", "content": prompt}]
            response_dict = await self.provider.generate(messages)
            response_text = response_dict.get("content", "")
            
            # Simple JSON extraction
            import re
            json_match = re.search(r'\{.*\}', response_text, re.DOTALL)
            if json_match:
                data = json.loads(json_match.group(0))
                concepts = data.get("concepts", [])
                print(f"    [ConceptGen] SUCCESS: Generated {len(concepts)} concepts for {course}")
                return concepts[:count]
            else:
                logger.error("Failed to parse concepts from LLM response")
                return []
        except Exception as e:
            logger.error(f"Concept generation error: {e}")
            return []

if __name__ == "__main__":
    # Quick test
    import asyncio
    async def test():
        api_key = os.getenv("GOOGLE_API_KEY")
        provider = GeminiProvider(api_key=api_key)
        gen = ConceptGenerator(provider)
        concepts = await gen.generate_concepts("Quantum Mechanics 101", count=5)
        print(f"Generated Concepts: {concepts}")
        
    asyncio.run(test())
