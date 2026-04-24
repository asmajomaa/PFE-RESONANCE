import torch
import torch.nn as nn
import torch.nn.functional as F
import sys
from pathlib import Path
import numpy as np

# Add project root to path
sys.path.append(str(Path(__file__).parent.parent.parent))

from resoencoder.core.frequency_analyzer import EducationalFrequencyAnalyzerV2, FrequencyAnalyzerConfig
from resoencoder.training.train_frequency_analyzer import AdvancedResonanceLoss, TrainingConfig

def dry_run_hor():
    print("[INFO] Starting HOR Dry Run...")
    torch.autograd.set_detect_anomaly(True)
    
    # 1. Model Initialization
    cfg = FrequencyAnalyzerConfig(input_dim=256, num_frequency_bands=64, device="cpu")
    model = EducationalFrequencyAnalyzerV2(cfg)
    model.train()
    print("[SUCCESS] Model Initialized")
    
    # 2. Loss Initialization
    train_cfg = TrainingConfig(data_path="educational_dataset_calibrated.parquet", num_frequency_bands=64)
    criterion = AdvancedResonanceLoss(train_cfg)
    print("[SUCCESS] AdvancedResonanceLoss Initialized")
    
    # 3. Simulated Data
    batch_size = 4
    embeddings = torch.randn(batch_size, 256)
    target_labels = torch.softmax(torch.randn(batch_size, 5), dim=-1)
    true_difficulty = torch.rand(batch_size) * 9.0 + 1.0
    
    # 4. Dual Pass
    out1 = model(embeddings)
    freqs1 = out1['band_distribution']
    diff1 = out1['difficulty']
    
    out2 = model(embeddings)
    freqs2 = out2['band_distribution']
    
    print(f"   Freqs1 shape: {freqs1.shape}")
    print(f"   Band Ranges: {criterion.band_ranges}")
    
    # Debug Aggregated
    band_means = []
    for name, (start, end) in criterion.band_ranges.items():
        slice_data = freqs1[:, start:end]
        m = torch.mean(slice_data, dim=1)
        print(f"   - Band {name}: slice {start}:{end}, mean_nan={torch.isnan(m).any().item()}")
        band_means.append(m)
    
    # 5. Loss Computation
    loss, loss_dict = criterion(
        freqs1, target_labels, diff1, true_difficulty,
        frequencies2=freqs2
    )
    
    print("[SUCCESS] Loss Computation attempt finished")
    for k, v in loss_dict.items():
        print(f"   - {k}: {v}")
    
    if torch.isnan(loss):
        print("[ERROR] Loss is NaN!")
    else:
        loss.backward()
        print("[SUCCESS] Backward Pass successful")

if __name__ == "__main__":
    try:
        dry_run_hor()
    except Exception as e:
        print(f"[ERROR] Dry Run FAILED: {e}")
        import traceback
        traceback.print_exc()
