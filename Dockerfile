# Base image
FROM python:3.11-slim

# Metadata
LABEL maintainer="developer@example.com"

# Ensure pip is up-to-date
RUN python -m pip install --upgrade pip setuptools

# Install system deps (if any)
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

# Create app directory
WORKDIR /app

# Copy requirements and install
COPY resoencoder/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

# Copy the source
COPY resoencoder /app/resoencoder

# Copy entrypoint script (used to switch modes and read APP_PORT)
COPY scripts/docker-entrypoint.sh /app/docker-entrypoint.sh
RUN chmod +x /app/docker-entrypoint.sh

# Set environment
ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1

# Default command: run the fast test suite
ENV APP_HOST=0.0.0.0
ENV APP_PORT=8000

# Default can run tests or the web server if APP_MODE=server
ARG APP_MODE=test
ENV APP_PORT=8000
EXPOSE 8000
ENTRYPOINT ["/app/docker-entrypoint.sh"]
CMD ["test"]
