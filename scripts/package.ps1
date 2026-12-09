# Package BigBlueFishIME into x86_64 NSIS setup .exe and portable .zip under dist/.
# ASCII-only for Windows PowerShell 5.1 compatibility.
[CmdletBinding()]
param(
    [switch]$SkipBuild
)

$ErrorActionPreference = 'Stop'
$Repo = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$Dist = Join-Path $Repo 'dist'
$InstTmp = Join-Path $Repo 'target\installer'
$StageRoot = Join-Path $Repo 'target\portable-stage'
$Release = Join-Path $Repo 'target\release'
$Release32 = Join-Path $Repo 'target\i686-pc-windows-msvc\release'

$cargoToml = Get-Content (Join-Path $Repo 'apps\windows\server\Cargo.toml') -Raw -Encoding UTF8
$ver = if ($cargoToml -match 'version\s*=\s*"([^"]+)"') { $Matches[1] } else { '0.1.0' }
$numVer = (($ver -split '-')[0] + '.0')

if (-not $SkipBuild) {
    & (Join-Path $Repo 'apps\windows\installer\build.ps1') -With32Bit
}

New-Item -ItemType Directory -Force -Path $Dist, $InstTmp | Out-Null

# Locate NSIS compiler (makensis.exe)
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

# 1) Build standard x86_64 installer (.exe) using native NSIS Modern UI 2
$setupExe = Join-Path $Dist "bigbluefish-ime-$ver-windows-x86_64-setup.exe"
$setupNsi = Join-Path $Repo 'apps\windows\installer\bigbluefish.nsi'
& $makensis /INPUTCHARSET UTF8 "/DAPP_VERSION=$ver" "/DAPP_VERSION_NUM=$numVer" "/DOUT_FILE=$setupExe" $setupNsi
if ($LASTEXITCODE -ne 0) { throw "NSIS setup compile failed (exit $LASTEXITCODE)" }

# 2) Build standalone native NSIS uninstaller (uninstall.exe) for Portable ZIP
$genExe = Join-Path $InstTmp 'gen-portable-uninst.exe'
$portableUninst = Join-Path $InstTmp 'portable-uninstall.exe'
if (Test-Path $portableUninst) { Remove-Item -LiteralPath $portableUninst -Force }
$uninstNsi = Join-Path $Repo 'apps\windows\installer\portable-uninstaller.nsi'
& $makensis /INPUTCHARSET UTF8 "/DAPP_VERSION=$ver" "/DGEN_OUT=$genExe" "/DUNINST_OUT=$portableUninst" $uninstNsi
if ($LASTEXITCODE -ne 0) { throw "NSIS portable uninstaller compile failed (exit $LASTEXITCODE)" }

$prevCompat = $env:__COMPAT_LAYER
$env:__COMPAT_LAYER = 'RunAsInvoker'
try {
    $proc = Start-Process -FilePath $genExe -ArgumentList '/S' -Wait -PassThru
    if ($proc.ExitCode -ne 0) { throw "Uninstaller generator failed (exit $($proc.ExitCode))" }
} finally {
    $env:__COMPAT_LAYER = $prevCompat
}
if (-not (Test-Path $portableUninst)) { throw "Generated portable uninstaller missing: $portableUninst" }

# 3) Assemble Portable ZIP
$pkgDirName = "BigBlueFishIME-$ver-windows-x86_64-portable"
$stage = Join-Path $StageRoot $pkgDirName
if (Test-Path $StageRoot) { Remove-Item -LiteralPath $StageRoot -Recurse -Force }
New-Item -ItemType Directory -Force -Path $stage | Out-Null

foreach ($bin in @('BigBlueFishIME.exe', 'bigbluefish-server.exe', 'bigbluefish_tsf.dll', 'bigbluefish-settings.exe', 'bbf-dict-convert.exe', 'bigbluefish-cli.exe')) {
    $src = Join-Path $Release $bin
    if (-not (Test-Path $src)) { throw "Missing release artifact: $src" }
    Copy-Item $src $stage -Force
}

$dll32 = Join-Path $Release32 'bigbluefish_tsf.dll'
if (Test-Path $dll32) {
    Copy-Item $dll32 (Join-Path $stage 'bigbluefish_tsf-x86.dll') -Force
}

Copy-Item $portableUninst (Join-Path $stage 'uninstall.exe') -Force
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

$utf8Bom = New-Object System.Text.UTF8Encoding($true)
$readmeTxt = @"
BigBlueFishIME v$ver (Windows x86_64 Portable)
==============================================

1. Start BigBlueFishIME (Double-click `BigBlueFishIME.exe`):
   - First launch automatically requests Administrator once to bind the 64-bit & 32-bit
     TSF input method, set UWP AppContainer permissions, copy the system icon, enable
     auto-start at Windows sign-in, and start the background server.
   - Sign out and sign back in (or restart target apps), then press Win + Space to select
     BigBlueFishIME.
   - Subsequent double-clicks start the server if needed and open BigBlueFishIME Settings
     without asking for UAC.

2. Uninstall (Double-click `uninstall.exe`):
   - Opens the native Windows NSIS Uninstall Wizard (Welcome -> Select Components ->
     Confirm -> Progress -> Finish).
   - Stops IME/Settings processes, unregisters 64-bit & 32-bit TSF DLLs, removes auto-start
     and shortcuts, and optionally deletes this portable folder, personal data
     (%APPDATA% / %LOCALAPPDATA%), and saved DeepSeek API credential.

3. Desktop Pet (Optional, requires uv / Python 3.13):
   Open PowerShell in `pet\`:
     uv sync
     .\.venv\Scripts\python.exe tools\fetch_assets.py
   Then run `pet\启动桌宠.cmd`.

4. Optional full dictionary data:
   Place generated dict.qj / lm.qj / glossary-en.qj / glossary-zh.qj / english.qj into `data\generated\`.
   Without them, the IME starts with the bundled sample dictionary in `assets\sample\`.
"@
[System.IO.File]::WriteAllText((Join-Path $stage 'PORTABLE-README.txt'), $readmeTxt, $utf8Bom)

$portableZip = Join-Path $Dist "bigbluefish-ime-$ver-windows-x86_64-portable.zip"
if (Test-Path $portableZip) { Remove-Item -LiteralPath $portableZip -Force }
Compress-Archive -Path $stage -DestinationPath $portableZip -CompressionLevel Optimal

# 4) Write SHA256SUMS.txt
$hashes = @($setupExe, $portableZip) | ForEach-Object {
    $h = (Get-FileHash -LiteralPath $_ -Algorithm SHA256).Hash.ToLower()
    "$h  $(Split-Path $_ -Leaf)"
}
[System.IO.File]::WriteAllText((Join-Path $Dist 'SHA256SUMS.txt'), ($hashes -join "`n") + "`n", (New-Object System.Text.UTF8Encoding($false)))

Write-Output "=== PACKAGED ARTIFACTS ==="
Get-ChildItem $Dist | Select-Object Name, @{N='MB';E={[math]::Round($_.Length/1MB,2)}} | Format-Table -AutoSize
Get-Content (Join-Path $Dist 'SHA256SUMS.txt')
