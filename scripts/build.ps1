# Build the portable Windows package, release ZIP, and per-user EXE installer.
# Usage:
#   .\scripts\build.ps1
#   .\scripts\build.ps1 -SkipTests
#   .\scripts\build.ps1 -SkipTests -SkipInstaller
param(
    [switch]$SkipTests,
    [switch]$SkipInstaller
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$Python = Join-Path $Root ".venv\Scripts\python.exe"
$Version = (Get-Content (Join-Path $Root "VERSION") -Raw).Trim()

if (-not (Test-Path $Python)) {
    Write-Host "Virtual environment not found. Running dev setup first ..." -ForegroundColor Yellow
    & (Join-Path $PSScriptRoot "setup.ps1") -Dev
    if ($LASTEXITCODE -ne 0) { exit 1 }
}

& $Python -c "import PyInstaller" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "PyInstaller is missing. Installing development requirements ..."
    & $Python -m pip install -r requirements-dev.txt
    if ($LASTEXITCODE -ne 0) { exit 1 }
}

if (-not $SkipTests) {
    Write-Host "Running automated tests ..."
    & $Python -m pytest -q
    if ($LASTEXITCODE -ne 0) {
        Write-Error "Tests failed; build aborted."
        exit 1
    }
}

Write-Host "Cleaning build directories ..."
$BuildDir = Join-Path $Root "build"
$DistDir = Join-Path $Root "dist"
$ReleaseDir = Join-Path $Root "release"
foreach ($Dir in @($BuildDir, $DistDir)) {
    if (Test-Path $Dir) { Remove-Item -Recurse -Force $Dir }
}
if (-not (Test-Path $ReleaseDir)) { New-Item -ItemType Directory -Path $ReleaseDir | Out-Null }

Write-Host "Building with PyInstaller ..."
& $Python -m PyInstaller (Join-Path $Root "packaging\hearttrace.spec") --noconfirm --clean
if ($LASTEXITCODE -ne 0) {
    Write-Error "PyInstaller build failed."
    exit 1
}

$PackageDir = Join-Path $DistDir "HeartTrace"
if (-not (Test-Path (Join-Path $PackageDir "HeartTrace.exe"))) {
    Write-Error "Expected executable was not produced."
    exit 1
}

Write-Host "Adding documentation to the package ..."
Copy-Item (Join-Path $Root "README.md") $PackageDir -Force
Copy-Item (Join-Path $Root "CHANGELOG.md") $PackageDir -Force
Copy-Item (Join-Path $Root "LICENSE") $PackageDir -Force
Copy-Item (Join-Path $Root "VERSION") $PackageDir -Force
Copy-Item (Join-Path $Root "docs") (Join-Path $PackageDir "docs") -Recurse -Force
Copy-Item (Join-Path $Root "assets") (Join-Path $PackageDir "assets") -Recurse -Force

$ZipPath = Join-Path $ReleaseDir "HeartTrace-v$Version-win64.zip"
if (Test-Path $ZipPath) { Remove-Item -Force $ZipPath }
Write-Host "Creating release ZIP ..."
Compress-Archive -Path $PackageDir -DestinationPath $ZipPath -CompressionLevel Optimal
$Hash = (Get-FileHash -Path $ZipPath -Algorithm SHA256).Hash
$HashFile = Join-Path $ReleaseDir "SHA256SUMS.txt"
"$Hash  $(Split-Path -Leaf $ZipPath)" | Set-Content -Path $HashFile -Encoding ascii

Write-Host ""
Write-Host "Build complete." -ForegroundColor Green
Write-Host "Portable folder: $PackageDir"
Write-Host "Release ZIP:     $ZipPath"
Write-Host "SHA-256:         $Hash"
Write-Host "Checksum file:   $HashFile"

if (-not $SkipInstaller) {
    $InstallerScript = Join-Path $PSScriptRoot "build_installer.ps1"
    if (-not (Test-Path $InstallerScript)) {
        Write-Error "Installer build script missing: $InstallerScript"
        exit 1
    }
    Write-Host ""
    & $InstallerScript -Version $Version
    if ($LASTEXITCODE -ne 0) {
        Write-Error "Installer build failed with exit code $LASTEXITCODE."
        exit $LASTEXITCODE
    }
}
