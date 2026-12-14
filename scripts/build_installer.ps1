# Build the per-user Windows EXE installer from an existing portable dist.
# Requires Inno Setup 6.7+ (https://jrsoftware.org/isinfo.php).
# Usage:
#   .\scripts\build_installer.ps1
#   .\scripts\build_installer.ps1 -Version 1.2.0
param(
    [string]$Version = ""
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

if (-not $Version) {
    $Version = (Get-Content (Join-Path $Root "VERSION") -Raw).Trim()
}

$PackageDir = Join-Path $Root "dist\HeartTrace"
$ExePath = Join-Path $PackageDir "HeartTrace.exe"
if (-not (Test-Path $ExePath)) {
    throw "Portable package not found at $ExePath. Run scripts\build.ps1 first."
}

$Candidates = @(
    (Join-Path $env:LOCALAPPDATA "Programs\Inno Setup 6\ISCC.exe"),
    (Join-Path ${env:ProgramFiles(x86)} "Inno Setup 6\ISCC.exe"),
    (Join-Path $env:ProgramFiles "Inno Setup 6\ISCC.exe")
)
$Iscc = $Candidates | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
if (-not $Iscc) {
    $Command = Get-Command "iscc" -ErrorAction SilentlyContinue
    if ($Command) { $Iscc = $Command.Source }
}
if (-not $Iscc) {
    Write-Error @"
Inno Setup 6 was not found.
Install it for the current user, then rerun:
  winget install --id JRSoftware.InnoSetup -e --scope user
Or run scripts\build.ps1 -SkipInstaller for a portable ZIP only.
"@
    exit 2
}

$IssPath = Join-Path $Root "packaging\hearttrace.iss"
$LanguageFile = Join-Path $Root "packaging\ChineseSimplified.isl"
$BeforeInstall = Join-Path $Root "packaging\before-install.txt"
foreach ($Required in @($IssPath, $LanguageFile, $BeforeInstall)) {
    if (-not (Test-Path $Required)) {
        throw "Installer input missing: $Required"
    }
}

$ReleaseDir = Join-Path $Root "release"
if (-not (Test-Path $ReleaseDir)) {
    New-Item -ItemType Directory -Path $ReleaseDir | Out-Null
}
$SetupPath = Join-Path $ReleaseDir "HeartTrace-Setup-v$Version-win64.exe"
if (Test-Path $SetupPath) { Remove-Item -Force $SetupPath }

Write-Host "Building installer with Inno Setup ..."
& $Iscc "/DAppVersion=$Version" "/O$ReleaseDir" $IssPath
if ($LASTEXITCODE -ne 0) {
    Write-Error "Inno Setup compilation failed with exit code $LASTEXITCODE."
    exit $LASTEXITCODE
}
if (-not (Test-Path $SetupPath)) {
    throw "Expected installer was not produced: $SetupPath"
}

$ZipPath = Join-Path $ReleaseDir "HeartTrace-v$Version-win64.zip"
$HashFile = Join-Path $ReleaseDir "SHA256SUMS.txt"
$Lines = @()
if (Test-Path $ZipPath) {
    $ZipHash = (Get-FileHash -Path $ZipPath -Algorithm SHA256).Hash
    $Lines += "$ZipHash  $(Split-Path -Leaf $ZipPath)"
}
$SetupHash = (Get-FileHash -Path $SetupPath -Algorithm SHA256).Hash
$Lines += "$SetupHash  $(Split-Path -Leaf $SetupPath)"
$Lines | Set-Content -Path $HashFile -Encoding ascii

$SizeMb = [math]::Round((Get-Item $SetupPath).Length / 1MB, 1)
Write-Host ""
Write-Host "Installer complete." -ForegroundColor Green
Write-Host "Installer EXE:  $SetupPath ($SizeMb MB)"
Write-Host "SHA-256:        $SetupHash"
Write-Host "Checksum file:  $HashFile"
