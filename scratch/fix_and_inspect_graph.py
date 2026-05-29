"""
scratch/fix_and_inspect_graph.py
=================================
Offline graph state repair + inspection tool.

Runs WITHOUT the FastAPI server.
Does three things:
  1. Reads .resonance_graph/active/graph_state.json
  2. Patches in the missing primary_concepts and confidences fields
     (so the fixed load() code can use them on next startup)
  3. Prints a full human-readable analysis of every node and edge
"""
import sys, os, json, shutil
sys.stdout.reconfigure(encoding="utf-8")

GRAPH_DIR = ".resonance_graph"
ACTIVE    = os.path.join(GRAPH_DIR, "active",  "graph_state.json")
BACKUP    = os.path.join(GRAPH_DIR, "backup",  "graph_state.json")

# ─────────────────────────────────────────────────────────────────────────────
# 1. Load the active graph state
# ─────────────────────────────────────────────────────────────────────────────
if not os.path.exists(ACTIVE):
    print(f"ERROR: {ACTIVE} not found. Is the engine directory correct?")
    sys.exit(1)

with open(ACTIVE, "r", encoding="utf-8") as f:
    state = json.load(f)

n = state["node_count"]
print(f"=== Graph State Loaded ===")
print(f"  Nodes          : {n}")
print(f"  Edge entries   : {len(state.get('edges', {}))}")
print(f"  has primary_concepts: {'primary_concepts' in state}")
print(f"  has confidences     : {'confidences' in state}")
print()

# ─────────────────────────────────────────────────────────────────────────────
# 2. Patch missing fields if needed (backfill from metadata)
# ─────────────────────────────────────────────────────────────────────────────
patched = False

if "primary_concepts" not in state:
    # Try to recover from per-node metadata; fall back to "unknown"
    primary_concepts = []
    for meta in state.get("metadata", []):
        primary_concepts.append(meta.get("primary_concept", "unknown"))
    state["primary_concepts"] = primary_concepts
    patched = True
    print(f"  [PATCH] Injected primary_concepts: {primary_concepts}")

if "confidences" not in state:
    # Try to recover from per-node metadata; fall back to 0.5
    confidences = []
    for meta in state.get("metadata", []):
        confidences.append(float(meta.get("band_confidence", 0.5)))
    state["confidences"] = confidences
    patched = True
    print(f"  [PATCH] Injected confidences    : {confidences}")

if patched:
    # Write patched state back atomically
    tmp_path = ACTIVE + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2, ensure_ascii=False)
    shutil.move(tmp_path, ACTIVE)
    print(f"\n  [OK] graph_state.json patched and saved.\n")
else:
    print(f"  [OK] No patch needed — fields already present.\n")

# ─────────────────────────────────────────────────────────────────────────────
# 3. Full node inspection
# ─────────────────────────────────────────────────────────────────────────────
metadata          = state.get("metadata", [])
primary_concepts  = state.get("primary_concepts", ["unknown"] * n)
confidences       = state.get("confidences", [0.5] * n)
concept_dists     = state.get("concept_distributions", [{}] * n)
edges             = state.get("edges", {})

print("=" * 70)
print("NODE ANALYSIS")
print("=" * 70)

for i, meta in enumerate(metadata):
    filename   = meta.get("filename", meta.get("title", f"Node {i}"))
    band       = meta.get("resonance_band", "?")
    band_conf  = meta.get("band_confidence", confidences[i] if i < len(confidences) else 0.0)
    band_src   = meta.get("band_source", "?")
    primary    = primary_concepts[i] if i < len(primary_concepts) else "?"
    rooms      = meta.get("rooms", [])
    ctype      = meta.get("content_type", "?")

    # Get edge list for this node
    node_edges = edges.get(str(i), [])

    print(f"\n  Node {i}: {filename}")
    print(f"    Content Type    : {ctype}")
    print(f"    Cognitive Band  : {band} (conf={band_conf:.3f}, src={band_src})")
    print(f"    Primary Concept : {primary}")
    print(f"    Rooms Tagged    : {rooms if rooms else '(none — not shared)'}")
    print(f"    Outgoing Edges  : {len(node_edges)}")

    if node_edges:
        for edge in node_edges:
            tgt = edge.get("target", "?")
            w   = edge.get("weight", edge.get("strength", 0.0))
            tgt_name = metadata[tgt].get("filename", f"Node {tgt}") if isinstance(tgt, int) and tgt < len(metadata) else f"Node {tgt}"
            print(f"      → Node {tgt} ({tgt_name[:40]}) | similarity={w:.4f}")

# ─────────────────────────────────────────────────────────────────────────────
# 4. Similarity matrix
# ─────────────────────────────────────────────────────────────────────────────
print()
print("=" * 70)
print("SIMILARITY MATRIX (edge weights)")
print("=" * 70)

labels = [meta.get("filename", f"Node {i}")[:30] for i, meta in enumerate(metadata)]

# Build full weight matrix
import numpy as np
W = np.zeros((n, n))
for i in range(n):
    for edge in edges.get(str(i), []):
        j = edge.get("target")
        w = edge.get("weight", edge.get("strength", 0.0))
        if isinstance(j, int) and 0 <= j < n:
            W[i, j] = w

header = "".ljust(32) + "".join(f"[{j}]".rjust(8) for j in range(n))
print(header)
for i in range(n):
    row = f"  [{i}] {labels[i][:26].ljust(28)}"
    for j in range(n):
        if i == j:
            row += "    --  "
        elif W[i, j] > 0:
            row += f"  {W[i,j]:.4f}"
        else:
            row += "    --  "
    print(row)

print()
print("=" * 70)
print("DIAGNOSIS")
print("=" * 70)

total_edges = sum(len(edges.get(str(i), [])) for i in range(n))
unconnected = [i for i in range(n) if not edges.get(str(i), [])]
no_room     = [i for i, m in enumerate(metadata) if not m.get("rooms")]

print(f"  Total nodes        : {n}")
print(f"  Total directed edges: {total_edges}")
print(f"  Unconnected nodes  : {unconnected} {'<-- PROBLEM: no similarity edges' if unconnected else '(none)'}")
print(f"  Nodes without room : {no_room} {'<-- NOT shared with any room' if no_room else '(all tagged)'}")

if unconnected:
    print()
    print("  ROOT CAUSE: Unconnected nodes means their similarity score fell")
    print("  below the resonance_threshold. Check config.resonance_threshold.")
    print(f"  Current threshold  : {state['config'].get('resonance_threshold', '?')}")

print()
print("Done.")
