$ErrorActionPreference = "SilentlyContinue"
$RepoRoot = Split-Path -Parent $PSScriptRoot
$PidFile = Join-Path $RepoRoot "data\processed\brain\pids.json"

if (-not (Test-Path $PidFile)) {
    Write-Host "No running Brain PID file found at $PidFile"
    exit 0
}

$info = Get-Content $PidFile -Raw | ConvertFrom-Json
foreach ($name in @("backend_pid", "frontend_pid")) {
    $pidVal = $info.$name
    if ($pidVal) {
        Stop-Process -Id $pidVal -Force -ErrorAction SilentlyContinue
        Write-Host "Stopped $name ($pidVal)"
    }
}
Remove-Item $PidFile -Force -ErrorAction SilentlyContinue
Write-Host "Brain stopped."
