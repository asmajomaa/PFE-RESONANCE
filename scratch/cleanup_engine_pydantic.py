import os

path = r"c:\Users\ROG\OneDrive\resonance_engin\resonance_engin\resoencoder\core\engine.py"
with open(path, 'r', encoding='utf-8') as f:
    content = f.read()

# Clean up redundant quiz question serialization
old_quiz = "questions = [q.model_dump() if hasattr(q, 'model_dump') else q.model_dump() for q in res.content.questions]"
new_quiz = "questions = [q.model_dump() if hasattr(q, 'model_dump') else q for q in res.content.questions]"

# Clean up redundant exercise serialization
old_exercise = """                    if hasattr(res.content, 'model_dump'):
                        return [res.content.model_dump()]
                    if hasattr(res.content, 'model_dump'):
                        return [res.content.model_dump()]"""

new_exercise = """                    if hasattr(res.content, 'model_dump'):
                        return [res.content.model_dump()]"""

content = content.replace(old_quiz, new_quiz)
content = content.replace(old_exercise, new_exercise)

with open(path, 'w', encoding='utf-8') as f:
    f.write(content)

print("Cleaned up redundant Pydantic checks in engine.py")
