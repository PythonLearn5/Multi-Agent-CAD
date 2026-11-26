<#
.SYNOPSIS
    Start MAC Web UI server
.DESCRIPTION
    1. Activate conda env multi_agent_cad
    2. Load .env file (DASHSCOPE_API_KEY etc.)
    3. Check / install web deps (fastapi, uvicorn)
    4. Launch Web UI on 127.0.0.1:8000
#>

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host "`n=== MAC Web UI Start ===" -ForegroundColor Cyan

# --- 1. Locate conda and activate env ---
$CondaExe = "$env:USERPROFILE\Miniconda3\Scripts\conda.exe"
if (-not (Test-Path $CondaExe)) {
    Write-Host "[ERROR] conda not found. Install Miniconda first." -ForegroundColor Red
    exit 1
}

$env:CONDA_ANACONDA_TOS_CACHE_DIR = "$env:USERPROFILE\Miniconda3\tos_cache"

$EnvPrefix = "$RepoRoot\.conda\envs\multi_agent_cad"
if (-not (Test-Path $EnvPrefix)) {
    $EnvPrefix = "$env:USERPROFILE\Miniconda3\envs\multi_agent_cad"
}
if (-not (Test-Path $EnvPrefix)) {
    Write-Host "[ERROR] multi_agent_cad env not found. Run: conda env create -f environment.yml" -ForegroundColor Red
    exit 1
}

Write-Host "[1/4] Activate conda env: $EnvPrefix" -ForegroundColor Yellow
$env:Path = "$EnvPrefix;$EnvPrefix\Scripts;$env:Path"

# --- 2. Load .env file ---
$EnvFile = Join-Path $RepoRoot ".env"
if (Test-Path $EnvFile) {
    Write-Host "[2/4] Loading .env file" -ForegroundColor Yellow
    Get-Content $EnvFile | ForEach-Object {
        $line = $_.Trim()
        if ($line -and -not $line.StartsWith("#") -and $line -match '^([^=]+)=(.*)$') {
            $key = $Matches[1].Trim()
            $val = $Matches[2].Trim()
            Set-Item -Path "Env:$key" -Value $val
            Write-Host "      Set: $key" -ForegroundColor DarkGray
        }
    }
} else {
    Write-Host "[2/4] No .env file found (optional)" -ForegroundColor DarkGray
}

if (-not $env:DASHSCOPE_API_KEY) {
    Write-Host "[WARN] DASHSCOPE_API_KEY not set! Configure it in .env or environment." -ForegroundColor Red
    Write-Host "       Register at: https://bailian.console.aliyun.com/" -ForegroundColor DarkGray
}

# Force UTF-8 for all Python subprocesses (prevents GBK crash on Chinese Windows)
$env:PYTHONUTF8 = "1"
$env:PYTHONIOENCODING = "utf-8"

# --- 3. Check web deps ---
Write-Host "[3/4] Checking web deps (fastapi, uvicorn)" -ForegroundColor Yellow
$prevEAP = $ErrorActionPreference
$ErrorActionPreference = "Continue"
$null = python -c "import fastapi, uvicorn" 2>&1
$needWeb = ($LASTEXITCODE -ne 0)
$ErrorActionPreference = $prevEAP
if ($needWeb) {
    Write-Host "      Installing web deps..." -ForegroundColor DarkYellow
    $prevEAP = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    pip install -e ".[web]" 2>&1 | Out-Host
    $ErrorActionPreference = $prevEAP
} else {
    Write-Host "      Web deps ready" -ForegroundColor Green
}

# --- 4. Launch ---
$Port = $env:MAC_WEB_PORT
if (-not $Port) { $Port = "8000" }
Write-Host "[4/4] Starting MAC Web UI -- http://127.0.0.1:$Port" -ForegroundColor Yellow
Write-Host "      Press Ctrl+C to stop`n" -ForegroundColor DarkGray

python -m multi_agent_cad.web
