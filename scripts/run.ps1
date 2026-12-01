# Run HeartTrace from source with a visible console (useful for development).
# Usage:
#   .\scripts\run.ps1
#   .\scripts\run.ps1 -Demo
#   .\scripts\run.ps1 -DataDir C:\HeartTraceDemo
param(
    [switch]$Demo,
    [switch]$NoTray,
    [string]$DataDir = ""
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$Python = Join-Path $Root ".venv\Scripts\python.exe"

if (-not (Test-Path $Python)) {
    Write-Host "Virtual environment not found. Running setup first ..." -ForegroundColor Yellow
    & (Join-Path $PSScriptRoot "setup.ps1")
    if ($LASTEXITCODE -ne 0) { exit 1 }
}

$Arguments = @("main.py")
if ($Demo) { $Arguments += "--demo" }
if ($NoTray) { $Arguments += "--no-tray" }
if ($DataDir -ne "") { $Arguments += @("--data-dir", $DataDir) }

& $Python @Arguments
exit $LASTEXITCODE
