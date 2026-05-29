import json
import os
import sys
import codecs

# Force UTF-8 output
sys.stdout = codecs.getwriter("utf-8")(sys.stdout.buffer, "strict")

path = '.resonance_graph/active/graph_state.json'
if not os.path.exists(path):
    print(f"Error: Active graph state not found at {path}")
    sys.exit(1)

with open(path, 'r', encoding='utf-8') as f:
    data = json.load(f)

print("=" * 60)
print("             RESONANCE GRAPH CONTENT ANALYSIS")
print("=" * 60)
print(f"Total Nodes: {len(data['metadata'])}")
print(f"Config Threshold: {data['config']['resonance_threshold']}")
print("-" * 60)

for i, m in enumerate(data['metadata']):
    filename = m.get('filename', m.get('title', 'Unknown'))
    band = m.get('resonance_band', 'Unknown')
    rooms = m.get('rooms', [])
    content_type = m.get('content_type', 'theory')
    print(f"Node #{i}:")
    print(f"  • Filename:     {filename}")
    print(f"  • Band:         {band}")
    print(f"  • Content Type: {content_type}")
    print(f"  • Rooms:        {rooms}")
    print("-" * 60)

print("\n" + "=" * 60)
print("             CONNECTED EDGES (RESONANCE SIMILARITIES)")
print("=" * 60)
edges = data.get('edges', {})
for source, targets in edges.items():
    if not targets:
        continue
    source_name = data['metadata'][int(source)].get('filename', f"Node {source}")
    print(f"From {source_name} (Node #{source}):")
    for t in targets:
        target_name = data['metadata'][int(t['target'])].get('filename', f"Node {t['target']}")
        print(f"  → {target_name} (Node #{t['target']}) | Strength: {t['strength']:.4f}")
    print("-" * 60)
