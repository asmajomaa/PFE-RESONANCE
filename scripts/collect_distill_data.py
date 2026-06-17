"""
scripts/collect_distill_data.py
===============================
Phase 2.5 — Assemble a clean LoRA training file from DeepSeek web-chat replies.

Workflow (no API / no network needed):
  1. Generate batches with data/distill/DEEPSEEK_PROMPT.md in DeepSeek chat.
  2. Paste each reply into  data/distill/raw.json  (append one reply after another;
     several JSON arrays in the one file is fine), OR drop separate files into a
     data/distill/raw/ folder.
  3. Run this script. It extracts EVERY JSON array it can find (tolerating ```json
     fences, surrounding prose, and a truncated final object), validates each
     example, dedupes, and writes data/distill/train.jsonl as (instruction, input,
     output) records for supervised fine-tuning. Prints per-band/per-type coverage.

Usage:
    python scripts/collect_distill_data.py
"""

import json
import re
import sys
from pathlib import Path

RAW_FILES = [Path("data/distill/raw.json"), Path("data/distill/raw.TXT")]
RAW_DIR = Path("data/distill/raw")
OUT_JSONL = Path("data/distill/train.jsonl")
BANDS = {"fundamental", "foundational", "applied", "analytical", "creative"}
TYPES = {"quiz", "exercise", "summary"}

INSTRUCTION = (
    "You are the Resonance Engine content generator. Using ONLY the provided source "
    "material, write {type} content at the '{band}' cognitive (Bloom) level. "
    "Return valid JSON."
)


def _iter_array_spans(text: str):
    """Yield substrings for every top-level [...] array via a string-aware bracket scan."""
    depth = 0
    start = -1
    in_str = False
    esc = False
    for i, ch in enumerate(text):
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "[":
            if depth == 0:
                start = i
            depth += 1
        elif ch == "]":
            if depth > 0:
                depth -= 1
                if depth == 0 and start != -1:
                    yield text[start:i + 1]
                    start = -1
    if depth > 0 and start != -1:  # truncated final array (never closed)
        yield text[start:]


def _parse_array(span: str):
    """Parse a JSON array; if truncated, trim the dangling final object and retry."""
    for end in range(len(span), 1, -1):
        chunk = span[:end].rstrip().rstrip(",")
        if not chunk.endswith("]"):
            chunk += "]"
        try:
            data = json.loads(chunk)
            if isinstance(data, list):
                return data
        except json.JSONDecodeError:
            continue
    return []


def _extract_examples(text: str):
    if "```" in text:
        text = re.sub(r"```(?:json)?", "", text)
    out = []
    for span in _iter_array_spans(text):
        out.extend(_parse_array(span))
    return out


def _valid(ex) -> bool:
    if not isinstance(ex, dict):
        return False
    if ex.get("band") not in BANDS or ex.get("type") not in TYPES:
        return False
    if not isinstance(ex.get("source"), str) or len(ex["source"].strip()) < 20:
        return False
    c = ex.get("content")
    if not isinstance(c, dict):
        return False
    t = ex["type"]
    if t == "quiz":
        qs = c.get("questions")
        return isinstance(qs, list) and len(qs) >= 1 and all(
            isinstance(q, dict) and q.get("question") and isinstance(q.get("options"), list)
            and q.get("correct_answer") in q.get("options", []) for q in qs)
    if t == "exercise":
        el = c.get("exercises")
        return isinstance(el, list) and len(el) >= 1 and all(
            isinstance(e, dict) and e.get("problem") for e in el)
    if t == "summary":
        return isinstance(c.get("summary"), str) and len(c["summary"].strip()) >= 20
    return False


def main():
    sources = [f for f in RAW_FILES if f.exists() and f.stat().st_size > 0]
    if RAW_DIR.exists():
        sources += sorted(RAW_DIR.glob("*.txt")) + sorted(RAW_DIR.glob("*.json"))

    if not sources:
        RAW_FILES[0].parent.mkdir(parents=True, exist_ok=True)
        print(f"No data yet. Paste DeepSeek replies into {RAW_FILES[0]} (append as many as you like),")
        print("then re-run this script.")
        sys.exit(0)

    records, seen = [], set()
    per_band, per_type = {}, {}
    raw_count = kept = 0
    for f in sources:
        examples = _extract_examples(f.read_text(encoding="utf-8", errors="ignore"))
        raw_count += len(examples)
        for ex in examples:
            if not _valid(ex):
                continue
            key = (ex["source"].strip()[:120], ex["type"], ex["band"])
            if key in seen:
                continue
            seen.add(key)
            kept += 1
            per_band[ex["band"]] = per_band.get(ex["band"], 0) + 1
            per_type[ex["type"]] = per_type.get(ex["type"], 0) + 1
            records.append({
                "instruction": INSTRUCTION.format(type=ex["type"], band=ex["band"]),
                "input": f"SOURCE:\n{ex['source'].strip()}",
                "output": json.dumps(ex["content"], ensure_ascii=False),
            })

    OUT_JSONL.parent.mkdir(parents=True, exist_ok=True)
    with OUT_JSONL.open("w", encoding="utf-8") as fh:
        for r in records:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")

    print("\n" + "=" * 56)
    print("DISTILLATION DATASET ASSEMBLED")
    print("=" * 56)
    print(f"  Sources read    : {len(sources)}")
    print(f"  Raw examples    : {raw_count}")
    print(f"  Valid & deduped : {kept}  -> {OUT_JSONL}")
    print(f"  Per band        : {dict(sorted(per_band.items()))}")
    print(f"  Per type        : {dict(sorted(per_type.items()))}")
    if raw_count and kept < raw_count:
        print(f"  Rejected        : {raw_count - kept} (schema/dup) — check band/type/correct_answer fields")
    if kept < 300:
        print(f"\n  Tip: aim for >=300 examples (currently {kept}). Run the DeepSeek prompt a few more times.")
    print("=" * 56)


if __name__ == "__main__":
    main()
