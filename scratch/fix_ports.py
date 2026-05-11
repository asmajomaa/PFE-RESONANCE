import os
import re

root_dir = r"c:\Users\ROG\OneDrive\resonance_engin\resonance_engin\web\app"

def update_ports(directory):
    for root, dirs, files in os.walk(directory):
        for file in files:
            if file.endswith(('.tsx', '.ts', '.js')):
                file_path = os.path.join(root, file)
                with open(file_path, 'r', encoding='utf-8') as f:
                    content = f.read()
                
                if 'localhost:8000' in content:
                    print(f"Updating: {file_path}")
                    new_content = content.replace('localhost:8000', 'localhost:5000')
                    with open(file_path, 'w', encoding='utf-8') as f:
                        f.write(new_content)

if __name__ == "__main__":
    update_ports(root_dir)
