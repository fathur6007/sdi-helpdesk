<#
.SYNOPSIS
  Menjalankan benchmark sambil mencatat CPU & RAM container (docker stats).
.EXAMPLE
  .\scripts\bench.ps1 -Environment staging -Label baseline-v1.0.0
#>
param(
    [Parameter(Mandatory = $true)][ValidateSet("staging", "production")][string]$Environment,
    [Parameter(Mandatory = $true)][string]$Label,
    [int]$Requests = 100,
    [int]$Concurrency = 10,
    [string]$Path = "/api/summary"
)
$ErrorActionPreference = "Stop"
. "$PSScriptRoot\common.ps1"
Use-Environment $Environment
$container = "$($env:COMPOSE_PROJECT_NAME)-app-1"
$outDir = Join-Path $RepoRoot "evidence\benchmark"
New-Item -ItemType Directory -Force -Path $outDir | Out-Null

# Ambil sampel CPU/RAM di latar belakang selama benchmark berjalan.
$statsFile = Join-Path $outDir "$Label-stats.txt"
$job = Start-Job -ScriptBlock {
    param($c, $f)
    while ($true) { docker stats --no-stream --format "{{.CPUPerc}},{{.MemUsage}}" $c | Out-File -Append -Encoding ascii $f }
} -ArgumentList $container, $statsFile

$py = Get-Python
$ErrorActionPreference = "Continue"
& $py "$RepoRoot\scripts\bench.py" --url "http://localhost:$($env:HOST_PORT)" --path $Path -n $Requests -c $Concurrency --label $Label --out (Join-Path $outDir "$Label.json")
Stop-Job $job; Remove-Job $job
Write-Step "Sampel CPU,RAM (docker stats) selama benchmark:"
Get-Content $statsFile
