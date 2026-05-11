import os

path = r"c:\Users\ROG\OneDrive\resonance_engin\resonance_engin\resoencoder\core\engine.py"
with open(path, 'r', encoding='utf-8') as f:
    content = f.read()

# Add fallback return if res has no content
old_block = """                    # Final fallback for unexpected types
                    return [getattr(res.content, '__dict__', {})]
            except Exception as e:"""

new_block = """                    # Final fallback for unexpected types
                    return [getattr(res.content, '__dict__', {})]
                
                return [] # Fallback if res has no content
            except Exception as e:"""

content = content.replace(old_block, new_block)

with open(path, 'w', encoding='utf-8') as f:
    f.write(content)

print("Fixed missing return path in generate_exercises")
