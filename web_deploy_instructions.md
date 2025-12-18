# Deploying the Resonance Engine Web App & Container

This document walks through building the image, pushing to DockerHub and ACR, and running the container in the cloud.

## DockerHub: Build and Push

1. Build locally and test run the server:

```powershell
# Build
docker build -t yourusername/resoengine:latest .

# Run tests inside the container (fast)
docker run --rm yourusername/resoengine:latest python resoencoder/tests/run_all_tests.py --fast

# Run server
docker run --rm -p 8000:8000 -e APP_MODE=server yourusername/resoengine:latest
```

2. Push to DockerHub

```powershell
# Tag is created during the build. Push to DockerHub
docker push yourusername/resoengine:latest
```

## Azure Container Registry (ACR)

1. Build and push to ACR:

```powershell
az login
az acr login --name <YourACRName>
# Create a tag for your image pointing to ACR
docker tag yourusername/resoengine:latest <your-acr-login-server>/resoengine:latest
# Push
docker push <your-acr-login-server>/resoengine:latest
```

2. Run on Azure Container Instances (quick test)

```powershell
az container create --resource-group <RG> --name resoengine --image <your-acr-login-server>/resoengine:latest --cpu 1 --memory 1 --dns-name-label resoengine-${RANDOM} --ports 8000
# Get public IP
az container show --resource-group <RG> --name resoengine --query ipAddress.fqdn
```

Tip: If you're running locally and want Docker to automatically pick an available host port for the container's port 8000, use the helper scripts in `scripts/`:

```powershell
.\scripts\docker-run-autoport.ps1 -Image <yourimage> -ContainerName resoengine_auto
```

That script runs the container with `-P` and prints the host port mapped to container port 8000.

## Azure App Service for Containers (Production Web App)

1. Push to ACR and configure App Service to pull the image from ACR.
2. Use Azure Portal or `az webapp create --resource-group <RG> --plan <plan> --name <appname> --deployment-container-image-name <acr-login>/resoengine:latest`.

## Using GitHub Actions (CI/CD)

- The repo includes `.github/workflows/docker-publish.yml` which builds and pushes to DockerHub and ACR upon pushes to `main` provided the following secrets are set:
  - `DOCKERHUB_USERNAME`
  - `DOCKERHUB_TOKEN` (DockerHub API Token)
  - `AZURE_CREDENTIALS` (for ACR)
  - `ACR_LOGIN_SERVER` (e.g. myregistry.azurecr.io)

## Sample curl commands

```bash
# Ingest a material
curl -X POST \
  http://<host>:8000/ingest \
  -H 'Content-Type: application/json' \
  -d '{"text":"Example text about graphs","content_type":"chapter","metadata":{"title":"Graphs"}}'

# Query
curl -X GET "http://<host>:8000/query?q=shortest+path+in+graphs&top_k=3&threshold=0.3"

# Summary
curl -X GET "http://<host>:8000/summary/1?num=3"

# Status
curl -X GET "http://<host>:8000/status"
```
