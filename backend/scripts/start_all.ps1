# Opens three PowerShell windows: backend API (8000), time server (8001) and frontend (5173).
# Run from the repo root:  powershell -ExecutionPolicy Bypass -File backend/scripts/start_all.ps1
$root = Resolve-Path (Join-Path $PSScriptRoot "..\..")
$backend = Join-Path $root "backend"
$frontend = Join-Path $root "frontend"
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$backend'; `$env:GHOST_TRACE_WARMUP='1'; venv/Scripts/python.exe -m uvicorn app.main:app --port 8000"
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$backend'; venv/Scripts/python.exe -m uvicorn timeserver.main:app --port 8001"
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$frontend'; npm run dev"
Write-Host ""
Write-Host "API          http://localhost:8000/docs"
Write-Host "Time server  http://localhost:8001/time/now"
Write-Host "Frontend     http://localhost:5173"
Write-Host "Phones       ngrok http 5173   (open the https link; the camera needs HTTPS)"
