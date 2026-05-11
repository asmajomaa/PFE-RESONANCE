import os

path = r"c:\Users\ROG\OneDrive\resonance_engin\resonance_engin\resoencoder\core\engine.py"
with open(path, 'r', encoding='utf-8') as f:
    content = f.read()

# Replace .dict() with .model_dump()
content = content.replace(".dict()", ".model_dump()")
# Replace hasattr checks
content = content.replace("hasattr(q, 'dict')", "hasattr(q, 'model_dump')")
content = content.replace("hasattr(res.content, 'dict')", "hasattr(res.content, 'model_dump')")

with open(path, 'w', encoding='utf-8') as f:
    f.write(content)

print("Migration to model_dump() in engine.py complete!")
