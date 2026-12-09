# Unregister and remove standalone BigBlueFishIME on Windows (Run as Administrator).
# User data under %APPDATA%\BigBlueFishIME is preserved.
# ASCII-only for Windows PowerShell 5.1 compatibility.
[CmdletBinding()]
param(
    [string]$InstallDir = 'C:\Program Files\BigBlueFishIME'
)

$ErrorActionPreference = 'Stop'

Get-Process -Name 'bigbluefish-server', 'bigbluefish-settings' -ErrorAction SilentlyContinue | Stop-Process -Force

$dll = Join-Path $InstallDir 'bigbluefish_tsf.dll'
if (Test-Path $dll) {
    & regsvr32.exe /u /s $dll
}

if (Test-Path $InstallDir) {
    Remove-Item -LiteralPath $InstallDir -Recurse -Force -ErrorAction SilentlyContinue
}

Write-Host "BigBlueFishIME unregistered. User data in %APPDATA%\BigBlueFishIME was kept." -ForegroundColor Yellow
