"""scratch/smoke_encoder.py — quick method validation after encoder fixes."""
import sys, warnings
sys.stdout.reconfigure(encoding='utf-8')
warnings.filterwarnings('ignore')
import os
if os.path.exists(".env"):
    for line in open(".env", encoding="utf-8"):
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, _, v = line.partition("=")
            os.environ.setdefault(k.strip(), v.strip())

import numpy as np
from resoencoder.core.encoder import ResonanceEncoder

print("--- Loading encoder...")
e = ResonanceEncoder()
print(f"[OK] Encoder loaded | dim={e.embedding_dim} | device={e.cfg.device}")

# 1. encode_text
sig = e.encode_text("BFS uses a queue to explore vertices level by level.")
emb = sig["embedding"]
print(f"[OK] encode_text: dim={len(emb)}, primary_concept={sig['primary_concept']}, confidence={sig['confidence']:.3f}")
assert isinstance(emb, list) and len(emb) > 0

# 2. encode_with_sentences
text = "BFS uses a queue. DFS uses a stack. Graphs connect nodes with edges."
sig2 = e.encode_with_sentences(text)
sents = sig2["sentences"]
cent  = sig2["sentence_centrality"]
print(f"[OK] encode_with_sentences: {len(sents)} sentences | centrality={[round(c,3) for c in cent]}")
assert "sentences" in sig2 and "sentence_centrality" in sig2

# 3. generate_summary
summary = e.generate_summary(sig2, num_sentences=2)
print(f"[OK] generate_summary ({len(summary)} chars): {summary[:100]}")
assert isinstance(summary, str) and len(summary) > 0

# 4. find_resonant_items
cands = [
    e.encode_text("BFS shortest path in unweighted graph"),
    e.encode_text("Dijkstra algorithm for weighted shortest path"),
    e.encode_text("The sky is blue today"),
]
results = e.find_resonant_items(sig, cands, top_k=2, threshold=0.1)
print(f"[OK] find_resonant_items: {len(results)} results above threshold")
for idx, res in results:
    print(f"     cand[{idx}] strength={res['strength']:.3f}")
assert len(results) > 0

print()
print("=" * 50)
print("  ALL SMOKE TESTS PASSED")
print("=" * 50)
