# Resonance Engine - Local Run & Docker Deployment

This repository contains the Resonance Engine system for educational content analysis.

## Local setup (recommended)

1. Create a Python virtual environment and activate it:

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install --upgrade pip
   .\.venv\Scripts\python.exe -m pip install -r resoencoder/requirements.txt
   ```

2. Run the test suite (fast mode skips integration tests):

   ```powershell
   .\.venv\Scripts\python.exe resoencoder/tests/run_all_tests.py --fast
   ```

3. Run the demo:
   ```powershell
   .\.venv\Scripts\python.exe resoencoder/demo/run_demo.py
   ```

---

## Docker - Build & Run

1. Build the Docker image from project root:

   ```powershell
   docker build -t resoengine:latest .
   ```

2. Run the tests inside the container:

   - Full test suite (includes integration tests):

     ```powershell
     docker run --rm resoengine:latest python resoencoder/tests/run_all_tests.py
     ```

   - Fast mode (skip integration tests):
     ```powershell
     docker run --rm resoengine:latest python resoencoder/tests/run_all_tests.py --fast
     ```

3. Run the demo interactively:

   ```powershell
   docker run --rm resoengine:latest python resoencoder/demo/run_demo.py
   ```

4. Run the web server (auto-choose host port):

   The container listens on port 8000 internally. If you want Docker to automatically choose an available host port, use `-P` and the helper scripts in `scripts/`:

   ```powershell
   # Use -P to publish container ports to random host ports
   docker run --rm -d -P -e APP_MODE=server resoengine:latest

   # Alternatively use the helper script that prints the mapping (PowerShell)
   .\scripts\docker-run-autoport.ps1
   ```

---

## Notes

- The project is designed to run without GPU (uses numpy fallback for embeddings).
- If you'd like to enable heavy models (sentence-transformers + torch), you can add packages to `requirements.txt` and adapt the Dockerfile and runtime accordingly.

---

If you'd like, I can also push the Docker image to a registry or create a GitHub Actions workflow to run tests on push. Let me know your preferred next step!
