<#
.SYNOPSIS
    Stop MAC Web UI server
.DESCRIPTION
    Find and kill the process listening on port 8000
    (override via MAC_WEB_PORT env var)
#>

$ErrorActionPreference = "Stop"

$Port = $env:MAC_WEB_PORT
if (-not $Port) { $Port = "8000" }

Write-Host "`n=== Stop MAC Web UI (port $Port) ===" -ForegroundColor Cyan

$connections = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue

if (-not $connections) {
    Write-Host "No process listening on port $Port. Service may not be running." -ForegroundColor Yellow
    exit 0
}

$killed = @()
foreach ($conn in $connections) {
    $procId = $conn.OwningProcess
    if ($procId -and ($procId -notin $killed)) {
        $proc = Get-Process -Id $procId -ErrorAction SilentlyContinue
        if ($proc) {
            Write-Host "Stopping process: $($proc.ProcessName) (PID: $procId)" -ForegroundColor Yellow
            Stop-Process -Id $procId -Force
            $killed += $procId
        }
    }
}

if ($killed.Count -gt 0) {
    Write-Host "Stopped $($killed.Count) process(es)." -ForegroundColor Green
} else {
    Write-Host "No process to stop." -ForegroundColor Yellow
}
