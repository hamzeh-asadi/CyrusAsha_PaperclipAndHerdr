param([ValidateSet('en','fa')][string]$Language = 'en')
$ErrorActionPreference = 'Stop'
try {
    . (Join-Path $PSScriptRoot 'windows-python.ps1')
    $python = (Resolve-DashboardPython).Executable
    $app = Join-Path (Split-Path -Parent $PSScriptRoot) 'dashboard/storage_manager.py'
    & $python -B $app --lang $Language
    exit $LASTEXITCODE
} catch {
    Write-Host "[ERROR] $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}
