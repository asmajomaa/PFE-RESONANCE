path = r"c:\Users\ROG\OneDrive\resonance_engin\resonance_engin\resoencoder\core\engine.py"
with open(path, 'r', encoding='utf-8') as f:
    content = f.read()
content = content.replace('\t', '    ')
with open(path, 'w', encoding='utf-8') as f:
    f.write(content)
print("Normalized engine.py")
