# Resonance Engine Orchestration Script
# This script starts both the Python Backend and the Next.js Frontend

Write-Host "--- Starting Resonance Engine & GUI ---" -ForegroundColor Cyan

# 1. Start Backend (FastAPI)
Write-Host "[1/2] Launching Python Backend (FastAPI)..." -ForegroundColor Green
Start-Process powershell -ArgumentList "-NoExit -Command cd server; python -m uvicorn main:app --reload --port 8000" -WindowStyle Normal

# 2. Start Frontend (Next.js)
Write-Host "[2/2] Launching Next.js Frontend..." -ForegroundColor Green
Start-Process powershell -ArgumentList "-NoExit -Command cd web; npm run dev" -WindowStyle Normal

Write-Host "Done! Services are spinning up." -ForegroundColor Cyan
Write-Host "Backend: http://localhost:8000"
Write-Host "Frontend: http://localhost:3000"
Write-Host "Login as 'student@resonance.ai' or 'teacher@resonance.ai' (password: resonance)" -ForegroundColor Yellow
