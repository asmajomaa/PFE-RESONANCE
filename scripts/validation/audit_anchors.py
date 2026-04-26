
import json
from pathlib import Path
import pandas as pd

def generate_anchor_report(input_file: str, output_file: str):
    with open(input_file, 'r', encoding='utf-8') as f:
        anchors = json.load(f)
    
    report = ["# Labeled Anchor Analysis Report\n"]
    report.append(f"Total Anchors Labeled: {len(anchors)}\n")
    
    # Statistics
    df = pd.DataFrame([
        {**a['labels'], 'cluster_id': a['cluster_id']} for a in anchors
    ])
    
    report.append("## Global Label Distribution (Averages)\n")
    # Only keep numeric columns for mean calculation
    numeric_df = df.select_dtypes(include=['number']).drop(columns=['cluster_id', 'confidence'], errors='ignore')
    stats = numeric_df.mean().to_dict()
    for k, v in stats.items():
        report.append(f"- **{k.capitalize()}**: {v:.4f}")
    report.append("\n")

    # Group by cluster
    report.append("## Sample Anchors by Cluster\n")
    clusters = sorted(df['cluster_id'].unique())
    
    for cid in clusters[:20]: # Show first 20 clusters
        cluster_anchors = [a for a in anchors if a['cluster_id'] == cid]
        if not cluster_anchors: continue
        
        report.append(f"### Cluster {cid} ({len(cluster_anchors)} anchors)\n")
        
        for i, a in enumerate(cluster_anchors[:2]): # Show 2 per cluster
            report.append(f"#### Anchor {a['id']}\n")
            report.append(f"**Labels:**\n")
            labels_str = ", ".join([f"{k}: {v:.2f}" for k, v in a['labels'].items() if k not in ['reasoning', 'confidence']])
            report.append(f"- {labels_str}\n")
            report.append(f"**Text Snippet:**\n> {a['text'][:500].replace('\n', ' ')}...\n")
            report.append("---\n")
            
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write("\n".join(report))
    print(f"Report generated: {output_file}")

if __name__ == "__main__":
    generate_anchor_report('data/mapping/labeled_anchors.json', 'data/mapping/anchor_audit_report.md')
