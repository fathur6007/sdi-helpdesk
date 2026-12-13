<#
.SYNOPSIS
  Deploy image (berdasarkan digest) ke staging atau production demo, lalu smoke test.
  Strategi: RECREATE (container lama dihentikan lalu diganti). Downtime diukur.
  Jika smoke test gagal, otomatis rollback ke image terakhir yang baik.

.EXAMPLE
  .\scripts\deploy.ps1 -Environment staging -Image ghcr.io/fathur6007/sdi-helpdesk@sha256:abc... -ExpectVersion 1.0.0 -ExpectCommit 1a2b3c4
#>
param(
    [Parameter(Mandatory = $true)][ValidateSet("staging", "production")][string]$Environment,
    [Parameter(Mandatory = $true)][string]$Image,
    [string]$ExpectVersion = "",
    [string]$ExpectCommit = "",
    [switch]$NoAutoRollback,
    # Hanya untuk drill di staging: mis. -FaultMode business_503 (SIMULASI gangguan)
    [string]$FaultMode = ""
)
$ErrorActionPreference = "Stop"
. "$PSScriptRoot\common.ps1"

Use-Environment $Environment
if ($FaultMode) {
    if ($Environment -ne "staging") { throw "Fault injection hanya boleh di staging" }
    $env:FAULT_MODE = $FaultMode
    Write-Step "PERHATIAN: SIMULASI fault aktif (FAULT_MODE=$FaultMode)"
}
$port = $env:HOST_PORT
$previous = Get-CurrentImage
Write-Step "Environment : $Environment (proyek $($env:COMPOSE_PROJECT_NAME), port $port)"
Write-Step "Image lama  : $previous"
Write-Step "Image baru  : $Image"

Write-Step "Menarik image dari registry..."
& docker pull $Image
if ($LASTEXITCODE -ne 0) { throw "docker pull gagal" }

# Recreate: compose mengganti container. Volume data TIDAK dihapus.
$env:IMAGE_REF = $Image
$sw = [System.Diagnostics.Stopwatch]::StartNew()
Invoke-Compose up -d --remove-orphans
$ready = Wait-Ready $port 90
$sw.Stop()
$downtime = [math]::Round($sw.Elapsed.TotalSeconds, 2)
Write-Step "Container siap: $ready, jendela downtime (recreate -> /ready) = $downtime detik"

$py = Get-Python
$smokeArgs = @("$RepoRoot\scripts\smoke_test.py", "--url", "http://localhost:$port")
if ($ExpectVersion) { $smokeArgs += @("--expect-version", $ExpectVersion) }
if ($ExpectCommit) { $smokeArgs += @("--expect-commit", $ExpectCommit) }
& $py @smokeArgs
$smokeOk = ($LASTEXITCODE -eq 0) -and $ready

if ($smokeOk) {
    Add-History $Environment $Image $ExpectVersion $ExpectCommit "ok" $downtime
    Write-Step "DEPLOY $Environment BERHASIL"
    exit 0
}

Add-History $Environment $Image $ExpectVersion $ExpectCommit "failed" $downtime
Write-Step "SMOKE TEST GAGAL di $Environment"
if (-not $NoAutoRollback -and $previous) {
    Write-Step "Rollback otomatis ke image sebelumnya: $previous"
    & "$PSScriptRoot\rollback.ps1" -Environment $Environment -Image $previous
}
exit 1
