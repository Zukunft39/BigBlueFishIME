# All-in-one uninstaller for BigBlueFishIME Portable (Windows).
# Pure ASCII for Windows PowerShell 5.1 compatibility.
# Handles: UAC auto-elevation, stopping IME/Settings/Pet processes,
# unregistering 64-bit & 32-bit TSF DLLs, removing autostart & ProgramData icon,
# optional full user-data/credential cleanup, and self-deleting the portable folder
# (with MoveFileExW reboot-delete fallback for any DLL still loaded by running apps).
[CmdletBinding()]
param(
    [switch]$PurgeData,
    [switch]$KeepData,
    [switch]$KeepFolder,
    [switch]$Quiet
)

$ErrorActionPreference = 'Continue'
$InstallDir = (Resolve-Path $PSScriptRoot).Path

# 1) Auto-elevate via UAC if not running as Administrator
$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal = New-Object Security.Principal.WindowsPrincipal($identity)
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    $argList = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', ('"' + $PSCommandPath + '"'))
    if ($PurgeData)  { $argList += '-PurgeData' }
    if ($KeepData)   { $argList += '-KeepData' }
    if ($KeepFolder) { $argList += '-KeepFolder' }
    if ($Quiet)      { $argList += '-Quiet' }
    Start-Process -FilePath 'powershell.exe' -ArgumentList $argList -Verb RunAs
    exit 0
}

Write-Host '==================================================' -ForegroundColor Cyan
Write-Host '  BigBlueFishIME Portable Uninstaller' -ForegroundColor Cyan
Write-Host '==================================================' -ForegroundColor Cyan
Write-Host "Target folder: $InstallDir"
Write-Host ''

# 2) Decide whether to remove personal data (%APPDATA% / %LOCALAPPDATA% / DeepSeek credential)
$removeUserData = $false
if ($PurgeData) {
    $removeUserData = $true
} elseif ($KeepData -or $Quiet) {
    $removeUserData = $false
} else {
    Write-Host 'Choose uninstall mode:'
    Write-Host '  [1] Uninstall IME program only (KEEP personal config, learning data & wordbook) [Default]'
    Write-Host '  [2] Full uninstall (ALSO DELETE %APPDATA%\BigBlueFishIME, %LOCALAPPDATA%\BigBlueFishIME & DeepSeek API key)'
    $choice = Read-Host 'Enter 1 or 2'
    if ($choice.Trim() -eq '2') {
        $confirm = Read-Host 'Type YES to confirm deleting all personal IME data and wordbooks'
        if ($confirm.Trim() -eq 'YES') {
            $removeUserData = $true
        } else {
            Write-Host 'Confirmation skipped; keeping personal data.' -ForegroundColor Yellow
        }
    }
}

# 3) Stop running BigBlueFishIME processes (Server, Settings, and Pet running from this folder)
Write-Host '[1/5] Stopping running processes...' -ForegroundColor Cyan
Get-Process -Name 'bigbluefish-server', 'bigbluefish-settings' -ErrorAction SilentlyContinue |
    Stop-Process -Force -ErrorAction SilentlyContinue

$petDirNorm = (Join-Path $InstallDir 'pet').ToLowerInvariant()
Get-CimInstance Win32_Process -Filter "Name='pythonw.exe' OR Name='python.exe'" -ErrorAction SilentlyContinue | ForEach-Object {
    $cmd = if ($_.CommandLine) { $_.CommandLine.ToLowerInvariant() } else { '' }
    $exe = if ($_.ExecutablePath) { $_.ExecutablePath.ToLowerInvariant() } else { '' }
    if ($cmd.Contains($petDirNorm) -or $exe.Contains($petDirNorm)) {
        Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
    }
}
Start-Sleep -Milliseconds 400

# 4) Unregister 64-bit and 32-bit TSF DLLs
Write-Host '[2/5] Unregistering TSF input method (64-bit & 32-bit)...' -ForegroundColor Cyan
$dll64 = Join-Path $InstallDir 'bigbluefish_tsf.dll'
if (Test-Path -LiteralPath $dll64) {
    & "$env:SystemRoot\System32\regsvr32.exe" /u /s $dll64
}
$dll32 = Join-Path $InstallDir 'bigbluefish_tsf-x86.dll'
$regsvr32x86 = "$env:SystemRoot\SysWOW64\regsvr32.exe"
if ((Test-Path -LiteralPath $dll32) -and (Test-Path -LiteralPath $regsvr32x86)) {
    & $regsvr32x86 /u /s $dll32
}

# 5) Remove Desktop Pet autostart entry & machine-level ProgramData icon
Write-Host '[3/5] Removing autostart entry and system icon...' -ForegroundColor Cyan
$runKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'
if (Test-Path $runKey) {
    Remove-ItemProperty -Path $runKey -Name 'BigBlueFishPet' -ErrorAction SilentlyContinue
}
$progDataDir = Join-Path $env:ProgramData 'BigBlueFishIME'
if (Test-Path -LiteralPath $progDataDir) {
    Remove-Item -LiteralPath $progDataDir -Recurse -Force -ErrorAction SilentlyContinue
}

# 6) Optional personal data & credential cleanup
Write-Host '[4/5] Handling user data...' -ForegroundColor Cyan
if ($removeUserData) {
    foreach ($dir in @(
        (Join-Path $env:APPDATA 'BigBlueFishIME'),
        (Join-Path $env:LOCALAPPDATA 'BigBlueFishIME')
    )) {
        if (Test-Path -LiteralPath $dir) {
            Remove-Item -LiteralPath $dir -Recurse -Force -ErrorAction SilentlyContinue
            Write-Host "  Removed: $dir"
        }
    }
    # Remove stored DeepSeek API key from Windows Credential Manager (never reads or prints it)
    & cmdkey.exe /delete:BigBlueFishIME/DeepSeek *> $null
    Write-Host '  Cleared Credential Manager entry: BigBlueFishIME/DeepSeek'
} else {
    Write-Host '  Preserved %APPDATA%\BigBlueFishIME and %LOCALAPPDATA%\BigBlueFishIME.'
}

# 7) Remove portable directory itself (schedule MoveFileExW reboot-delete for any locked DLL)
Write-Host '[5/5] Cleaning up portable folder...' -ForegroundColor Cyan
$needReboot = $false
if (-not $KeepFolder) {
    $sig = @'
using System;
using System.Runtime.InteropServices;
public static class PendingDelete {
    [DllImport("kernel32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
    public static extern bool MoveFileExW(string lpExistingFileName, string lpNewFileName, int dwFlags);
    public const int MOVEFILE_DELAY_UNTIL_REBOOT = 4;
}
'@
    Add-Type -TypeDefinition $sig -ErrorAction SilentlyContinue

    # Try deleting everything except this script & uninstall.cmd right now
    $skip = @($PSCommandPath.ToLowerInvariant(), (Join-Path $InstallDir 'uninstall.cmd').ToLowerInvariant())
    Get-ChildItem -LiteralPath $InstallDir -Recurse -Force -ErrorAction SilentlyContinue |
        Sort-Object { $_.FullName.Length } -Descending | ForEach-Object {
            if ($skip -contains $_.FullName.ToLowerInvariant()) { return }
            try {
                Remove-Item -LiteralPath $_.FullName -Force -ErrorAction Stop
            } catch {
                if (-not $_.PSIsContainer) {
                    $null = [PendingDelete]::MoveFileExW($_.FullName, $null, 4)
                    $needReboot = $true
                }
            }
        }

    # Spawn a detached cmd in %TEMP% to remove uninstall scripts and the folder after we exit
    $tempBat = Join-Path $env:TEMP ("bbf-cleanup-" + [guid]::NewGuid().ToString('N') + '.cmd')
    $batBody = @"
@echo off
ping 127.0.0.1 -n 3 >nul
del /f /q "$PSCommandPath" >nul 2>&1
del /f /q "$(Join-Path $InstallDir 'uninstall.cmd')" >nul 2>&1
rmdir /s /q "$InstallDir" >nul 2>&1
del /f /q "%~f0" >nul 2>&1
"@
    [System.IO.File]::WriteAllText($tempBat, $batBody, (New-Object System.Text.UTF8Encoding($false)))
    if ($needReboot) {
        $null = [PendingDelete]::MoveFileExW($InstallDir, $null, 4)
    }
    Start-Process -FilePath 'cmd.exe' -ArgumentList '/c', ('"' + $tempBat + '"') -WindowStyle Hidden
}

Write-Host ''
Write-Host 'BigBlueFishIME Portable uninstall completed!' -ForegroundColor Green
if ($needReboot) {
    Write-Host 'Note: Some DLL files were still loaded by open apps and are scheduled for automatic deletion on next restart.' -ForegroundColor Yellow
}
if (-not $Quiet) {
    Read-Host 'Press Enter to close'
}
