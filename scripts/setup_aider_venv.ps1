# scripts/setup_aider_venv.ps1
# Creates an isolated Python venv for aider-chat, avoiding the numpy
# version conflict between aider-chat (numpy 1.26.4) and build123d (numpy 2.x).
#
# Usage:  .\scripts\setup_aider_venv.ps1
#
# After creation, the main pipeline automatically detects .venv-aider and
# calls aider via subprocess (see multi_agent_cad/_aider_subprocess.py).

$ErrorActionPreference = "Stop"

$projectRoot = Split-Path $PSScriptRoot -Parent
$venvDir = Join-Path $projectRoot ".venv-aider"

if (Test-Path $venvDir) {
    Write-Host ".venv-aider already exists at $venvDir" -ForegroundColor Yellow
    $overwrite = Read-Host "Remove and recreate? (y/N)"
    if ($overwrite -ne "y") { exit 0 }
    Remove-Item -Recurse -Force $venvDir
}

# Find a suitable Python 3.11:
#   1. py -3.11  (Windows Python Launcher)
#   2. conda env multi_agent_cad
#   3. python from PATH
$basePython = $null

# Try py launcher
try { $pyVer = & py -3.11 -c "import sys; print(sys.executable)" 2>$null; if ($pyVer) { $basePython = $pyVer.Trim() } } catch {}

# Try conda env
if (-not $basePython) {
    $condaPython = Join-Path $projectRoot ".conda\envs\multi_agent_cad\python.exe"
    if (Test-Path $condaPython) { $basePython = $condaPython }
}

# Fallback to python from PATH
if (-not $basePython) {
    try { $pyVer = & python -c "import sys; print(sys.executable)" 2>$null; if ($pyVer) { $basePython = $pyVer.Trim() } } catch {}
}

if (-not $basePython) {
    Write-Host "ERROR: No Python 3.11 found." -ForegroundColor Red
    Write-Host "  - Install Python 3.11 via conda:  conda create -n py311 python=3.11"
    Write-Host "  - Or install from https://python.org"
    exit 1
}

Write-Host "Using Python: $basePython" -ForegroundColor Cyan
$pyVersion = & $basePython -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')"
Write-Host "Python version: $pyVersion" -ForegroundColor Cyan

if ($pyVersion -ne "3.11") {
    Write-Host "WARNING: Expected Python 3.11, got $pyVersion" -ForegroundColor Yellow
}

Write-Host "Creating .venv-aider at $venvDir" -ForegroundColor Cyan
& $basePython -m venv $venvDir

$python = Join-Path $venvDir "Scripts\python.exe"

Write-Host "Upgrading pip..." -ForegroundColor Cyan
& $python -m pip install --upgrade pip

Write-Host "Installing aider-chat==0.86.2 (with all dependencies)..." -ForegroundColor Cyan
& $python -m pip install "aider-chat==0.86.2"

Write-Host ""
Write-Host "Verifying aider import..." -ForegroundColor Cyan
& $python -c "from aider.coders import Coder; from aider.models import Model; from aider.io import InputOutput; print('aider import OK')"

if ($LASTEXITCODE -ne 0) {
    Write-Host "ERROR: aider import verification failed" -ForegroundColor Red
    exit 1
}

Write-Host ""
Write-Host ".venv-aider is ready." -ForegroundColor Green
Write-Host "The main pipeline will automatically detect and use this venv."
Write-Host "Override venv location with: `$env:MAC_AIDER_VENV = 'C:\path\to\.venv-aider'"
