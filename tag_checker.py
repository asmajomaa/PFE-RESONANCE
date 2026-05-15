import re

path = r"c:\Users\ROG\OneDrive\resonance_engin\resonance_engin\web\app\student\page.tsx"

with open(path, 'r', encoding='utf-8') as f:
    content = f.read()

# Very basic tag counter
opens = re.findall(r'<([a-zA-Z0-9]+)(?:\s+[^>]*[^/])?>', content)
closes = re.findall(r'</([a-zA-Z0-9]+)>', content)
self_closing = re.findall(r'<([a-zA-Z0-9]+)(?:\s+[^>]*)?/>', content)

# Exclude some components that might be misinterpreted
# (This is very crude)

tag_stack = []
for match in re.finditer(r'<(/?[a-zA-Z0-9]+)(?:\s+[^>]*)?(/?|)>', content):
    full_tag = match.group(0)
    tag_name = match.group(1)
    is_close = tag_name.startswith('/')
    is_self_closing = full_tag.endswith('/>') or tag_name in ['img', 'br', 'hr', 'input']
    
    if is_self_closing:
        continue
    if is_close:
        tag_name = tag_name[1:]
        if not tag_stack:
            print(f"Extra closing tag: {tag_name} at position {match.start()}")
        else:
            last = tag_stack.pop()
            if last != tag_name:
                print(f"Mismatched tag: expected {last}, got {tag_name} at position {match.start()}")
    else:
        tag_stack.append(tag_name)

if tag_stack:
    print(f"Unclosed tags: {tag_stack}")
else:
    print("Tags are balanced.")
