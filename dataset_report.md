# Dataset Profile Report
**Source:** `educational_dataset_calibrated.parquet`
**Profiled:** 2026-03-06T09:51:39.190930
**Fingerprint:** `40d3f38c04cb507b`

## Summary
- **Total Documents:** 1,024
- **Valid Documents:** 1,023 (99.9%)
- **Invalid Documents:** 1
- **Number of Classes:** 4
- **Class Balance Ratio:** 4.28:1

## Label Distribution
| Label | Count | Percentage | Avg Confidence |
|-------|-------|------------|----------------|
| procedural | 479 | 46.8% | 0.295 |
| fundamental | 251 | 24.5% | 0.322 |
| analytical | 181 | 17.7% | 0.304 |
| creative | 112 | 10.9% | 0.334 |

## Content Statistics
- **Average Text Length:** 4954 chars
- **Median Text Length:** 3121 chars
- **Average Labels per Doc:** 5.00

## Quality Metrics
- **Empty/Short Text:** 0 (0.00%)
- **Duplicates:** 0 (0.00%)
- **Low Confidence Labels:** 964 (94.14%)
- **Issues per 1000 docs:** 941.4

## Anomalies Detected
🔵 **[INFO]** low_confidence_labels: 94.1% documents have uncertain labels
   Recommendation: Consider human review of low-confidence labels
