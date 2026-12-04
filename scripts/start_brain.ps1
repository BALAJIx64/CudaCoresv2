param(
    [ValidateSet("sumo", "remote", "test", "mock")]
    [string]$Mode = "sumo",
    [int]$BackendPort = 8000,
    [int]$FrontendPort = 5173,
    [switch]$NoFrontend
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot

$Python = Join-Path $RepoRoot ".venv\python311-env\Scripts\python.exe"
if (-not (Test-Path $Python)) {
    Write-Error "Missing Python environment at $Python"
    exit 1
}

$Weights = Join-Path $RepoRoot "models\perception\yolo11n.pt"
if (-not (Test-Path $Weights)) {
    Write-Error "Missing perception model weights at $Weights"
    exit 1
}

Write-Host "[1/4] Verifying Python dependencies and CUDA..." -ForegroundColor Cyan
$checkScript = @'
import importlib, sys, torch
for mod in ('fastapi', 'uvicorn', 'ultralytics', 'traci', 'cv2', 'pydantic'):
    importlib.import_module(mod)
if not torch.cuda.is_available():
    print('CUDA_UNAVAILABLE', file=sys.stderr)
    sys.exit(2)
print('CUDA OK:', torch.cuda.get_device_name(0))
'@
$checkScript | & $Python -
if ($LASTEXITCODE -ne 0) {
    Write-Error "Dependency or CUDA check failed. Verify .venv\python311-env and NVIDIA CUDA drivers."
    exit $LASTEXITCODE
}

Write-Host "[2/4] Verifying simulator mode '$Mode'..." -ForegroundColor Cyan
if ($Mode -eq "sumo") {
    & $Python -c "from backend.core.sumo_adapter import SumoAdapter; print('SUMO OK:', SumoAdapter().probe())"
    if ($LASTEXITCODE -ne 0) {
        Write-Host ""
        Write-Host "ACTION REQUIRED: Local SUMO execution failed (often WinError 4551 Application Control)." -ForegroundColor Yellow
        Write-Host "Options:" -ForegroundColor Yellow
        Write-Host "  1. Install signed official Eclipse SUMO or allowlist sumo.exe and netconvert.exe." -ForegroundColor Yellow
        Write-Host "  2. Run SUMO on another authorized machine and use: -Mode remote (with BRAIN_SSH_HOST or BRAIN_SUMO_URL)." -ForegroundColor Yellow
        Write-Host "  3. For explicit development testing without SUMO: -Mode test" -ForegroundColor Yellow
        exit 1
    }
} elseif ($Mode -eq "remote") {
    & $Python -c "from backend.core.remote_sumo import RemoteSumo; r = RemoteSumo(); print('REMOTE SUMO OK:', r.probe()); r.close()"
    if ($LASTEXITCODE -ne 0) {
        Write-Error "Remote SUMO probe failed. Set BRAIN_SSH_HOST or BRAIN_SUMO_URL and ensure the worker is running."
        exit 1
    }
} else {
    Write-Host "Explicit development mode selected: $Mode (not an actual SUMO run)." -ForegroundColor Yellow
}

$PidDir = Join-Path $RepoRoot "data\processed\brain"
New-Item -ItemType Directory -Force -Path $PidDir | Out-Null
$PidFile = Join-Path $PidDir "pids.json"

Write-Host "[3/4] Starting Brain backend on http://127.0.0.1:$BackendPort ..." -ForegroundColor Cyan
$env:TRAFFICGRID_SIMULATOR = $Mode
$backendProc = Start-Process -FilePath $Python `
    -ArgumentList "-m", "uvicorn", "backend.main:app", "--host", "127.0.0.1", "--port", "$BackendPort" `
    -WorkingDirectory $RepoRoot `
    -PassThru

$frontendPid = $null
if (-not $NoFrontend) {
    $FrontendDir = Join-Path $RepoRoot "frontend"
    if (-not (Test-Path (Join-Path $FrontendDir "node_modules"))) {
        Write-Error "Frontend node_modules missing in $FrontendDir. Run 'npm install' in frontend/ first."
        Stop-Process -Id $backendProc.Id -Force -ErrorAction SilentlyContinue
        exit 1
    }
    Write-Host "[4/4] Starting Brain frontend on http://localhost:$FrontendPort ..." -ForegroundColor Cyan
    $frontendProc = Start-Process -FilePath "npm.cmd" `
        -ArgumentList "run", "dev", "--", "--port", "$FrontendPort" `
        -WorkingDirectory $FrontendDir `
        -PassThru
    $frontendPid = $frontendProc.Id
}

@{
    backend_pid  = $backendProc.Id
    frontend_pid = $frontendPid
    mode         = $Mode
    backend_url  = "http://127.0.0.1:$BackendPort"
    frontend_url = if ($NoFrontend) { $null } else { "http://localhost:$FrontendPort" }
} | ConvertTo-Json | Set-Content -Path $PidFile -Encoding UTF8

Write-Host ""
Write-Host "Brain is starting:" -ForegroundColor Green
Write-Host "  Backend API : http://127.0.0.1:$BackendPort"
Write-Host "  API Docs    : http://127.0.0.1:$BackendPort/docs"
Write-Host "  Readiness   : http://127.0.0.1:$BackendPort/api/readiness"
if (-not $NoFrontend) {
    Write-Host "  Frontend UI : http://localhost:$FrontendPort"
}
Write-Host "  Stop script : .\scripts\stop_brain.ps1"
