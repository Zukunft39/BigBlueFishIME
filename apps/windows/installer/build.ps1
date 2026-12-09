# Build BigBlueFishIME Windows binaries (and optional NSIS installer).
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
$Nsi  = Join-Path $PSScriptRoot 'bigbluefish.nsi'

$env:BIGBLUEFISH_UIACCESS = if ($Sign) { '1' } else { '0' }

if (-not $SkipBuild) {
    Write-Host 'Building BigBlueFishIME release binaries...' -ForegroundColor Cyan
    Push-Location $Repo
    try {
        cargo build --release -p bbf-windows-server -p bbf-windows-tsf -p bigbluefish-settings -p bbf-dict-convert -p bigbluefish-cli -p bbf-windows-launcher
        if ($LASTEXITCODE -ne 0) { throw "cargo build failed (exit $LASTEXITCODE)" }
        if ($With32Bit) {
            cargo build --release -p bbf-windows-tsf --target i686-pc-windows-msvc
            if ($LASTEXITCODE -ne 0) { throw "32-bit TSF DLL build failed (exit $LASTEXITCODE)" }
        }
    } finally { Pop-Location }
}

if ($Installer) {
    $makensis = (Get-Command makensis -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source)
    if (-not $makensis) {
        $candidates = @(
            "$env:LOCALAPPDATA\Programs\NSIS\makensis.exe",
            'C:\Program Files (x86)\NSIS\makensis.exe',
            'C:\Program Files\NSIS\makensis.exe'
        )
        $makensis = $candidates | Where-Object { Test-Path $_ } | Select-Object -First 1
    }
    if (-not $makensis) { throw 'NSIS (makensis.exe) not found.' }
    $cargoToml = Get-Content (Join-Path $Repo 'apps\windows\server\Cargo.toml') -Raw
    $ver = if ($cargoToml -match 'version\s*=\s*"([^"]+)"') { $Matches[1] } else { '0.1.0' }
    $numVer = (($ver -split '-')[0] + '.0')
    New-Item -ItemType Directory -Force -Path (Join-Path $Repo 'dist') | Out-Null
    & $makensis /INPUTCHARSET UTF8 "/DAPP_VERSION=$ver" "/DAPP_VERSION_NUM=$numVer" $Nsi
    if ($LASTEXITCODE -ne 0) { throw "makensis failed (exit $LASTEXITCODE)" }
}

Write-Host 'Build completed successfully.' -ForegroundColor Green
