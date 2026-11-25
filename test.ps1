<#
.SYNOPSIS
    MAC environment quick test
.DESCRIPTION
    1. Activate conda env multi_agent_cad
    2. Verify core package imports
    3. Run pytest unit tests
#>

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host "`n=== MAC Environment Test ===" -ForegroundColor Cyan

# --- 1. Activate conda env ---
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

Write-Host "[1/3] Activate conda env: $EnvPrefix" -ForegroundColor Yellow
$env:Path = "$EnvPrefix;$EnvPrefix\Scripts;$env:Path"

# --- 2. Core package import check ---
Write-Host "[2/3] Verify core package imports" -ForegroundColor Yellow

$ImportScript = @"
import sys
print(f'Python: {sys.version}')
print()

packages = [
    ('build123d', 'build123d'),
    ('langgraph', 'langgraph'),
    ('langgraph_checkpoint', 'langgraph.checkpoint'),
    ('pydantic', 'pydantic'),
    ('openai', 'openai'),
    ('anthropic', 'anthropic'),
    ('trimesh', 'trimesh'),
    ('numpy', 'numpy'),
    ('scipy', 'scipy'),
    ('sklearn', 'sklearn'),
    ('rtree', 'rtree'),
]

passed = 0
failed = 0
for name, import_path in packages:
    try:
        mod = __import__(import_path, fromlist=['__version__'])
        ver = getattr(mod, '__version__', 'OK')
        print(f'  [PASS] {name:25s} {ver}')
        passed += 1
    except ImportError as e:
        print(f'  [FAIL] {name:25s} {e}')
        failed += 1

print(f'\nResult: {passed} passed, {failed} failed')
exit(1 if failed else 0)
"@

python -c $ImportScript
if ($LASTEXITCODE -ne 0) {
    Write-Host "`n[FAIL] Core package import check failed" -ForegroundColor Red
    exit 1
}

# --- 3. Run pytest ---
Write-Host "`n[3/3] Run pytest unit tests" -ForegroundColor Yellow

$TestDir = Join-Path $RepoRoot "tests"
if (Test-Path $TestDir) {
    python -m pytest $TestDir -v --tb=short
    if ($LASTEXITCODE -eq 0) {
        Write-Host "`n[PASS] pytest all passed" -ForegroundColor Green
    } else {
        Write-Host "`n[WARN] Some tests failed (LLM tests may need DASHSCOPE_API_KEY)" -ForegroundColor DarkYellow
    }
} else {
    Write-Host "  tests dir not found, skipping pytest" -ForegroundColor DarkGray
}

Write-Host "`n=== Test Complete ===" -ForegroundColor Cyan
