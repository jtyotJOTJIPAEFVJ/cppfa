# Builds the Windows pyfa (PyInstaller, as in .appveyor.yml) with the module optimizer
# bundled, and copies it over an installed pyfa.
#
# Usage (from anywhere):
#   powershell -ExecutionPolicy Bypass -File scripts\build_pyfa.ps1 (-PyfaInstall <pyfa dir> | -NoCopy) [-Zip] [-Clean]
# There is no default install: a dev build only goes over a pyfa that is named.
# PyInstaller keeps its caches between builds (build\, and its binary dependency cache under
# %LOCALAPPDATA%\pyinstaller), which saves about half its time; -Clean starts from scratch
# (after upgrading PyInstaller or its hooks, or if a build behaves oddly).
# -Zip also packs dist\pyfa into dist\pyfa-<version>-cppfa-win64.zip (a portable pyfa, for a
# GitHub release), version from version.yml.
#
# The repo's .venv is the WSL (Linux) one, so the Windows environment lives in
# %LOCALAPPDATA%\pyfa-build\venv (uv, Python from .python-version).

param(
    [string]$PyfaInstall,
    [switch]$NoCopy,
    [switch]$Zip,
    [switch]$Clean
)

$ErrorActionPreference = 'Stop'

if (-not $NoCopy) {
    if (-not $PyfaInstall) { throw 'Pass -PyfaInstall <pyfa dir> to copy into an installed pyfa, or -NoCopy to only build' }
    if (-not (Test-Path (Join-Path $PyfaInstall 'pyfa.exe'))) { throw "No pyfa.exe in $PyfaInstall" }
}

$repo = Split-Path -Parent $PSScriptRoot
Set-Location $repo

$buildClock = [Diagnostics.Stopwatch]::StartNew()
function Invoke-Step([string]$what, [scriptblock]$cmd) {
    Write-Host "== $what"
    $clock = [Diagnostics.Stopwatch]::StartNew()
    & $cmd
    if ($LASTEXITCODE -ne 0) { throw "$what failed with exit code $LASTEXITCODE" }
    Write-Host ("== {0}: {1:N0} s" -f $what, $clock.Elapsed.TotalSeconds)
}

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) { throw 'uv not found on PATH' }
$env:UV_PROJECT_ENVIRONMENT = Join-Path $env:LOCALAPPDATA 'pyfa-build\venv'

# The optimizer exe first: pyfa.spec bundles cpp\bin\Release\PyfaReader.exe when it exists.
Invoke-Step 'Build PyfaReader' { & (Join-Path $PSScriptRoot 'build_reader.ps1') -NoCopy }

Invoke-Step 'Sync Windows environment' { uv sync --frozen --no-default-groups --group packaging --group wx-binary }
Invoke-Step 'Compile language files' { uv run --no-sync python scripts/compile_lang.py }
if (-not (Test-Path 'eve.db')) {
    Invoke-Step 'Build eve.db' { uv run --no-sync python db_update.py }
}
$pyinstallerArgs = @('-y', 'pyfa.spec')
if ($Clean) { $pyinstallerArgs = @('--clean') + $pyinstallerArgs }
Invoke-Step 'PyInstaller' { uv run --no-sync python -m PyInstaller @pyinstallerArgs }
# See pyfa-org/pyfa#1622
Copy-Item 'dist_assets\win\pyfa.exe.manifest' 'dist\pyfa\' -Force

if ($Zip) {
    $version = (Select-String -Path 'version.yml' -Pattern '^version:\s*(\S+)').Matches[0].Groups[1].Value
    $zipPath = Join-Path $repo "dist\pyfa-$version-cppfa-win64.zip"
    Write-Host "== Zip dist\pyfa -> $zipPath"
    if (Test-Path $zipPath) { Remove-Item $zipPath }
    # Windows' own tar (bsdtar, Windows 10 1803 and later): Compress-Archive and .NET Framework's
    # ZipFile write backslashes into entry names, which other unzip tools take as part of the name.
    Invoke-Step 'Zip' { & (Join-Path $env:SystemRoot 'System32\tar.exe') -a -c -f $zipPath -C dist pyfa }
}

if ($NoCopy) {
    Write-Host ("Built in {0:N0} s" -f $buildClock.Elapsed.TotalSeconds)
    return
}

if (Get-Process pyfa -ErrorAction SilentlyContinue | Where-Object { $_.Path -like "$PyfaInstall\*" }) {
    throw "pyfa is running from $PyfaInstall; close it first"
}
# Adds and overwrites only: the installer's files (uninstaller etc.) stay.
Write-Host "== Copy dist\pyfa -> $PyfaInstall"
robocopy 'dist\pyfa' $PyfaInstall /E /NFL /NDL /NJH /NP /R:2 /W:2
if ($LASTEXITCODE -ge 8) { throw "robocopy failed with exit code $LASTEXITCODE" }
$global:LASTEXITCODE = 0
Write-Host "Copied pyfa to $PyfaInstall"
Write-Host ("Built in {0:N0} s" -f $buildClock.Elapsed.TotalSeconds)
