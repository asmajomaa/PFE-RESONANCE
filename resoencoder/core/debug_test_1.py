
import traceback
from resonance_engin.resoencoder.core.engine import create_resonance_engine

try:
    print("Attempting to create resonance engine...")
    engine = create_resonance_engine(resonance_threshold=0.3, frequency_bands=64)
    print("Engine created successfully!")
except Exception as e:
    print(f"FAILED: {e}")
    traceback.print_exc()
