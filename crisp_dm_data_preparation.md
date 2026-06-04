# CRISP-DM Phase 3: Data Preparation Report

This report documents the **Data Preparation** phase of the CRISP-DM (Cross-Industry Standard Process for Data Mining) methodology for the **Resonance Engine** project. This phase cleans, transforms, structures, and formats raw ingested data from various channels into the final golden dataset (`educational_dataset_calibrated.parquet`) used for model training and calibration.

---

## 1. Introduction & Objectives
Data preparation is the most critical phase to ensure high-fidelity model training. For the Resonance Engine, the objective is to transform raw educational text blocks and layout streams into clean, validated, and annotated vectors. The pipeline enforces strict data quality policies (Pydantic validation, duplicate detection, and feature engineering) to guarantee model convergence.

```mermaid
flowchart LR
    A["Raw Data Files<br/>(txt, pdf, docx, md)"] --> B["1. Select & Filter<br/>(Length / Formats)"]
    B --> C["2. Clean & Normalize<br/>(Whitespace / PII / Dedup)"]
    C --> D["3. Construct Features<br/>(TTR / Readability / Keywords)"]
    D --> E["4. Integrate & Merge<br/>(Unify Sources)"]
    E --> F["5. Format & Split<br/>(Struct Flattening / Train-Test Split)"]
    F --> G["Parquet Output<br/>(Calibration Ready)"]
```

---

## 1.5 Pipeline Evolution Across Configurations

The preparation pipeline did not reach its current form by design — it was rebuilt iteratively in direct response to evaluation failures. Each configuration required a fundamentally different preparation strategy because each revealed that the previous strategy had produced data that could not support a convergent model.

```mermaid
flowchart TD
    subgraph C1["Configuration 1 — Jan 2026"]
        direction LR
        C1A["Raw Web Scrape\n(arXiv, Wikipedia,\nStackExchange)"] --> C1B["Direct Spectral\nFeature Extraction\n(No ML labels)"]
        C1B --> C1F["❌ FAILED\nRandom output\nNo label signal"]
    end

    subgraph C2["Configuration 2 — Jan 2026"]
        direction LR
        C2A["Raw Scrape\n+ fetch_hf_data.py v1"] --> C2B["scrub_dataset.py\n(dedup + normalization)"]
        C2B --> C2C["CognitiveLabelingNet\n+ BloomsTaxonomy.detect()\n(untrained network → baseline fallback)"]
        C2C --> C2F["❌ FAILED\nNear-uniform outputs → acc=1.0\nManifold collapse"]
    end

    subgraph C3["Configuration 3 — Feb 2026"]
        direction LR
        C3A["FineWeb-Edu filter_score≥4.0\n+ Original Sources"] --> C3B["scrub_dataset.py\n+ HuggingFaceAugmenter\nneural_bloom_calibrated labels"]
        C3B --> C3C["5-band soft probability\ndistributions (calibrated)"]
        C3C --> C3F["⚠️ PARTIAL\nKL improved 10.5×\nOutput suppressed\n(sparsity=0.094)"]
    end

    subgraph C4["Configuration 4 — Apr 2026 (Current)"]
        direction LR
        C4A["FineWeb-Edu filter_score≥4.0\n+ All Sources"] --> C4B["scrub_dataset.py\n+ propagate_labels.py\n(cluster-based propagation)"]
        C4B --> C4C["Multi-Objective\nCalibration\n(ordinal + R-drop + KL)"]
        C4C --> C4D["educational_dataset_\ncalibrated.parquet\n✅ PRODUCTION"]
    end

    C1F -->|"Loop back:\nData Understanding\nRebuild labeling"| C2A
    C2F -->|"Loop back:\nData Preparation\nAdd quality corpus"| C3A
    C3F -->|"Loop back:\nModelling + Preparation\nAdd label propagation"| C4A
```

### What changed at each transition and why

**Config 1 → Config 2:** The absence of any label signal made training impossible. The first loop-back to Data Understanding revealed that the labelling infrastructure had not produced a valid supervisory target. The preparation step integrated `fetch_hf_data.py` — a `HuggingFaceAugmenter` that runs `CognitiveLabelingNet` (a residual neural network + attention pooling) blended with `BloomsTaxonomy.detect()` (Bloom's action verb detection across 6 dimensions: remember, understand, apply, analyze, evaluate, create). At this stage the neural network had no saved checkpoint and fell back to the Bloom's heuristic baseline, which produces near-uniform distributions on documents lacking the specific Bloom's action verbs. Label method stored as `neural_bloom_calibrated`.

**Config 2 → Config 3:** Degenerate accuracy (1.000 → 0.162 after correction) and manifold loss reaching 105.7 revealed that the raw corpus contained substantial non-pedagogical content (navigation boilerplate, citation clusters, structural headers) that corrupted the difficulty signal (difficulty MAE = 6.107). The preparation step integrated `filter_score=4.0` in the `HuggingFaceAugmenter` — only FineWeb-Edu documents with an educational quality score ≥ 4.0 were included. `scrub_dataset.py` continued to handle deduplication (BLAKE2B exact hash + MinHash LSH near-duplicate detection) and text normalization. The `CognitiveLabelingNet` now benefited from the cleaner corpus, producing calibrated 5-band soft probability distributions via isotonic regression.

**Config 3 → Config 4:** Despite a 10.5× KL improvement (0.719 → 0.068), output sparsity of 0.094 revealed that the model had learned to suppress all frequency bins rather than learn band-specific representations — a degenerate KL minimization strategy. This was a preparation failure: the quality-filtered corpus had improved text content but had not established separable band representations in the feature space. The preparation step introduced `scripts/labeling/propagate_labels.py` — a **cluster-based** label propagation system. Documents were first grouped into semantic clusters; labeled anchor documents per cluster were loaded from `labeled_anchors.json`; cluster-level label distributions were aggregated (mean/weighted/consensus strategy); and all cluster members received the cluster's propagated label. Outlier documents (Z-score > 3.0 from cluster mean) were flagged. The downstream modelling architecture was simultaneously updated to include ordinal loss and R-drop regularisation to penalise output suppression. The current production dataset is the direct output of this combined preparation and modelling redesign.

---

## 2. Task 1: Select Data
Selection rules determine which raw data points are qualified for inclusion in the final training dataset.

### 2.1 Inclusion & Exclusion Criteria
*   **Format Selection:** Only files with extensions `.txt`, `.pdf`, `.docx`, and `.md` are accepted. Other files are ignored.
*   **Length Constraints:** Documents must have a minimum character length of **100 characters** and a maximum of **10,000 characters** to ensure content chunks are dense but fit context windows.
*   **Confidence Filtering:** For auto-labeled documents, a threshold of `confidence_threshold = 0.7` is enforced. Any document with a label entropy too high (meaning uniform predictions across all bands) is flagged for manual review or excluded.
*   **Completeness:** Records must possess both a valid non-empty `text` block and a non-empty `labels` structure mapping to the 5 cognitive bands.

---

## 3. Task 2: Clean Data
Raw text scraped from web sources or extracted from PDFs contains formatting artifacts, boilerplate code, and potential duplicates.

### 3.1 Text Normalization
*   **Whitespace Cleaning:** Continuous carriage returns, tabs, and duplicate spaces are condensed into single spaces using regular expressions:
    ```python
    text = re.sub(r'\s+', ' ', text).strip()
    ```
*   **Character Filtering:** Non-printable characters and characters outside standard ASCII, latin, and common Cyrillic bounds are filtered out to keep downstream tokenization efficient.
*   **Encoding Enforcement:** Text is explicitly encoded into `utf-8` bytes and decoded back, ignoring invalid bytes to prevent runtime parsing exceptions.

### 3.2 Content Scrubbing
*   **PII Masking:** The `presidio-analyzer` is employed to identify and scrub personal identifiable information (emails, names, IP addresses) before storage.
*   **Boilerplate Removal:** HTML tags, markdown links, and markdown image pointers are stripped.

### 3.3 Deduplication Strategy
*   **Content Hashing:** A deterministic hash is calculated from the first 1,000 characters of the normalized text combined with the source filename:
    ```python
    hash_value = hashlib.sha256(f"{text[:1000]}{source_file}".encode()).hexdigest()[:16]
    ```
*   **Exact Duplicates:** Documents sharing matching hashes are immediately discarded.
*   **Near-Duplicates:** MinHash and LSH (Locality-Sensitive Hashing) are used to detect document similarity. If the Jaccard similarity exceeds **0.90**, the duplicate is pruned.

---

## 4. Task 3: Construct Data
Transforming raw cleaned text into rich feature spaces by deriving new statistical and linguistic variables.

### 4.1 Linguistic Feature Engineering
*   **Vocabulary Richness:** Type-Token Ratio (TTR) is calculated to measure lexical diversity:
    $$\text{TTR} = \frac{\text{Unique Words}}{\text{Total Words}}$$
*   **Sentence Complexity:** Metrics are computed for total character count, total word count, total sentence count, and average sentence length:
    $$\text{Avg Sentence Length} = \frac{\text{Total Words}}{\text{Total Sentences}}$$
*   **Readability Metrics:** Readability scores are estimated to align the text with school/grade levels (difficulty scale [1.0 - 10.0]).

### 4.2 Multi-Label Probability Construction via Neural + Bloom's Blending

Labels are assigned by `fetch_hf_data.py`'s `CognitiveLabelingSystem`, which blends two signals:

**Signal 1 — `CognitiveLabelingNet` (neural):** A residual neural network (input projection → 3 residual blocks → dimension transition layers → `AttentionPooling` → logits head + uncertainty head). Output: 5 logits calibrated via isotonic regression.

**Signal 2 — `BloomsTaxonomy.detect()` (heuristic):** Detects Bloom's action verbs in the document and maps them to the 5 cognitive bands:

| Bloom's Dimension | Action Verbs Detected | Maps To Band |
|:---|:---|:---|
| remember | define, identify, list, recall | fundamental |
| understand | explain, describe, discuss, summarize | fundamental |
| apply | apply, use, implement, execute | procedural / applicative |
| analyze | analyze, compare, contrast, examine | analytical |
| evaluate | evaluate, judge, critique, assess | analytical |
| create | create, design, develop, formulate | creative |

**Final blend formula:**
```
neural_weight = calibration_quality × (1 - model_uncertainty)
label[band] = neural_weight × neural[band] + (1 - neural_weight) × bloom_baseline[band]
```

Predictions with uncertainty above the rejection threshold (default: 0.7) are flagged `label_rejected=True` and excluded from training. The final distribution is normalized to sum to 1.0, and stored with `label_method = 'neural_bloom_calibrated'`.

---

## 5. Task 4: Integrate Data
Merging records from various sources and schemas into a unified representation.

### 5.1 Data Source Merging
Records originating from `fineweb-edu`, `DocLayNet`, `Wikipedia`, `Wikibooks`, and `StackExchange` are parsed into a single, standardized JSON/Apache Arrow schema layout:

```
[FineWeb-Edu HTML]  ──┐
[DocLayNet PDFs]   ──┼─> [prepare_dataset.py] ─> [Unified JSON Schema]
[StackExchange QA] ──┘
```

### 5.2 Schema Standardization
Every integrated record is structured using a strict Pydantic model (`EducationalDocument`) containing:
1.  `id` (unique SHA-256 slice)
2.  `text` (cleaned textual string)
3.  `labels` (probabilities for all 5 bands summing to 1.0)
4.  `difficulty` (float grade scale)
5.  `metadata` (struct mapping size, source, character counts, and timestamps)

---

## 6. Task 5: Format Data
Structuring and compressing the final data for downstream processing.

### 6.1 Struct Flattening (Parquet Storage)
For optimal SQL querying and database storage, nested structs are flattened into independent columns:
*   `labels.procedural` -> `procedural`
*   `labels.fundamental` -> `fundamental`
*   `labels.analytical` -> `analytical`
*   `labels.applicative` -> `applicative`
*   `labels.creative` -> `creative`

### 6.2 TurboQuantizer Compression (Supabase Archival)
To save storage space on relational vector DB tables, 768d embeddings are compressed using a 4-bit product quantization (TurboQuantizer) mapping 3,072 float32 bytes down to **8 bytes** stored as hexadecimal strings.

### 6.3 Train-Test Splitting
The processed dataset is partitioned deterministically using a fixed random seed:
*   **Train Split:** 80% of documents (used to train the cognitive cascade models and fine-tune classifiers).
*   **Test/Validation Split:** 20% of documents (used for out-of-sample evaluation and calibration auditing).
*   **Random Seed:** `42` (ensures reproducible splits).

---

## 7. CRISP-DM Verification Checklist
- [x] Length bounds and file format criteria enforced during file selection.
- [x] Whitespace, punctuation normalization, and printable-ASCII cleaning executed.
- [x] MD5/SHA-256 hashing and MinHash duplicate pruning completed.
- [x] TTR vocabulary richness and sentence complexity features calculated.
- [x] Nested label structs flattened into relational tables.
- [x] Train-Test split generated deterministically.
