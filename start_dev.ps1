# start_dev.ps1
# ==============================================================================
# One-command local dev launcher for the Resonance Engine.
# Starts: Redis (Docker), FastAPI backend, Celery worker, and Vite frontend.
#
# Usage:
#   .\start_dev.ps1              # start everything
#   .\start_dev.ps1 -NoRedis     # skip Redis if already running
#   .\start_dev.ps1 -NoFrontend  # skip frontend
# ==============================================================================

param(
    [switch]$NoRedis     = $false,
    [switch]$NoFrontend  = $false,
    [switch]$NoNeo4j     = $false
)

$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Definition
$Resoencoder = $Root

# -- Helper --
function Write-Step($msg) { Write-Host "`n* $msg" -ForegroundColor Cyan }
function Write-Ok($msg)   { Write-Host "   [OK] $msg" -ForegroundColor Green }
function Write-Warn($msg) { Write-Host "   [WARN] $msg" -ForegroundColor Yellow }

# -- 1. Load .env into current session --
Write-Step "Loading .env"
$envFile = Join-Path $Resoencoder ".env"
if (Test-Path $envFile) {
    Get-Content $envFile | Where-Object { $_ -match "^[^#].*=.*" } | ForEach-Object {
        $parts = $_ -split "=", 2
        [System.Environment]::SetEnvironmentVariable($parts[0].Trim(), $parts[1].Trim(), "Process")
    }
    Write-Ok ".env loaded"
} else {
    Write-Warn ".env not found at $envFile - using existing environment"
}

# -- 2. Redis via Docker --
if (-not $NoRedis) {
    Write-Step "Starting Redis (Docker)"
    $running = docker ps --filter "name=resonance-redis" --format "{{.Names}}" 2>$null
    if ($running) {
        Write-Ok "Redis already running"
    } else {
        docker run -d --name resonance-redis -p 6379:6379 redis:7-alpine | Out-Null
        Start-Sleep -Seconds 2
        Write-Ok "Redis started on :6379"
    }
}

# -- 3. Neo4j via Docker --
if (-not $NoNeo4j) {
    Write-Step "Starting Neo4j (Docker)"
    $running = docker ps --filter "name=resonance-neo4j" --format "{{.Names}}" 2>$null
    if ($running) {
        Write-Ok "Neo4j already running"
    } else {
        docker run -d --name resonance-neo4j -p 7474:7474 -p 7687:7687 -e NEO4J_AUTH=neo4j/password neo4j:5.18-community | Out-Null
        Start-Sleep -Seconds 5
        Write-Ok "Neo4j started on :7687 (browser: http://localhost:7474)"
    }
}

# -- 4. Activate venv --
Write-Step "Activating Python venv"
$venvActivate = Join-Path $Resoencoder ".venv\Scripts\Activate.ps1"
if (-not (Test-Path $venvActivate)) {
    $venvActivate = Join-Path $Resoencoder "venv\Scripts\Activate.ps1"
}
if (Test-Path $venvActivate) {
    . $venvActivate
    Write-Ok "venv activated"
} else {
    Write-Warn "No venv found - using system Python"
}

# -- 5. FastAPI backend --
Write-Step "Starting FastAPI backend (port 8000)"
$backendJob = Start-Job -ScriptBlock {
    param($dir)
    Set-Location $dir
    & python -m uvicorn resoencoder.server.main:app --reload --host 0.0.0.0 --port 8000
} -ArgumentList $Resoencoder

Write-Ok "FastAPI starting... (job $($backendJob.Id))"
Start-Sleep -Seconds 3

# -- 6. Celery worker --
Write-Step "Starting Celery worker"
$celeryJob = Start-Job -ScriptBlock {
    param($dir)
    Set-Location $dir
    & python -m celery -A resoencoder.celery_app worker --loglevel=info --concurrency=2 --pool=solo
} -ArgumentList $Resoencoder

Write-Ok "Celery worker starting... (job $($celeryJob.Id))"

# -- 7. Frontend --
if (-not $NoFrontend) {
    Write-Step "Starting Vite frontend (port 5173)"
    $frontendDir = Join-Path $Resoencoder "frontend"
    $frontendJob = Start-Job -ScriptBlock {
        param($dir)
        Set-Location $dir
        & npm run dev
    } -ArgumentList $frontendDir
    Write-Ok "Vite starting... (job $($frontendJob.Id))"
}

# -- 8. Status summary --
Write-Host ""
Write-Host "=======================================================" -ForegroundColor Magenta
Write-Host "  Resonance Engine - Local Dev Stack Running" -ForegroundColor Magenta
Write-Host "=======================================================" -ForegroundColor Magenta
Write-Host "  API:      http://localhost:8000"
Write-Host "  API docs: http://localhost:8000/docs"
Write-Host "  Frontend: http://localhost:5173"
Write-Host "  Neo4j UI: http://localhost:7474"
Write-Host ""
Write-Host "  Jobs:" -ForegroundColor Gray
Get-Job | Format-Table Id, Name, State -AutoSize
Write-Host ""
Write-Host "  To stop all: Get-Job | Stop-Job; Get-Job | Remove-Job" -ForegroundColor Yellow
Write-Host "  To view logs: Receive-Job -Id [id] -Keep" -ForegroundColor Yellow
Write-Host "=======================================================" -ForegroundColor Magenta

# -- 9. Block and stream logs until Ctrl+C --
Write-Host "`nStreaming backend logs (Ctrl+C to stop all):`n" -ForegroundColor Cyan
try {
    while ($true) {
        $logs = Receive-Job -Job $backendJob -Keep 2>$null
        if ($logs) { $logs | Select-Object -Last 10 | ForEach-Object { Write-Host $_ } }
        Start-Sleep -Seconds 2
    }
} finally {
    Write-Host "`nStopping all jobs..." -ForegroundColor Red
    Get-Job | Stop-Job
    Get-Job | Remove-Job
    docker stop resonance-redis 2>$null | Out-Null
    Write-Host "Done." -ForegroundColor Green
}
