
import sys
try:
    import fastapi
    import uvicorn
    print("FastAPI is installed!")
except ImportError as e:
    print(f"Error: {e}")
    sys.exit(1)
