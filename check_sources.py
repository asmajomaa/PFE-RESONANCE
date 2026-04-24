import pandas as pd, json

df = pd.read_parquet('educational_dataset_labeled.parquet')

# Check science_qa rows - they have grade, subject, skill, category
sq = df[df['id'].str.startswith('science_qa')]
print('=== SCIENCE_QA: Sample Metadata ===')
print(f'  Count: {len(sq)}')
meta = json.loads(sq.iloc[0]['metadata'])
print(f'  Fields: {meta.get("original_fields", [])}')

# Check fineweb_edu
fw = df[df['id'].str.startswith('fineweb_edu')]
print(f'\n=== FINEWEB_EDU: {len(fw)} samples ===')
meta = json.loads(fw.iloc[0]['metadata'])
print(f'  Fields: {meta.get("original_fields", [])}')

# Check orca_math
om = df[df['id'].str.startswith('orca_math')]
print(f'\n=== ORCA_MATH: {len(om)} samples ===')
meta = json.loads(om.iloc[0]['metadata'])
print(f'  Fields: {meta.get("original_fields", [])}')

# Show actual text samples by source
print('\n=== SAMPLE TEXTS BY SOURCE ===')
for src in ['science_qa', 'fineweb_edu', 'orca_math']:
    subset = df[df['id'].str.startswith(src)]
    if len(subset) > 0:
        txt = subset.iloc[0]['text_prompt'][:200]
        resp = subset.iloc[0]['text_response']
        resp_preview = str(resp)[:200] if resp else 'None'
        print(f'\n--- {src} ({len(subset)} samples) ---')
        print(f'  PROMPT: "{txt}..."')
        print(f'  RESPONSE: "{resp_preview}..."')

# KEY QUESTION: What would naturally classify these?
print('\n=== NATURAL CLASSIFICATION BY SOURCE ===')
print('science_qa (1712): Question-answer pairs about science -> mostly ANALYTICAL/FUNDAMENTAL')
print('orca_math (9859): Math word problems -> mostly PROCEDURAL')
print('fineweb_edu (15000): Web educational articles -> MIXED, depends on content')
