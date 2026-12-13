<#
.SYNOPSIS
  Backup database environment ke file di volume (/data/backups) dan salinan di host (folder state).
#>
param([Parameter(Mandatory = $true)][ValidateSet("staging", "production")][string]$Environment)
$ErrorActionPreference = "Stop"
. "$PSScriptRoot\common.ps1"

Use-Environment $Environment
$env:IMAGE_REF = Get-CurrentImage
if (-not $env:IMAGE_REF) { throw "Container $Environment tidak berjalan" }
$name = "helpdesk-{0}.db" -f (Get-Date -Format "yyyyMMdd-HHmmss")
Invoke-Compose exec -T app python -m app.dbtool backup "/data/backups/$name"
$hostDir = Join-Path $StateDir "backups\$Environment"
New-Item -ItemType Directory -Force -Path $hostDir | Out-Null
Invoke-Docker cp "$($env:COMPOSE_PROJECT_NAME)-app-1:/data/backups/$name" (Join-Path $hostDir $name)
Write-Step "Backup tersimpan: /data/backups/$name (volume) dan $hostDir\$name (host)"
Write-Output $name
