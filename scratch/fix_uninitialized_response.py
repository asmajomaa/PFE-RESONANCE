import sys
import os

path = r"c:\Users\ROG\OneDrive\resonance_engin\resonance_engin\resoencoder\core\content_generator.py"
if not os.path.exists(path):
    print(f"Error: Path not found: {path}")
    sys.exit(1)

with open(path, 'r', encoding='utf-8') as f:
    lines = f.readlines()

target = "content_snippet = response['content'][:500] if 'content' in response else \"NO CONTENT\""

found = False
for i, line in enumerate(lines):
    if target in line:
        # Preserve indentation
        indent = line[:line.find(target)]
        # Use proper formatting with original indentation
        lines[i] = f"{indent}resp_obj = locals().get('response', {{}})\n{indent}content_snippet = resp_obj.get('content', 'NO CONTENT')[:500] if isinstance(resp_obj, dict) else \"NO CONTENT\"\n"
        found = True
        print(f"Found and replacing line {i+1}")
        break

if found:
    with open(path, 'w', encoding='utf-8') as f:
        f.writelines(lines)
    print("Fixed!")
else:
    print("Target not found! Checking for slight variations...")
    # Try matching without exact whitespace
    for i, line in enumerate(lines):
        if "content_snippet = response['content'][:500]" in line:
            indent = line[:line.find("content_snippet")]
            lines[i] = f"{indent}resp_obj = locals().get('response', {{}})\n{indent}content_snippet = resp_obj.get('content', 'NO CONTENT')[:500] if isinstance(resp_obj, dict) else \"NO CONTENT\"\n"
            found = True
            print(f"Found variation and replacing line {i+1}")
            break
    if found:
        with open(path, 'w', encoding='utf-8') as f:
            f.writelines(lines)
        print("Fixed variation!")
    else:
        print("Total failure. Could not find target line.")
