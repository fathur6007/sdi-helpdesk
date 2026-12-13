<#
.SYNOPSIS
  Drill "data tetap ada": membuat ulang container TANPA menghapus volume.
#>
param([Parameter(Mandatory = $true)][ValidateSet("staging", "production")][string]$Environment)
$ErrorActionPreference = "Continue"
. "$PSScriptRoot\common.ps1"
Use-Environment $Environment
$env:IMAGE_REF = Get-CurrentImage
$before = & docker inspect --format "{{.Id}}" "$($env:COMPOSE_PROJECT_NAME)-app-1"
Invoke-Compose up -d --force-recreate
$ok = Wait-Ready $env:HOST_PORT 60
$after = & docker inspect --format "{{.Id}}" "$($env:COMPOSE_PROJECT_NAME)-app-1"
Write-Step "Container lama: $($before.Substring(0,12))  baru: $($after.Substring(0,12))  siap: $ok"
Write-Step "Volume tidak dihapus: $(docker volume ls --format '{{.Name}}' | Select-String $env:COMPOSE_PROJECT_NAME)"
