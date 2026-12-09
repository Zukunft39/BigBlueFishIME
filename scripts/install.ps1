# Install and register standalone BigBlueFishIME on Windows (Run as Administrator).
# ASCII-only for Windows PowerShell 5.1 compatibility.
[CmdletBinding()]
param(
    [string]$InstallDir = 'C:\Program Files\BigBlueFishIME',
    [switch]$NoStart
)

$ErrorActionPreference = 'Stop'
$Repo = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$Release = Join-Path $Repo 'target\release'

$required = @('bigbluefish-server.exe', 'bigbluefish_tsf.dll', 'bigbluefish-settings.exe')
foreach ($bin in $required) {
    if (-not (Test-Path (Join-Path $Release $bin))) {
        throw "Missing $bin in $Release. Run: cargo build --release -p bbf-windows-server -p bbf-windows-tsf -p bigbluefish-settings"
    }
}

Get-Process -Name 'bigbluefish-server', 'bigbluefish-settings' -ErrorAction SilentlyContinue | Stop-Process -Force

New-Item -ItemType Directory -Force -Path $InstallDir | Out-Null
Copy-Item (Join-Path $Release 'bigbluefish-server.exe') $InstallDir -Force
Copy-Item (Join-Path $Release 'bigbluefish-settings.exe') $InstallDir -Force
Copy-Item (Join-Path $Release 'bigbluefish_tsf.dll') $InstallDir -Force
Copy-Item (Join-Path $Repo 'apps\windows\tsf\resources\bigbluefish.ico') $InstallDir -Force

$optTools = @('bbf-dict-convert.exe', 'bigbluefish-cli.exe')
foreach ($tool in $optTools) {
    $src = Join-Path $Release $tool
    if (Test-Path $src) { Copy-Item $src $InstallDir -Force }
}

foreach ($sub in @('assets\emoji', 'assets\levels', 'assets\sample', 'data\generated')) {
    $src = Join-Path $Repo $sub
    if (Test-Path $src) {
        $dst = Join-Path $InstallDir $sub
        New-Item -ItemType Directory -Force -Path $dst | Out-Null
        Copy-Item (Join-Path $src '*') $dst -Recurse -Force
    }
}

& icacls.exe $InstallDir /grant '*S-1-15-2-1:(OI)(CI)RX' /T /C /Q | Out-Null
& regsvr32.exe /s (Join-Path $InstallDir 'bigbluefish_tsf.dll')
if ($LASTEXITCODE -ne 0) { throw "regsvr32 failed (exit $LASTEXITCODE)" }

if (-not $NoStart) {
    Start-Process -FilePath (Join-Path $InstallDir 'bigbluefish-server.exe') -WorkingDirectory $InstallDir
}
Write-Host "BigBlueFishIME installed to $InstallDir. Sign out and back in for all apps to pick up the TSF DLL." -ForegroundColor Green
