
# Use lightweight Python image
FROM python:3.10-slim

WORKDIR /app

# Install system build dependencies (often needed for NumPy/Pandas)
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

# Install Python Dependencies
# 1. Server deps
COPY server/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 2. Engine core deps (Explicitly adding torch cpu for smaller image size if no gpu)
# Note: For production GPU usage, use pytorch/pytorch base image instead.
RUN pip install --no-cache-dir \
    torch \
    sentence-transformers \
    networkx \
    numpy \
    scikit-learn

# Copy Application Code
COPY resoencoder/ ./resoencoder/
COPY server/ ./server/

# Environment
ENV PYTHONPATH=/app
ENV PORT=8000

EXPOSE 8000

# Start Server using production-grade Gunicorn with Uvicorn worker class
CMD ["gunicorn", "-w", "4", "-k", "uvicorn.workers.UvicornWorker", "resoencoder.server.main:app", "--bind", "0.0.0.0:8000"]
