# Rebuilds the demo state from scratch (stop the API window first: it holds the database open).
# Run from the repo root:  powershell -ExecutionPolicy Bypass -File backend/scripts/reset_demo.ps1 [-Minutes 5]
param([double]$Minutes = 5)
$backend = Resolve-Path (Join-Path $PSScriptRoot "..")
Push-Location $backend
$sw = [Diagnostics.Stopwatch]::StartNew()
& venv/Scripts/python.exe -m scripts.demo_setup --yes --minutes $Minutes
$sw.Stop()
Write-Host ("Demo reset took {0:N1} s" -f $sw.Elapsed.TotalSeconds)
Pop-Location
