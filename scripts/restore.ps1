<#
.SYNOPSIS
  Restore DATA dari file backup (prosedur berbeda dari rollback versi).
  Aplikasi dihentikan dulu supaya tidak ada penulisan saat restore.
.EXAMPLE
  .\scripts\restore.ps1 -Environment staging -BackupName helpdesk-20261214-101500.db
#>
param(
    [Parameter(Mandatory = $true)][ValidateSet("staging", "production")][string]$Environment,
    [Parameter(Mandatory = $true)][string]$BackupName
)
$ErrorActionPreference = "Stop"
. "$PSScriptRoot\common.ps1"

Use-Environment $Environment
$env:IMAGE_REF = Get-CurrentImage
if (-not $env:IMAGE_REF) { throw "Container $Environment tidak ditemukan" }
$sw = [System.Diagnostics.Stopwatch]::StartNew()
Write-Step "Menghentikan aplikasi $Environment"
Invoke-Compose stop app
Write-Step "Restore /data/backups/$BackupName"
Invoke-Compose run --rm --no-deps -T app python -m app.dbtool restore "/data/backups/$BackupName"
Invoke-Compose start app
$ready = Wait-Ready $env:HOST_PORT 60
$sw.Stop()
Write-Step ("Restore selesai, aplikasi siap: {0}, durasi {1:N1} detik" -f $ready, $sw.Elapsed.TotalSeconds)
