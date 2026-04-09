
import sys
try:
    import fastapi
    import gunicorn
    print("FastAPI is installed!")
    print("Gunicorn is installed!")

except ImportError as e:
    print(f"Error: {e}")
    sys.exit(1)
def health_check():
    return {"status": "ok"}


if __name__ == "__main__":
    health_check()
