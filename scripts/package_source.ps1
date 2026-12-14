# Create a source/documentation archive and refresh SHA256SUMS.txt.
# Usage:
#   .\scripts\package_source.ps1
#   .\scripts\package_source.ps1 -Version 1.2.0
#
# The archive is built with `git archive HEAD`, so commit changes first.
# It includes only tracked source/docs/scripts; .venv, dist, build and runtime
# data are deliberately excluded.
param(
    [string]$Version = ""
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

if (-not (Test-Path (Join-Path $Root ".git"))) {
    throw "This script requires a Git checkout at $Root."
}

if (-not $Version) {
    $Version = (Get-Content (Join-Path $Root "VERSION") -Raw).Trim()
}

$ReleaseDir = Join-Path $Root "release"
if (-not (Test-Path $ReleaseDir)) {
    New-Item -ItemType Directory -Path $ReleaseDir | Out-Null
}

$SourceZip = Join-Path $ReleaseDir "HeartTrace-v$Version-source.zip"
if (Test-Path $SourceZip) { Remove-Item -Force $SourceZip }

$Dirty = git status --porcelain
if ($Dirty) {
    Write-Warning "Working tree has uncommitted changes; the source archive reflects HEAD only."
}

Write-Host "Creating source archive from HEAD ..."
$Prefix = "HeartTrace-v$Version/"
& git archive --format=zip --prefix=$Prefix --output=$SourceZip HEAD
if ($LASTEXITCODE -ne 0) {
    Write-Error "git archive failed with exit code $LASTEXITCODE."
    exit $LASTEXITCODE
}
if (-not (Test-Path $SourceZip)) {
    throw "Expected source archive was not produced: $SourceZip"
}

# Refresh checksums for every runtime/source artifact currently in release.
$HashFile = Join-Path $ReleaseDir "SHA256SUMS.txt"
$Artifacts = @(
    (Join-Path $ReleaseDir "HeartTrace-v$Version-win64.zip"),
    (Join-Path $ReleaseDir "HeartTrace-Setup-v$Version-win64.exe"),
    $SourceZip
)
$Lines = @()
foreach ($Artifact in $Artifacts) {
    if (Test-Path $Artifact) {
        $Hash = (Get-FileHash -Path $Artifact -Algorithm SHA256).Hash
        $Lines += "$Hash  $(Split-Path -Leaf $Artifact)"
    }
}
$Lines | Set-Content -Path $HashFile -Encoding ascii

$SizeMb = [math]::Round((Get-Item $SourceZip).Length / 1MB, 2)
Write-Host ""
Write-Host "Source archive complete." -ForegroundColor Green
Write-Host "Source ZIP:    $SourceZip ($SizeMb MB)"
Write-Host "Checksum file: $HashFile"
Get-Content $HashFile
