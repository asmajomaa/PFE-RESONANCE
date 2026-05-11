import os

path = r'resoencoder/etl/llm_labeler.py'
with open(path, 'r', encoding='utf-8') as f:
    lines = f.readlines()

old_expression = "response.content[0].text"
new_expression = "''.join([b.text for b in response.content if hasattr(b, 'text')])"

found = False
for i, line in enumerate(lines):
    if old_expression in line and "Anthropic" not in line: # Avoid matching potential comments
        lines[i] = line.replace(old_expression, new_expression)
        found = True
        # Keep searching for other instances if they exist, but line numbers suggest only one here.

if found:
    with open(path, 'w', encoding='utf-8') as f:
        f.writelines(lines)
    print("SUCCESS")
else:
    print("TARGET NOT FOUND")
