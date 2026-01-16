
import json
from collections import Counter

with open('public_dataset.json', 'r') as f:
    data = json.load(f)

labels = []
for doc in data['documents']:
    # Get max label
    max_label = max(doc['labels'].items(), key=lambda x: x[1])[0]
    labels.append(max_label)

counts = Counter(labels)
total = len(labels)

print(f"Total documents: {total}")
for label, count in counts.items():
    print(f"  {label}: {count} ({count/total:.2%})")
