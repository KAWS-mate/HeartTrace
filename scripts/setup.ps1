# HeartTrace local development environment setup.
# Usage:
#   powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
#   powershell -ExecutionPolicy Bypass -File scripts\setup.ps1 -Dev
param(
    [string]$PythonExe = "python",
    [switch]$Dev
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

Write-Host ""
Write-Host "HeartTrace environment setup" -ForegroundColor Cyan
Write-Host "Project: $Root"
Write-Host ""

try {
    $VersionOutput = & $PythonExe -c "import sys; print('.'.join(map(str, sys.version_info[:3])))" 2>&1
} catch {
    Write-Error "Python was not found. Install Python 3.12 x64 and enable 'Add python.exe to PATH'."
    exit 1
}
if ($LASTEXITCODE -ne 0) {
    Write-Error "Python could not be started. Install Python 3.12 x64 and enable 'Add python.exe to PATH'."
    exit 1
}
Write-Host "Using Python $VersionOutput"

$VersionOk = & $PythonExe -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)"
if ($LASTEXITCODE -ne 0) {
    Write-Error "Python 3.10 or newer is required."
    exit 1
}

$VenvPython = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $VenvPython)) {
    Write-Host "Creating virtual environment .venv ..."
    & $PythonExe -m venv .venv
    if ($LASTEXITCODE -ne 0) { exit 1 }
} else {
    Write-Host "Virtual environment already exists."
}

Write-Host "Installing dependencies ..."
& $VenvPython -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { exit 1 }

$Requirements = if ($Dev) { "requirements-dev.txt" } else { "requirements.txt" }
& $VenvPython -m pip install -r $Requirements
if ($LASTEXITCODE -ne 0) { exit 1 }

Write-Host "Verifying imports ..."
& $VenvPython -c "from importlib.metadata import version; import PySide6, bleak; print('PySide6', version('PySide6'), '| bleak', version('bleak'))"
if ($LASTEXITCODE -ne 0) { exit 1 }

Write-Host ""
Write-Host "Setup complete." -ForegroundColor Green
Write-Host "Run the app:   .\scripts\run.ps1"
Write-Host "Demo mode:     .\scripts\run.ps1 -Demo"
if ($Dev) {
    Write-Host "Run tests:     .\.venv\Scripts\python.exe -m pytest"
}
