<#
.SYNOPSIS
  Menjalankan app.dbtool di dalam container environment. Contoh:
  .\scripts\dbtool.ps1 -Environment staging count
  .\scripts\dbtool.ps1 -Environment staging delete 3
  .\scripts\dbtool.ps1 -Environment staging seed-bulk 3000
#>
param(
    [Parameter(Mandatory = $true)][ValidateSet("staging", "production")][string]$Environment,
    [Parameter(ValueFromRemainingArguments = $true)][string[]]$Rest
)
$ErrorActionPreference = "Stop"
. "$PSScriptRoot\common.ps1"
Use-Environment $Environment
$env:IMAGE_REF = Get-CurrentImage
Invoke-Compose exec -T app python -m app.dbtool @Rest
