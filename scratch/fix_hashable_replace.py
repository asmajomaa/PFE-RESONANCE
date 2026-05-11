import os

path = r"c:\Users\ROG\OneDrive\resonance_engin\resonance_engin\resoencoder\core\engine.py"
with open(path, 'r', encoding='utf-8') as f:
    content = f.read()

# Replace k.replace with str(k).replace
content = content.replace('k.replace("meta_", "")', 'str(k).replace("meta_", "")')
# Replace startswith check
content = content.replace('if k.startswith("meta_")', 'if isinstance(k, str) and k.startswith("meta_")')

with open(path, 'w', encoding='utf-8') as f:
    f.write(content)

print("Fix for Hashable.replace complete!")
