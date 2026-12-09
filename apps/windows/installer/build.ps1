# Build BigBlueFishIME Windows binaries (and optional Inno Setup installer).
# ASCII-only for Windows PowerShell 5.1 compatibility.
[CmdletBinding()]
param(
    [switch]$SkipBuild,
    [switch]$With32Bit,
    [switch]$Sign,
    [switch]$Installer
)

$ErrorActionPreference = 'Stop'
$Repo = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
$Iss  = Join-Path $PSScriptRoot 'bigbluefish.iss'

$env:BIGBLUEFISH_UIACCESS = if ($Sign) { '1' } else { '0' }

if (-not $SkipBuild) {
    Write-Host 'Building BigBlueFishIME release binaries...' -ForegroundColor Cyan
    Push-Location $Repo
    try {
        cargo build --release -p bbf-windows-server -p bbf-windows-tsf -p bigbluefish-settings -p bbf-dict-convert -p bigbluefish-cli -p bbf-windows-wizard
        if ($LASTEXITCODE -ne 0) { throw "cargo build failed (exit $LASTEXITCODE)" }
        if ($With32Bit) {
            cargo build --release -p bbf-windows-tsf --target i686-pc-windows-msvc
            if ($LASTEXITCODE -ne 0) { throw "32-bit TSF DLL build failed (exit $LASTEXITCODE)" }
        }
    } finally { Pop-Location }
}

if ($Installer) {
    $iscc = (Get-Command iscc -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source)
    if (-not $iscc) {
        $candidates = @(
            'C:\Program Files (x86)\Inno Setup 6\ISCC.exe',
            'C:\Program Files\Inno Setup 6\ISCC.exe',
            "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
        )
        $iscc = $candidates | Where-Object { Test-Path $_ } | Select-Object -First 1
    }
    if (-not $iscc) { throw 'Inno Setup (ISCC.exe) not found.' }
    $cargoToml = Get-Content (Join-Path $Repo 'apps\windows\server\Cargo.toml') -Raw
    $ver = if ($cargoToml -match 'version\s*=\s*"([^"]+)"') { $Matches[1] } else { '0.1.0' }
    $numVer = ($ver -split '-')[0]
    & $iscc "/DAppVersion=$ver" "/DAppVersionNumeric=$numVer" $Iss
    if ($LASTEXITCODE -ne 0) { throw "ISCC failed (exit $LASTEXITCODE)" }
}

Write-Host 'Build completed successfully.' -ForegroundColor Green
