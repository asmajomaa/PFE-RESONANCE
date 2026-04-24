"""Deep forensic analysis of the training data, model, and loss function."""
import pandas as pd
import numpy as np

df = pd.read_parquet('educational_dataset_labeled.parquet')

print("=" * 70)
print("FORENSIC ANALYSIS: WHY IS ACCURACY STUCK AT 23%?")
print("=" * 70)

print("\n--- 1. DATASET SHAPE ---")
print(f"Rows: {df.shape[0]}, Columns: {df.shape[1]}")
print(f"Columns: {list(df.columns)}")

label_cols = ['fundamental', 'procedural', 'analytical', 'applicative', 'creative']

print("\n--- 2. LABEL STATISTICS ---")
for col in label_cols:
    if col in df.columns:
        vals = df[col]
        print(f"  {col:15s}: mean={vals.mean():.6f}  std={vals.std():.6f}  min={vals.min():.6f}  max={vals.max():.6f}")

print("\n--- 3. FIRST 10 LABEL VECTORS ---")
if all(c in df.columns for c in label_cols):
    subset = df[label_cols].head(10)
    for i, row in subset.iterrows():
        vals = row.values
        winner = label_cols[np.argmax(vals)]
        contrast = vals.max() - vals.min()
        print(f"  Row {i}: [{', '.join(f'{v:.4f}' for v in vals)}] -> {winner} (contrast={contrast:.4f})")

print("\n--- 4. LABEL ENTROPY (HOW FLAT ARE THE LABELS?) ---")
labels = df[label_cols].values
# Clip to avoid log(0)
labels_clipped = np.clip(labels, 1e-10, 1.0)
entropy = -np.sum(labels_clipped * np.log(labels_clipped), axis=1)
max_entropy = np.log(5)  # max entropy for 5 uniform classes
print(f"  Mean entropy:       {entropy.mean():.4f}")
print(f"  Max possible:       {max_entropy:.4f}")
print(f"  Normalized (1=flat): {entropy.mean() / max_entropy:.4f}")
print(f"  Entropy std:        {entropy.std():.6f}")

print("\n--- 5. ARGMAX CLASS DISTRIBUTION ---")
argmax_labels = np.argmax(labels, axis=1)
for i, k in enumerate(label_cols):
    count = int((argmax_labels == i).sum())
    print(f"  {k:15s}: {count:6d} ({count/len(argmax_labels)*100:.1f}%)")

print("\n--- 6. MAX PROBABILITY (CONFIDENCE) ---")
max_probs = labels.max(axis=1)
print(f"  Mean max-prob: {max_probs.mean():.6f}")
print(f"  Std max-prob:  {max_probs.std():.6f}")
print(f"  Min max-prob:  {max_probs.min():.6f}")
print(f"  Max max-prob:  {max_probs.max():.6f}")
# What fraction of samples have max_prob > 0.5 (clear winner)?
clear_count = int((max_probs > 0.5).sum())
print(f"  Samples with max_prob > 0.5: {clear_count} ({clear_count/len(max_probs)*100:.1f}%)")
clear_count2 = int((max_probs > 0.3).sum())
print(f"  Samples with max_prob > 0.3: {clear_count2} ({clear_count2/len(max_probs)*100:.1f}%)")

print("\n--- 7. CONTRAST (max - min per sample) ---")
contrast = labels.max(axis=1) - labels.min(axis=1)
print(f"  Mean contrast: {contrast.mean():.6f}")
print(f"  Max contrast:  {contrast.max():.6f}")
print(f"  Min contrast:  {contrast.min():.6f}")

print("\n--- 8. DIFFICULTY DISTRIBUTION ---")
diff = df['difficulty']
print(f"  Mean:   {diff.mean():.4f}")
print(f"  Std:    {diff.std():.4f}")
print(f"  Min:    {diff.min():.4f}")
print(f"  Max:    {diff.max():.4f}")
print(f"  Median: {diff.median():.4f}")
# Histogram buckets
for lo, hi in [(1,3), (3,5), (5,7), (7,10)]:
    ct = int(((diff >= lo) & (diff < hi)).sum())
    print(f"  [{lo}-{hi}): {ct} ({ct/len(diff)*100:.1f}%)")

print("\n--- 9. TEXT LENGTH DISTRIBUTION ---")
text_col = 'text_prompt' if 'text_prompt' in df.columns else 'text'
lengths = df[text_col].str.len()
print(f"  Mean length: {lengths.mean():.0f} chars")
print(f"  Std:         {lengths.std():.0f}")
print(f"  Min:         {lengths.min()}")
print(f"  Max:         {lengths.max()}")
print(f"  Median:      {lengths.median():.0f}")

print("\n--- 10. SAMPLE TEXTS BY ARGMAX CLASS ---")
for i, k in enumerate(label_cols):
    mask = argmax_labels == i
    if mask.sum() > 0:
        idx = np.where(mask)[0][0]
        text = df.iloc[idx][text_col][:120]
        print(f"  {k}: \"{text}...\"")
        print(f"    Labels: {dict(zip(label_cols, labels[idx].round(4)))}")

print("\n" + "=" * 70)
print("DIAGNOSIS COMPLETE")
print("=" * 70)
