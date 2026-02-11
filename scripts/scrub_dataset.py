
import json
import hashlib
import os
from datetime import datetime

def scrub_dataset(input_file: str, output_file: str):
    print(f"Loading dataset from {input_file}...")
    if not os.path.exists(input_file):
        print(f"Error: {input_file} not found.")
        return

    with open(input_file, 'r', encoding='utf-8') as f:
        data = json.load(f)

    original_docs = data.get('documents', [])
    total_original = len(original_docs)
    print(f"Starting with {total_original} documents.")

    seen_hashes = set()
    cleaned_docs = []
    removed_empty = 0
    removed_duplicates = 0

    for doc in original_docs:
        text = doc.get('text', '').strip()
        
        # 1. Remove empty
        if not text:
            removed_empty += 1
            continue
            
        # 2. Remove duplicates
        text_hash = hashlib.sha256(text.encode('utf-8')).hexdigest()
        if text_hash in seen_hashes:
            removed_duplicates += 1
            continue
            
        seen_hashes.add(text_hash)
        cleaned_docs.append(doc)

    # Update metadata
    data['documents'] = cleaned_docs
    data['last_scrubbed'] = datetime.now().isoformat()
    
    # Update statistics if they exist
    if 'statistics' in data:
        data['statistics']['total_documents'] = len(cleaned_docs)
        # We don't update other stats here as they need full re-calc
        # but the analyzer will do that in the next run.

    print(f"\nScrubbing Results:")
    print(f"  - Removed Empty: {removed_empty}")
    print(f"  - Removed Duplicates: {removed_duplicates}")
    print(f"  - Total Remaining: {len(cleaned_docs)}")
    print(f"  - Total Yield Change: -{removed_empty + removed_duplicates}")

    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2)
    print(f"\nSaved cleaned dataset to {output_file}")

if __name__ == "__main__":
    scrub_dataset("public_dataset.json", "public_dataset_cleaned.json")
