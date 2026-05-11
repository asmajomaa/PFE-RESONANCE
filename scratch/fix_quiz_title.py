path = r"c:\Users\ROG\OneDrive\resonance_engin\resonance_engin\resoencoder\core\engine.py"
with open(path, 'r', encoding='utf-8') as f:
    content = f.read()

# Replace the start of generate_quiz to initialize title early
old_block = """    def generate_quiz(
        self, 
        node_id: int, 
        num_questions: int = 3
    ) -> Dict[str, Any]:
        \"\"\"
        Generate a validated quiz for a node using ContentGenerator.
        Aligned with Use Case: 'Generate AI Assessments' & 'Complete Quizzes'.
        \"\"\"
        try:"""

new_block = """    def generate_quiz(
        self, 
        node_id: int, 
        num_questions: int = 3
    ) -> Dict[str, Any]:
        \"\"\"
        Generate a validated quiz for a node using ContentGenerator.
        Aligned with Use Case: 'Generate AI Assessments' & 'Complete Quizzes'.
        \"\"\"
        title = f'Material {node_id}'
        try:"""

content = content.replace(old_block, new_block)

# Clean up the redundant assignment inside the try block
content = content.replace("title = node.get('metadata', {}).get('title', f'Material {node_id}')", "title = node.get('metadata', {}).get('title', title)")

with open(path, 'w', encoding='utf-8') as f:
    f.write(content)
print("Fixed uninitialized title in generate_quiz")
