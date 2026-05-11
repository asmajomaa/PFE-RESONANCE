import os

path = r'c:\Users\ROG\OneDrive\resonance_engin\resonance_engin\resoencoder\etl\llm_labeler.py'
with open(path, 'r', encoding='utf-8') as f:
    lines = f.readlines()

old_expression = "response.content[0].text"
new_expression = "''.join([b.text for b in response.content if hasattr(b, 'text')])"

found = False
for i, line in enumerate(lines):
    if old_expression in line:
        lines[i] = line.replace(old_expression, new_expression)
        found = True

if found:
    with open(path, 'w', encoding='utf-8') as f:
        f.writelines(lines)
    print("SUCCESS")
else:
    print("TARGET NOT FOUND")
