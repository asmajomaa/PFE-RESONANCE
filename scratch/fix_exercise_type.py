path = r"c:\Users\ROG\OneDrive\resonance_engin\resonance_engin\resoencoder\core\engine.py"
with open(path, 'r', encoding='utf-8') as f:
    content = f.read()

# Replace the ambiguous return logic in generate_exercises
old_block = """                if hasattr(res, 'content') and hasattr(res.content, 'dict'):
                    return [res.content.dict()]
                elif hasattr(res, 'content') and hasattr(res.content, 'model_dump'):
                    return [res.content.model_dump()]
                return [res.content]"""

new_block = """                if hasattr(res, 'content'):
                    if isinstance(res.content, dict):
                        return [res.content]
                    if hasattr(res.content, 'model_dump'):
                        return [res.content.model_dump()]
                    if hasattr(res.content, 'dict'):
                        return [res.content.dict()]
                    # Final fallback for unexpected types
                    return [getattr(res.content, '__dict__', {})]"""

content = content.replace(old_block, new_block)

with open(path, 'w', encoding='utf-8') as f:
    f.write(content)
print("Fixed type ambiguity in generate_exercises")
