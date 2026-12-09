# Package BigBlueFishIME into x86_64 setup .exe and portable .zip under dist/.
# ASCII-only for Windows PowerShell 5.1 compatibility.
[CmdletBinding()]
param(
    [switch]$SkipBuild
)

$ErrorActionPreference = 'Stop'
$Repo = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$Dist = Join-Path $Repo 'dist'
$StageRoot = Join-Path $Repo 'target\portable-stage'
$Release = Join-Path $Repo 'target\release'
$Release32 = Join-Path $Repo 'target\i686-pc-windows-msvc\release'

$cargoToml = Get-Content (Join-Path $Repo 'apps\windows\server\Cargo.toml') -Raw -Encoding UTF8
$ver = if ($cargoToml -match 'version\s*=\s*"([^"]+)"') { $Matches[1] } else { '0.1.0' }
$numVer = ($ver -split '-')[0]

if (-not $SkipBuild) {
    & (Join-Path $Repo 'apps\windows\installer\build.ps1') -With32Bit
}

New-Item -ItemType Directory -Force -Path $Dist | Out-Null

# 1) Build Inno Setup x86_64 installer (.exe)
$iscc = (Get-Command iscc -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source)
if (-not $iscc) {
    $candidates = @(
        'C:\Program Files (x86)\Inno Setup 6\ISCC.exe',
        'C:\Program Files\Inno Setup 6\ISCC.exe',
        "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
    )
    $iscc = $candidates | Where-Object { Test-Path $_ } | Select-Object -First 1
}
if (-not $iscc) { throw 'Inno Setup 6 (ISCC.exe) not found.' }

$iss = Join-Path $Repo 'apps\windows\installer\bigbluefish.iss'
& $iscc "/DAppVersion=$ver" "/DAppVersionNumeric=$numVer" "/O$Dist" $iss
if ($LASTEXITCODE -ne 0) { throw "ISCC failed (exit $LASTEXITCODE)" }

$setupExe = Join-Path $Dist "bigbluefish-ime-$ver-windows-x86_64-setup.exe"

# 2) Build Portable ZIP
$pkgDirName = "BigBlueFishIME-$ver-windows-x86_64-portable"
$stage = Join-Path $StageRoot $pkgDirName
if (Test-Path $StageRoot) { Remove-Item -LiteralPath $StageRoot -Recurse -Force }
New-Item -ItemType Directory -Force -Path $stage | Out-Null

foreach ($bin in @('bigbluefish-server.exe', 'bigbluefish_tsf.dll', 'bigbluefish-settings.exe', 'bbf-dict-convert.exe', 'bigbluefish-cli.exe')) {
    $src = Join-Path $Release $bin
    if (-not (Test-Path $src)) { throw "Missing release artifact: $src" }
    Copy-Item $src $stage -Force
}

$dll32 = Join-Path $Release32 'bigbluefish_tsf.dll'
if (Test-Path $dll32) {
    Copy-Item $dll32 (Join-Path $stage 'bigbluefish_tsf-x86.dll') -Force
}

Copy-Item (Join-Path $Repo 'apps\windows\tsf\resources\bigbluefish.ico') $stage -Force
foreach ($doc in @('LICENSE', 'NOTICE.md', 'README.md')) {
    Copy-Item (Join-Path $Repo $doc) $stage -Force
}

foreach ($sub in @('assets\emoji', 'assets\levels', 'assets\sample', 'data\generated')) {
    $src = Join-Path $Repo $sub
    if (Test-Path $src) {
        $dst = Join-Path $stage $sub
        New-Item -ItemType Directory -Force -Path $dst | Out-Null
        Copy-Item (Join-Path $src '*') $dst -Recurse -Force
    }
}

# Copy clean desktop pet sources (no .venv, no personal data, no large webm/db)
$petDst = Join-Path $stage 'pet'
New-Item -ItemType Directory -Force -Path (Join-Path $petDst 'pet'), (Join-Path $petDst 'tools'), (Join-Path $petDst 'assets') | Out-Null
foreach ($f in @('pyproject.toml', 'uv.lock', 'run_pet.pyw')) {
    Copy-Item (Join-Path $Repo "pet\$f") $petDst -Force
}
Get-ChildItem (Join-Path $Repo 'pet') -File | Where-Object { $_.Extension -in @('.cmd', '.md') } | ForEach-Object {
    Copy-Item $_.FullName $petDst -Force
}
Copy-Item (Join-Path $Repo 'pet\pet\*.py') (Join-Path $petDst 'pet') -Force
Copy-Item (Join-Path $Repo 'pet\tools\*.py') (Join-Path $petDst 'tools') -Force
foreach ($a in @('domain-en.tsv', 'domain-words.tsv', 'icon.ico', 'icon.png', 'lock.json')) {
    Copy-Item (Join-Path $Repo "pet\assets\$a") (Join-Path $petDst 'assets') -Force
}

# Portable helper scripts
$utf8Bom = New-Object System.Text.UTF8Encoding($true)
$registerCmd = @"
@echo off
chcp 65001 >nul
echo [BigBlueFishIME] Registering TSF DLL (auto-elevating via UAC if needed)...
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "if (-not ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { Start-Process -FilePath '%~f0' -Verb RunAs; exit 99 }"
if errorlevel 99 exit /b 0
icacls "%~dp0." /grant *S-1-15-2-1:(OI)(CI)RX /T /C /Q >nul 2>&1
regsvr32 /s "%~dp0bigbluefish_tsf.dll"
if exist "%~dp0bigbluefish_tsf-x86.dll" %SystemRoot%\SysWOW64\regsvr32.exe /s "%~dp0bigbluefish_tsf-x86.dll"
start "" "%~dp0bigbluefish-server.exe"
echo Done! Please sign out and back in (or restart target apps), then switch with Win+Space.
pause
"@
[System.IO.File]::WriteAllText((Join-Path $stage 'register-ime.cmd'), $registerCmd, (New-Object System.Text.UTF8Encoding($false)))

Copy-Item (Join-Path $Repo 'scripts\uninstall-portable.ps1') (Join-Path $stage 'uninstall-portable.ps1') -Force
$uninstallCmd = "@echo off`r`npowershell.exe -NoProfile -ExecutionPolicy Bypass -File `"%~dp0uninstall-portable.ps1`" %*`r`n"
[System.IO.File]::WriteAllText((Join-Path $stage 'uninstall.cmd'), $uninstallCmd, (New-Object System.Text.UTF8Encoding($false)))

$startServerCmd = "@echo off`r`nstart `"`" `"%~dp0bigbluefish-server.exe`"`r`n"
[System.IO.File]::WriteAllText((Join-Path $stage 'start-server.cmd'), $startServerCmd, (New-Object System.Text.UTF8Encoding($false)))

$openSettingsCmd = "@echo off`r`nstart `"`" `"%~dp0bigbluefish-settings.exe`"`r`n"
[System.IO.File]::WriteAllText((Join-Path $stage 'open-settings.cmd'), $openSettingsCmd, (New-Object System.Text.UTF8Encoding($false)))

$readmeTxt = @"
BigBlueFishIME v$ver (Windows x86_64 Portable)
==============================================

1. Register IME (Double-click `register-ime.cmd`, auto-requests Administrator):
   Sign out and sign back in (or restart apps), then press Win + Space to select BigBlueFishIME.

2. Open Settings / Start Server manually:
   - `open-settings.cmd` -> BigBlueFishIME Settings GUI
   - `start-server.cmd`  -> Start background IME server

3. Desktop Pet (Optional, requires uv / Python 3.13):
   Open PowerShell in `pet\`:
     uv sync
     .\.venv\Scripts\python.exe tools\fetch_assets.py
   Then run `pet\启动桌宠.cmd`.

4. One-click Uninstall (Double-click `uninstall.cmd`, auto-requests Administrator):
   Automatically stops IME/Settings/Pet, unregisters 64-bit & 32-bit TSF DLLs,
   removes autostart & system icon, asks whether to keep or delete personal data
   (%APPDATA%\BigBlueFishIME, %LOCALAPPDATA%\BigBlueFishIME & DeepSeek API key),
   and removes this portable folder (locked DLLs are auto-deleted on next reboot).
   CLI flags: `uninstall.cmd -KeepData -Quiet` or `uninstall.cmd -PurgeData -Quiet`.

5. Optional full dictionary data:
   Place generated dict.qj / lm.qj / glossary-en.qj / glossary-zh.qj / english.qj into `data\generated\`.
   Without them, the IME starts with the bundled sample dictionary in `assets\sample\`.
"@
[System.IO.File]::WriteAllText((Join-Path $stage 'PORTABLE-README.txt'), $readmeTxt, $utf8Bom)

$portableZip = Join-Path $Dist "bigbluefish-ime-$ver-windows-x86_64-portable.zip"
if (Test-Path $portableZip) { Remove-Item -LiteralPath $portableZip -Force }
Compress-Archive -Path $stage -DestinationPath $portableZip -CompressionLevel Optimal

# 3) Write SHA256SUMS.txt
$hashes = @($setupExe, $portableZip) | ForEach-Object {
    $h = (Get-FileHash -LiteralPath $_ -Algorithm SHA256).Hash.ToLower()
    "$h  $(Split-Path $_ -Leaf)"
}
[System.IO.File]::WriteAllText((Join-Path $Dist 'SHA256SUMS.txt'), ($hashes -join "`n") + "`n", (New-Object System.Text.UTF8Encoding($false)))

Write-Output "=== PACKAGED ARTIFACTS ==="
Get-ChildItem $Dist | Select-Object Name, @{N='MB';E={[math]::Round($_.Length/1MB,2)}} | Format-Table -AutoSize
Get-Content (Join-Path $Dist 'SHA256SUMS.txt')
