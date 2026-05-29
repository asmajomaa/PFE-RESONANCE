"""
scratch/reclassify_nodes.py
============================
Directly calls the Anthropic API to properly classify every node
in the saved graph, then patches graph_state.json with the results.

Run this OFFLINE (server does not need to be running).
Run: python scratch/reclassify_nodes.py
"""
import sys, os, json, shutil, time, re
sys.stdout.reconfigure(encoding="utf-8")

# ── Load .env manually ────────────────────────────────────────────────────────
env_path = ".env"
if os.path.exists(env_path):
    for line in open(env_path, encoding="utf-8"):
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, _, v = line.partition("=")
            os.environ.setdefault(k.strip(), v.strip())

ANTHROPIC_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
if not ANTHROPIC_KEY:
    print("ERROR: ANTHROPIC_API_KEY not found in .env")
    sys.exit(1)

# ── Load the active graph state ───────────────────────────────────────────────
ACTIVE = ".resonance_graph/active/graph_state.json"
if not os.path.exists(ACTIVE):
    print(f"ERROR: {ACTIVE} not found.")
    sys.exit(1)

with open(ACTIVE, "r", encoding="utf-8") as f:
    state = json.load(f)

n = state["node_count"]
metadata = state["metadata"]
print(f"Loaded graph: {n} nodes\n")

# ── Call Anthropic directly ───────────────────────────────────────────────────
try:
    import anthropic
except ImportError:
    print("ERROR: 'anthropic' package not installed. Run: pip install anthropic")
    sys.exit(1)

client = anthropic.Anthropic(api_key=ANTHROPIC_KEY)

BANDS = ["fundamental", "procedural", "analytical", "applicative", "creative"]
BAND_ORDER = {b: i for i, b in enumerate(BANDS)}

def classify_node(text: str, filename: str) -> dict:
    """Call Claude directly with the pedagogical classification prompt."""
    # Truncate to avoid token limits
    text_sample = text[:3000] if len(text) > 3000 else text

    prompt = f"""You are a Senior Educational Psychologist and PhD Curriculum Designer.
Classify this educational content into the 5-Band Cognitive Taxonomy.

CONTENT (from: {filename}):
{text_sample}

5 BANDS:
1. fundamental  - Factual recall, definitions, "what is X?"
2. procedural   - Step-by-step methods, algorithms, derivations, "how to do X?"
3. analytical   - Proofs, comparisons, logical deconstruction, "why does X happen?"
4. applicative  - Real-world scenarios, case studies, applying theory
5. creative     - Synthesis, design, open-ended creation

Return ONLY valid JSON (no markdown, no explanation):
{{
  "fundamental": 0.10,
  "procedural": 0.25,
  "analytical": 0.40,
  "applicative": 0.15,
  "creative": 0.10,
  "dominant_band": "analytical",
  "confidence": 0.88,
  "difficulty": 6.5,
  "reasoning": "Brief explanation"
}}

The 5 band scores MUST sum to exactly 1.0. dominant_band MUST match the highest score."""

    try:
        response = client.messages.create(
            model="claude-haiku-4-5",  # fast + cheap for classification
            max_tokens=512,
            messages=[{"role": "user", "content": prompt}]
        )
        raw = response.content[0].text.strip()
        # Strip markdown fences if present
        raw = re.sub(r'^```json\s*', '', raw)
        raw = re.sub(r'\s*```$', '', raw)
        result = json.loads(raw)

        # Validate and normalise band scores
        band_sum = sum(result.get(b, 0.0) for b in BANDS)
        if abs(band_sum - 1.0) > 0.05:
            for b in BANDS:
                result[b] = result.get(b, 0.2) / band_sum

        # Ensure dominant_band is valid
        if result.get("dominant_band") not in BANDS:
            result["dominant_band"] = max(BANDS, key=lambda b: result.get(b, 0.0))

        return result
    except Exception as e:
        print(f"  WARNING: Claude call failed: {e}")
        return None


# ── Process every node ────────────────────────────────────────────────────────
new_primary_concepts = []
new_confidences = []

for i, meta in enumerate(metadata):
    filename = meta.get("filename", meta.get("title", f"Node {i}"))
    raw_text = meta.get("_raw_text", "")

    if not raw_text:
        print(f"  Node {i} ({filename}): No raw text stored — skipping")
        new_primary_concepts.append(meta.get("primary_concept", "unknown"))
        new_confidences.append(float(meta.get("band_confidence", 0.5)))
        continue

    print(f"  Classifying Node {i}: {filename} ({len(raw_text)} chars)...")
    result = classify_node(raw_text, filename)

    if result:
        dominant = result["dominant_band"]
        conf = float(result.get("confidence", 0.85))
        difficulty = float(result.get("difficulty", 5.0))
        reasoning = result.get("reasoning", "")

        print(f"    → dominant_band={dominant} | confidence={conf:.2f} | difficulty={difficulty}")
        print(f"      {reasoning[:100]}")

        # Update metadata in place
        for b in BANDS:
            meta[f"band_{b}"] = result.get(b, 0.2)
        meta["primary_concept"] = dominant
        meta["band_confidence"] = conf
        meta["difficulty"] = difficulty
        meta["llm_reasoning"] = reasoning
        meta["band_source"] = "llm_reclassify_script"

        new_primary_concepts.append(dominant)
        new_confidences.append(conf)
    else:
        # Keep existing or fallback
        new_primary_concepts.append(meta.get("primary_concept", "unknown"))
        new_confidences.append(float(meta.get("band_confidence", 0.5)))

    time.sleep(0.5)  # Rate limit buffer

# ── Patch the state ───────────────────────────────────────────────────────────
state["primary_concepts"] = new_primary_concepts
state["confidences"] = new_confidences
state["metadata"] = metadata

tmp = ACTIVE + ".tmp"
with open(tmp, "w", encoding="utf-8") as f:
    json.dump(state, f, indent=2, ensure_ascii=False)
shutil.move(tmp, ACTIVE)

print(f"\n✅ graph_state.json patched with LLM classifications.")
print(f"\nFinal primary_concepts: {new_primary_concepts}")
print(f"Final confidences:      {[round(c, 3) for c in new_confidences]}")
print("\nRestart the backend server to pick up the new classifications.")
