# Run the Harbor validation matrix on Windows (PowerShell + Docker Desktop).
#   powershell -ExecutionPolicy Bypass -File scripts\run_harbor.ps1
# Requirements: Docker Desktop running, Python 3.11+, Git.
param([string]$Out = "harbor-runs")
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")

if (-not (Get-Command harbor -ErrorAction SilentlyContinue)) {
    python -m pip install "harbor==0.25.*"
}
docker info | Out-Null

Get-ChildItem -Directory tasks | ForEach-Object {
    foreach ($agent in @("nop", "oracle")) {
        Write-Host "=== $($_.Name) / $agent" -ForegroundColor Cyan
        harbor run -p $_.FullName -a $agent -k 1 -o "$Out\$($_.Name)\$agent" --no-delete -y
    }
}
python scripts\collect_rewards.py $Out
