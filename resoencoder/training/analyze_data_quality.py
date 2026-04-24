"""
Brutally Honest Data Quality Audit for Resonance Engine Training Data
=====================================================================
Analyzes ALL pedagogical datasets for training fitness.
No sugar-coating. Every flaw gets logged.
"""

import json
import sys
import os
import re
import math
import hashlib
from pathlib import Path
from collections import Counter, defaultdict
from typing import Dict, List, Tuple, Any, Optional
import statistics

# ============================================================================
# Configuration
# ============================================================================

DATASETS_DIR = Path(__file__).parent.parent.parent  # resonance_engin root
TRAINING_DIR = Path(__file__).parent  # training dir

# The 5 cognitive bands the model must learn
BANDS = ["fundamental", "procedural", "analytical", "applicative", "creative"]

# Quality thresholds
MIN_TEXT_LENGTH = 100       # chars - absolute minimum
IDEAL_MIN_TEXT_LENGTH = 200 # chars - recommended minimum
MAX_TEXT_LENGTH = 50000     # chars
MIN_DIFFICULTY = 1.0
MAX_DIFFICULTY = 10.0
LABEL_SUM_TOLERANCE = 0.05  # labels must sum to 1.0 ± this

# ============================================================================
# Analysis Functions
# ============================================================================

def load_dataset(path: Path) -> Tuple[List[Dict], str]:
    """Load a JSON or JSONL dataset file."""
    try:
        if path.suffix == ".jsonl":
            docs = []
            with open(path, 'r', encoding='utf-8') as f:
                for line in f:
                    line = line.strip()
                    if line:
                        docs.append(json.loads(line))
            return docs, "ok"
            
        with open(path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        if isinstance(data, dict) and 'documents' in data:
            return data['documents'], "ok"
        elif isinstance(data, list):
            return data, "ok"
        else:
            return [], f"UNEXPECTED STRUCTURE: keys={list(data.keys()) if isinstance(data, dict) else type(data)}"
    except json.JSONDecodeError as e:
        return [], f"JSON PARSE ERROR: {e}"
    except Exception as e:
        return [], f"LOAD ERROR: {e}"


def analyze_text_quality(documents: List[Dict]) -> Dict:
    """Deep text quality analysis."""
    results = {
        "total_docs": len(documents),
        "empty_text": 0,
        "missing_text": 0,
        "too_short": 0,           # < MIN_TEXT_LENGTH
        "below_ideal": 0,        # < IDEAL_MIN_TEXT_LENGTH
        "too_long": 0,
        "text_lengths": [],
        "word_counts": [],
        "sentence_counts": [],
        "avg_words_per_sentence": [],
        "contains_latex": 0,
        "contains_code": 0,
        "contains_html": 0,
        "contains_urls": 0,
        "high_nonascii_ratio": 0,  # >10% non-ASCII
        "truncated_texts": 0,     # ends with "..."
        "duplicate_texts": 0,
        "near_duplicate_texts": 0,
        "language_issues": 0,
        "encoding_artifacts": 0,
    }
    
    text_hashes = Counter()
    text_prefixes = Counter()  # first 200 chars for near-duplicate detection
    
    for doc in documents:
        text = doc.get("text", "")
        
        if text is None:
            results["missing_text"] += 1
            continue
        if not isinstance(text, str):
            results["missing_text"] += 1
            continue
            
        text = text.strip()
        
        if len(text) == 0:
            results["empty_text"] += 1
            continue
        
        # Length analysis
        text_len = len(text)
        results["text_lengths"].append(text_len)
        
        if text_len < MIN_TEXT_LENGTH:
            results["too_short"] += 1
        elif text_len < IDEAL_MIN_TEXT_LENGTH:
            results["below_ideal"] += 1
        if text_len > MAX_TEXT_LENGTH:
            results["too_long"] += 1
        
        # Word/sentence analysis
        words = text.split()
        word_count = len(words)
        results["word_counts"].append(word_count)
        
        sentences = re.split(r'[.!?]+', text)
        sentences = [s.strip() for s in sentences if s.strip()]
        sent_count = len(sentences)
        results["sentence_counts"].append(sent_count)
        
        if sent_count > 0:
            results["avg_words_per_sentence"].append(word_count / sent_count)
        
        # Content markers
        if re.search(r'\\\\[a-zA-Z]+|\\$.*\\$|\\\\frac|\\\\sum|\\\\int', text):
            results["contains_latex"] += 1
        if re.search(r'```|def |class |import |function |var |const ', text):
            results["contains_code"] += 1
        if re.search(r'<[a-zA-Z][^>]*>', text):
            results["contains_html"] += 1
        if re.search(r'https?://\S+', text):
            results["contains_urls"] += 1
        
        # Encoding quality
        non_ascii = sum(1 for c in text if ord(c) > 127)
        if non_ascii / max(len(text), 1) > 0.1:
            results["high_nonascii_ratio"] += 1
        
        # Encoding artifacts (mojibake indicators)
        if re.search(r'Ã©|Ã¨|â€™|â€"|Ã¼|Ã¶|Ã¤|Â', text):
            results["encoding_artifacts"] += 1
        
        # Truncation
        if text.rstrip().endswith("..."):
            results["truncated_texts"] += 1
        
        # Duplicate detection
        text_hash = hashlib.md5(text.encode('utf-8', errors='ignore')).hexdigest()
        text_hashes[text_hash] += 1
        
        # Near-duplicate (prefix matching)
        prefix = text[:200].lower().strip()
        text_prefixes[prefix] += 1
    
    # Count exact duplicates
    results["duplicate_texts"] = sum(count - 1 for count in text_hashes.values() if count > 1)
    # Count near-duplicates (shared prefix)
    results["near_duplicate_texts"] = sum(count - 1 for count in text_prefixes.values() if count > 1)
    
    return results


def analyze_labels(documents: List[Dict]) -> Dict:
    """Label quality and distribution analysis."""
    results = {
        "missing_labels": 0,
        "malformed_labels": 0,
        "missing_bands": defaultdict(int),  # which bands are missing
        "invalid_values": 0,       # values outside [0, 1]
        "negative_values": 0,
        "sum_violations": 0,       # labels don't sum to ~1.0
        "sum_values": [],
        "band_distributions": {band: [] for band in BANDS},
        "primary_band_counts": Counter(),
        "all_zero_labels": 0,
        "uniform_labels": 0,       # all bands ~0.2 (model-useless)
        "extreme_labels": 0,       # one band = 1.0, rest = 0.0
        "identical_label_sets": 0,
        "label_entropy_values": [],
    }
    
    label_signatures = Counter()
    
    for doc in documents:
        labels = doc.get("labels")
        
        if labels is None:
            results["missing_labels"] += 1
            continue
        
        if not isinstance(labels, dict):
            results["malformed_labels"] += 1
            continue
        
        # Check for missing bands
        band_values = []
        missing = False
        for band in BANDS:
            val = labels.get(band)
            if val is None:
                results["missing_bands"][band] += 1
                missing = True
                band_values.append(0.0)
            else:
                try:
                    val = float(val)
                except (TypeError, ValueError):
                    results["invalid_values"] += 1
                    band_values.append(0.0)
                    continue
                    
                if val < 0:
                    results["negative_values"] += 1
                if val < 0 or val > 1.0:
                    results["invalid_values"] += 1
                    
                band_values.append(val)
                results["band_distributions"][band].append(val)
        
        if missing:
            results["malformed_labels"] += 1
        
        # Sum check
        label_sum = sum(band_values)
        results["sum_values"].append(label_sum)
        if abs(label_sum - 1.0) > LABEL_SUM_TOLERANCE:
            results["sum_violations"] += 1
        
        # All-zero check
        if all(v == 0.0 for v in band_values):
            results["all_zero_labels"] += 1
        
        # Uniformity check (all ~0.2 ± 0.05)
        if all(abs(v - 0.2) < 0.05 for v in band_values) and len(band_values) == 5:
            results["uniform_labels"] += 1
        
        # Extreme check (one band dominates at 1.0)
        if any(v >= 0.95 for v in band_values):
            results["extreme_labels"] += 1
        
        # Primary band
        if band_values and max(band_values) > 0:
            primary_idx = band_values.index(max(band_values))
            results["primary_band_counts"][BANDS[primary_idx]] += 1
        
        # Label entropy (information content)
        entropy = 0.0
        for v in band_values:
            if v > 1e-10:
                entropy -= v * math.log2(v)
        results["label_entropy_values"].append(entropy)
        
        # Label signature for detecting cookie-cutter labels
        sig = tuple(round(v, 2) for v in band_values)
        label_signatures[sig] += 1
    
    # Count identical label sets
    results["identical_label_sets"] = sum(
        count for sig, count in label_signatures.most_common(20) if count > 5
    )
    results["top_label_signatures"] = [
        {"labels": dict(zip(BANDS, sig)), "count": count}
        for sig, count in label_signatures.most_common(10)
    ]
    
    return results


def analyze_difficulty(documents: List[Dict]) -> Dict:
    """Difficulty score distribution analysis."""
    results = {
        "missing_difficulty": 0,
        "invalid_difficulty": 0,
        "out_of_range": 0,
        "difficulty_values": [],
        "difficulty_histogram": Counter(),  # binned to integer
    }
    
    for doc in documents:
        diff = doc.get("difficulty")
        
        if diff is None:
            results["missing_difficulty"] += 1
            continue
        
        try:
            diff = float(diff)
        except (TypeError, ValueError):
            results["invalid_difficulty"] += 1
            continue
        
        if diff < MIN_DIFFICULTY or diff > MAX_DIFFICULTY:
            results["out_of_range"] += 1
        
        results["difficulty_values"].append(diff)
        results["difficulty_histogram"][int(round(diff))] += 1
    
    return results


def analyze_metadata(documents: List[Dict]) -> Dict:
    """Source, ID, and metadata analysis."""
    results = {
        "missing_id": 0,
        "missing_source": 0,
        "duplicate_ids": 0,
        "source_distribution": Counter(),
        "has_level": 0,
        "level_distribution": Counter(),
    }
    
    id_counter = Counter()
    
    for doc in documents:
        doc_id = doc.get("id")
        if not doc_id:
            results["missing_id"] += 1
        else:
            id_counter[doc_id] += 1
        
        source = doc.get("source", "UNKNOWN")
        if source == "UNKNOWN" or not source:
            results["missing_source"] += 1
        results["source_distribution"][source] += 1
        
        level = doc.get("level")
        if level:
            results["has_level"] += 1
            results["level_distribution"][level] += 1
    
    results["duplicate_ids"] = sum(c - 1 for c in id_counter.values() if c > 1)
    
    return results


def compute_statistics(values: List[float]) -> Dict:
    """Compute descriptive statistics."""
    if not values:
        return {"count": 0}
    
    sorted_vals = sorted(values)
    n = len(sorted_vals)
    
    return {
        "count": n,
        "min": round(min(values), 4),
        "max": round(max(values), 4),
        "mean": round(statistics.mean(values), 4),
        "median": round(statistics.median(values), 4),
        "stdev": round(statistics.stdev(values), 4) if n > 1 else 0,
        "p5": round(sorted_vals[int(n * 0.05)], 4),
        "p25": round(sorted_vals[int(n * 0.25)], 4),
        "p75": round(sorted_vals[int(n * 0.75)], 4),
        "p95": round(sorted_vals[int(n * 0.95)], 4),
    }


def format_report(
    filename: str,
    doc_count: int,
    text_results: Dict,
    label_results: Dict,
    diff_results: Dict,
    meta_results: Dict
) -> str:
    """Format analysis results into a readable report."""
    lines = []
    sep = "=" * 80
    subsep = "-" * 60
    
    lines.append(f"\n{sep}")
    lines.append(f"DATASET: {filename}")
    lines.append(f"DOCUMENTS: {doc_count}")
    lines.append(sep)
    
    # ---- TEXT QUALITY ----
    lines.append(f"\n{'TEXT QUALITY':^60}")
    lines.append(subsep)
    
    fatal_text = text_results["missing_text"] + text_results["empty_text"]
    warn_text = text_results["too_short"] + text_results["below_ideal"]
    
    lines.append(f"  FATAL - Missing/null text:     {text_results['missing_text']}")
    lines.append(f"  FATAL - Empty text:            {text_results['empty_text']}")
    lines.append(f"  WARN  - Too short (<{MIN_TEXT_LENGTH} chars): {text_results['too_short']}")
    lines.append(f"  WARN  - Below ideal (<{IDEAL_MIN_TEXT_LENGTH}):    {text_results['below_ideal']}")
    lines.append(f"  WARN  - Too long (>{MAX_TEXT_LENGTH}):     {text_results['too_long']}")
    lines.append(f"  WARN  - Truncated ('...'):      {text_results['truncated_texts']}")
    lines.append(f"  INFO  - Contains LaTeX:         {text_results['contains_latex']}")
    lines.append(f"  INFO  - Contains code:          {text_results['contains_code']}")
    lines.append(f"  WARN  - Contains HTML tags:     {text_results['contains_html']}")
    lines.append(f"  WARN  - Contains raw URLs:      {text_results['contains_urls']}")
    lines.append(f"  WARN  - High non-ASCII ratio:   {text_results['high_nonascii_ratio']}")
    lines.append(f"  FATAL - Encoding artifacts:     {text_results['encoding_artifacts']}")
    lines.append(f"  FATAL - Exact duplicates:       {text_results['duplicate_texts']}")
    lines.append(f"  WARN  - Near-duplicates:        {text_results['near_duplicate_texts']}")
    
    if text_results["text_lengths"]:
        stats = compute_statistics(text_results["text_lengths"])
        lines.append(f"\n  Text Length Distribution:")
        lines.append(f"    Min: {stats['min']}  P5: {stats['p5']}  P25: {stats['p25']}  Median: {stats['median']}")
        lines.append(f"    P75: {stats['p75']}  P95: {stats['p95']}  Max: {stats['max']}  Stdev: {stats['stdev']}")
    
    if text_results["word_counts"]:
        stats = compute_statistics(text_results["word_counts"])
        lines.append(f"  Word Count Distribution:")
        lines.append(f"    Min: {stats['min']}  Median: {stats['median']}  Mean: {stats['mean']}  Max: {stats['max']}")
    
    usable = doc_count - fatal_text
    lines.append(f"\n  >> USABLE TEXTS: {usable}/{doc_count} ({usable/max(doc_count,1)*100:.1f}%)")
    
    # ---- LABEL QUALITY ----
    lines.append(f"\n{'LABEL QUALITY':^60}")
    lines.append(subsep)
    
    lines.append(f"  FATAL - Missing labels:         {label_results['missing_labels']}")
    lines.append(f"  FATAL - Malformed labels:       {label_results['malformed_labels']}")
    lines.append(f"  FATAL - Invalid values:         {label_results['invalid_values']}")
    lines.append(f"  FATAL - Negative values:        {label_results['negative_values']}")
    lines.append(f"  FATAL - All-zero labels:        {label_results['all_zero_labels']}")
    lines.append(f"  WARN  - Sum violations:         {label_results['sum_violations']} (tolerance: +/-{LABEL_SUM_TOLERANCE})")
    lines.append(f"  WARN  - Uniform labels (~0.2):  {label_results['uniform_labels']}")
    lines.append(f"  WARN  - Extreme labels (>=0.95):{label_results['extreme_labels']}")
    lines.append(f"  WARN  - Cookie-cutter labels:   {label_results['identical_label_sets']} docs share top-10 signatures")
    
    # Primary band distribution
    lines.append(f"\n  Primary Band Distribution:")
    total_labeled = sum(label_results["primary_band_counts"].values())
    for band in BANDS:
        count = label_results["primary_band_counts"].get(band, 0)
        pct = count / max(total_labeled, 1) * 100
        bar = "#" * int(pct / 2)
        balance = "OK" if 10 <= pct <= 30 else "IMBALANCED" if pct < 10 or pct > 40 else "SKEWED"
        lines.append(f"    {band:13s}: {count:5d} ({pct:5.1f}%) {bar:25s} [{balance}]")
    
    # Top label signatures (cookie-cutter detection)
    if label_results.get("top_label_signatures"):
        lines.append(f"\n  Top 5 Most Repeated Label Signatures:")
        for i, sig in enumerate(label_results["top_label_signatures"][:5]):
            labels_str = ", ".join(f"{k}={v}" for k, v in sig["labels"].items())
            lines.append(f"    {i+1}. [{labels_str}] x{sig['count']}")
    
    # Band value statistics
    lines.append(f"\n  Per-Band Value Statistics:")
    for band in BANDS:
        vals = label_results["band_distributions"].get(band, [])
        if vals:
            stats = compute_statistics(vals)
            lines.append(f"    {band:13s}: mean={stats['mean']:.3f}  stdev={stats['stdev']:.3f}  median={stats['median']:.3f}  [min={stats['min']}, max={stats['max']}]")
    
    # Label entropy
    if label_results["label_entropy_values"]:
        ent_stats = compute_statistics(label_results["label_entropy_values"])
        lines.append(f"\n  Label Entropy (info content):  mean={ent_stats['mean']:.3f}  stdev={ent_stats['stdev']:.3f}")
        if ent_stats['stdev'] < 0.1:
            lines.append(f"    >> CRITICAL: Very low entropy variance = labels are nearly identical across documents!")
    
    # ---- DIFFICULTY QUALITY ----
    lines.append(f"\n{'DIFFICULTY QUALITY':^60}")
    lines.append(subsep)
    
    lines.append(f"  FATAL - Missing difficulty:     {diff_results['missing_difficulty']}")
    lines.append(f"  FATAL - Invalid difficulty:     {diff_results['invalid_difficulty']}")
    lines.append(f"  WARN  - Out of range [1,10]:    {diff_results['out_of_range']}")
    
    if diff_results["difficulty_values"]:
        stats = compute_statistics(diff_results["difficulty_values"])
        lines.append(f"\n  Difficulty Distribution:")
        lines.append(f"    Min: {stats['min']}  Median: {stats['median']}  Mean: {stats['mean']}  Max: {stats['max']}  Stdev: {stats['stdev']}")
        
        lines.append(f"\n  Difficulty Histogram:")
        for level in range(1, 11):
            count = diff_results["difficulty_histogram"].get(level, 0)
            pct = count / max(len(diff_results["difficulty_values"]), 1) * 100
            bar = "#" * int(pct)
            lines.append(f"    {level:2d}: {count:5d} ({pct:5.1f}%) {bar}")
        
        # Check for clustering
        if stats['stdev'] < 1.0:
            lines.append(f"    >> CRITICAL: Difficulty stdev={stats['stdev']:.2f} — values are tightly clustered!")
        if stats['min'] == stats['max']:
            lines.append(f"    >> FATAL: ALL difficulties are identical ({stats['min']})!")
    
    # ---- METADATA ----
    lines.append(f"\n{'METADATA QUALITY':^60}")
    lines.append(subsep)
    
    lines.append(f"  WARN  - Missing IDs:            {meta_results['missing_id']}")
    lines.append(f"  WARN  - Duplicate IDs:          {meta_results['duplicate_ids']}")
    lines.append(f"  WARN  - Missing source:         {meta_results['missing_source']}")
    
    lines.append(f"\n  Source Distribution:")
    for source, count in meta_results["source_distribution"].most_common():
        pct = count / max(doc_count, 1) * 100
        lines.append(f"    {source:30s}: {count:5d} ({pct:5.1f}%)")
    
    if meta_results["level_distribution"]:
        lines.append(f"\n  Level Distribution:")
        for level, count in meta_results["level_distribution"].most_common():
            lines.append(f"    {level:20s}: {count:5d}")
    
    # ---- OVERALL VERDICT ----
    lines.append(f"\n{'OVERALL VERDICT':^60}")
    lines.append(sep)
    
    fatal_count = (
        text_results["missing_text"] + text_results["empty_text"] +
        text_results["duplicate_texts"] + text_results["encoding_artifacts"] +
        label_results["missing_labels"] + label_results["malformed_labels"] +
        label_results["all_zero_labels"] + label_results["invalid_values"] +
        diff_results["missing_difficulty"] + diff_results["invalid_difficulty"]
    )
    
    warn_count = (
        text_results["too_short"] + text_results["below_ideal"] +
        text_results["truncated_texts"] + text_results["contains_html"] +
        text_results["near_duplicate_texts"] +
        label_results["sum_violations"] + label_results["uniform_labels"] +
        label_results["identical_label_sets"] +
        diff_results["out_of_range"]
    )
    
    health = doc_count - fatal_count
    health_pct = health / max(doc_count, 1) * 100
    
    if health_pct >= 95:
        grade = "A"
    elif health_pct >= 85:
        grade = "B"
    elif health_pct >= 70:
        grade = "C"
    elif health_pct >= 50:
        grade = "D"
    else:
        grade = "F"
    
    lines.append(f"  Total documents:    {doc_count}")
    lines.append(f"  Fatal issues:       {fatal_count}")
    lines.append(f"  Warnings:           {warn_count}")
    lines.append(f"  Healthy documents:  {health} ({health_pct:.1f}%)")
    lines.append(f"  GRADE: {grade}")
    lines.append(sep)
    
    return "\n".join(lines)


# ============================================================================
# Cross-Dataset Analysis
# ============================================================================

def cross_dataset_analysis(all_docs: List[Dict], all_reports: List[str]) -> str:
    """Analyze the MERGED dataset for global quality signals."""
    lines = []
    sep = "=" * 80
    
    lines.append(f"\n\n{'#' * 80}")
    lines.append(f"{'CROSS-DATASET ANALYSIS (ALL DATA MERGED)':^80}")
    lines.append(f"{'#' * 80}")
    lines.append(f"\nTotal documents across ALL files: {len(all_docs)}")
    
    # Global duplicate detection
    text_hashes = Counter()
    for doc in all_docs:
        text = doc.get("text", "")
        if text:
            h = hashlib.md5(text.encode('utf-8', errors='ignore')).hexdigest()
            text_hashes[h] += 1
    
    cross_dupes = sum(c - 1 for c in text_hashes.values() if c > 1)
    lines.append(f"\n  CROSS-FILE EXACT DUPLICATES: {cross_dupes}")
    if cross_dupes > 0:
        lines.append(f"    >> CRITICAL: {cross_dupes} documents appear in multiple dataset files!")
    
    # Global band balance
    all_primaries = Counter()
    for doc in all_docs:
        labels = doc.get("labels", {})
        if labels and isinstance(labels, dict):
            vals = [labels.get(b, 0) for b in BANDS]
            if max(vals) > 0:
                primary = BANDS[vals.index(max(vals))]
                all_primaries[primary] += 1
    
    total_labeled = sum(all_primaries.values())
    lines.append(f"\n  GLOBAL PRIMARY BAND DISTRIBUTION ({total_labeled} labeled docs):")
    imbalance_score = 0
    for band in BANDS:
        count = all_primaries.get(band, 0)
        pct = count / max(total_labeled, 1) * 100
        ideal = 20.0
        deviation = abs(pct - ideal)
        imbalance_score += deviation
        bar = "#" * int(pct / 2)
        status = "SEVERE" if deviation > 15 else ("WARN" if deviation > 8 else "OK")
        lines.append(f"    {band:13s}: {count:5d} ({pct:5.1f}%) deviation={deviation:.1f}pp [{status}] {bar}")
    
    lines.append(f"    Total Imbalance Score: {imbalance_score:.1f}pp (0=perfect, >50=critical)")
    
    # Global difficulty distribution
    all_diffs = [doc.get("difficulty") for doc in all_docs if doc.get("difficulty") is not None]
    all_diffs = [float(d) for d in all_diffs if isinstance(d, (int, float))]
    
    if all_diffs:
        diff_stats = compute_statistics(all_diffs)
        lines.append(f"\n  GLOBAL DIFFICULTY DISTRIBUTION:")
        lines.append(f"    Mean: {diff_stats['mean']}  Median: {diff_stats['median']}  Stdev: {diff_stats['stdev']}")
        lines.append(f"    Min: {diff_stats['min']}  Max: {diff_stats['max']}")
        
        # Difficulty coverage
        covered_levels = set(int(round(d)) for d in all_diffs)
        missing_levels = set(range(1, 11)) - covered_levels
        if missing_levels:
            lines.append(f"    >> WARNING: Difficulty levels with ZERO samples: {sorted(missing_levels)}")
        
        # Check for mean clustering
        if diff_stats['stdev'] < 1.5:
            lines.append(f"    >> CRITICAL: Global stdev={diff_stats['stdev']:.2f} — difficulty scores are too clustered!")
            lines.append(f"       The model will not learn to differentiate easy from hard content.")
    
    # Source diversity
    all_sources = Counter()
    for doc in all_docs:
        all_sources[doc.get("source", "UNKNOWN")] += 1
    
    lines.append(f"\n  GLOBAL SOURCE DIVERSITY ({len(all_sources)} unique sources):")
    for source, count in all_sources.most_common(15):
        pct = count / len(all_docs) * 100
        lines.append(f"    {source:35s}: {count:5d} ({pct:5.1f}%)")
    
    # ---- TRAINING FITNESS VERDICT ----
    lines.append(f"\n{'TRAINING FITNESS ASSESSMENT':^80}")
    lines.append(sep)
    
    issues = []
    if cross_dupes > 100:
        issues.append(f"FATAL: {cross_dupes} cross-file duplicates will cause data leakage")
    if imbalance_score > 50:
        issues.append(f"FATAL: Band imbalance score {imbalance_score:.0f}pp — model will be biased toward dominant bands")
    elif imbalance_score > 30:
        issues.append(f"WARN: Band imbalance score {imbalance_score:.0f}pp — consider rebalancing")
    if all_diffs and diff_stats['stdev'] < 1.5:
        issues.append(f"FATAL: Difficulty clustering (stdev={diff_stats['stdev']:.2f}) — difficulty head will underfit")
    if len(all_docs) < 3000:
        issues.append(f"WARN: Only {len(all_docs)} samples — minimum 3000 recommended for 5-class routing")
    
    # Cookie-cutter label detection across ALL docs
    global_sigs = Counter()
    for doc in all_docs:
        labels = doc.get("labels", {})
        if labels and isinstance(labels, dict):
            sig = tuple(round(labels.get(b, 0), 2) for b in BANDS)
            global_sigs[sig] += 1
    
    top_sig_count = global_sigs.most_common(1)[0][1] if global_sigs else 0
    top_sig_pct = top_sig_count / max(len(all_docs), 1) * 100
    if top_sig_pct > 20:
        issues.append(f"FATAL: Single label signature covers {top_sig_pct:.1f}% of all data — labels are NOT diverse enough")
    elif top_sig_pct > 10:
        issues.append(f"WARN: Top label signature covers {top_sig_pct:.1f}% of data — moderate label diversity concern")
    
    top_sig = global_sigs.most_common(1)[0][0] if global_sigs else None
    if top_sig:
        lines.append(f"\n  Most common label signature: {dict(zip(BANDS, top_sig))} x{top_sig_count} ({top_sig_pct:.1f}%)")
    
    if not issues:
        lines.append(f"\n  VERDICT: Data is TRAINING-READY with minor concerns.")
    else:
        for issue in issues:
            lines.append(f"  >> {issue}")
    
    lines.append(sep)
    return "\n".join(lines)


# ============================================================================
# Main
# ============================================================================

def main():
    print("=" * 80)
    print("RESONANCE ENGINE - PEDAGOGICAL DATA QUALITY AUDIT")
    print(f"Analysis timestamp: {__import__('datetime').datetime.now().isoformat()}")
    print("=" * 80)
    
    # Find ALL dataset JSON files
    dataset_files = []
    
    # Processed datasets
    processed_dir = DATASETS_DIR / "data" / "processed"
    if processed_dir.exists():
        for f in processed_dir.glob("*.jsonl"):
            dataset_files.append(f)
            
    # Root-level datasets
    for f in sorted(DATASETS_DIR.glob("*.json")):
        if f.name.startswith("partial_dataset") or f.name == "public_dataset.json" or f.name == "public_dataset_cleaned.json":
            dataset_files.append(f)
    
    # Training directory datasets
    for f in sorted(TRAINING_DIR.glob("*.json")):
        if "dataset" in f.name.lower():
            dataset_files.append(f)
    
    # Deduplicate by resolved path
    seen = set()
    unique_files = []
    for f in dataset_files:
        resolved = f.resolve()
        if resolved not in seen:
            seen.add(resolved)
            unique_files.append(f)
    dataset_files = unique_files
    
    print(f"\nFound {len(dataset_files)} dataset files to analyze:")
    for f in dataset_files:
        size_kb = f.stat().st_size / 1024
        print(f"  - {f.name} ({size_kb:.1f} KB)")
    
    all_reports = []
    all_docs = []
    
    for filepath in dataset_files:
        documents, status = load_dataset(filepath)
        
        if status != "ok":
            report = f"\n{'=' * 80}\nDATASET: {filepath.name}\n{'=' * 80}\n  >> LOAD FAILED: {status}\n{'=' * 80}"
            all_reports.append(report)
            print(report)
            continue
        
        if not documents:
            report = f"\n{'=' * 80}\nDATASET: {filepath.name}\n{'=' * 80}\n  >> EMPTY FILE (0 documents)\n{'=' * 80}"
            all_reports.append(report)
            print(report)
            continue
        
        # Run all analyses
        text_results = analyze_text_quality(documents)
        label_results = analyze_labels(documents)
        diff_results = analyze_difficulty(documents)
        meta_results = analyze_metadata(documents)
        
        report = format_report(
            filepath.name, len(documents),
            text_results, label_results, diff_results, meta_results
        )
        all_reports.append(report)
        print(report)
        
        all_docs.extend(documents)
    
    # Cross-dataset analysis
    if all_docs:
        cross_report = cross_dataset_analysis(all_docs, all_reports)
        print(cross_report)
        all_reports.append(cross_report)
    
    # Save full report
    report_path = TRAINING_DIR / "data_quality_report.txt"
    with open(report_path, 'w', encoding='utf-8') as f:
        f.write("\n".join(all_reports))
    print(f"\n>> Full report saved to: {report_path}")


if __name__ == "__main__":
    main()
