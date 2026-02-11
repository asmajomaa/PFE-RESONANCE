
import os
import json
import re
from datasets import load_dataset
from tqdm import tqdm
from datetime import datetime

# Configuration
HF_SOURCES = [
    {
        "repo": "HuggingFaceFW/fineweb-edu",
        "name": "sample-10BT",
        "split": "train",
        "filter_score": 4, # 4-5 are textbook quality
        "target_count": 1500
    },
    {
        "repo": "izumi-lab/open-text-books",
        "split": "train",
        "target_count": 1400
    }
]

OUTPUT_FILE = "public_dataset_cleaned.json"

def extract_tables(text):
    """Simple regex to find markdown tables"""
    # Look for patterns like | head | \n | --- | \n | row |
    table_pattern = r'((?:\|.*\|(?:\n|$)){2,})'
    tables = re.findall(table_pattern, text)
    return [t.strip() for t in tables if '---' in t]

def extract_images(text):
    """Extract markdown image references ![alt](url)"""
    image_pattern = r'!\[([^\]]*)\]\(([^\)]+)\)'
    images = re.findall(image_pattern, text)
    return [{"alt": img[0], "url": img[1]} for img in images]

def fetch_hf_data():
    if not os.path.exists(OUTPUT_FILE):
        print(f"Error: {OUTPUT_FILE} not found. Run scrubbing first.")
        return

    with open(OUTPUT_FILE, 'r', encoding='utf-8') as f:
        master_data = json.load(f)

    existing_docs = master_data.get('documents', [])
    print(f"Loaded {len(existing_docs)} existing documents.")

    new_documents = []
    
    for source in HF_SOURCES:
        repo = source['repo']
        print(f"\nFetching from {repo}...")
        
        # Load dataset streamingly if possible
        try:
            ds = load_dataset(repo, source.get('name'), split=source['split'], streaming=True)
            
            count = 0
            pbar = tqdm(total=source['target_count'], desc=f"Ingesting {repo}")
            
            for row in ds:
                if count >= source['target_count']:
                    break
                
                # Filtering logic for FineWeb-Edu
                if 'score' in row and row['score'] < source.get('filter_score', 0):
                    continue
                
                text = row.get('text', row.get('content', '')).strip()
                if len(text) < 500: # Ensure academic depth
                    continue
                
                doc_id = f"hf_{repo.split('/')[-1]}_{count}"
                
                new_doc = {
                    "id": doc_id,
                    "text": text,
                    "source": "huggingface_" + repo.split('/')[-1],
                    "labels": {
                        "fundamental": 0.2,
                        "procedural": 0.3,
                        "analytical": 0.4,
                        "creative": 0.1,
                        "applicative": 0.1,
                        "source": "huggingface_" + repo.split('/')[-1]
                    },
                    "tables": extract_tables(text),
                    "images": extract_images(text),
                    "metadata": {
                        "hf_repo": repo,
                        "ingested_at": datetime.now().isoformat(),
                        "score": row.get('score', 'N/A')
                    }
                }
                
                new_documents.append(new_doc)
                count += 1
                pbar.update(1)
            
            pbar.close()
            
        except Exception as e:
            print(f"Error fetching from {repo}: {e}")

    # Combine and save
    master_data['documents'] = existing_docs + new_documents
    master_data['statistics']['total_documents'] = len(master_data['documents'])
    master_data['last_augmented'] = datetime.now().isoformat()

    with open("public_dataset_final.json", "w", encoding='utf-8') as f:
        json.dump(master_data, f, indent=2)

    print(f"\nAugmentation complete!")
    print(f"Added {len(new_documents)} new documents.")
    print(f"Total documents: {len(master_data['documents'])}")
    print(f"Saved to public_dataset_final.json")

if __name__ == "__main__":
    fetch_hf_data()
