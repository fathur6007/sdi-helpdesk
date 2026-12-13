<#
.SYNOPSIS
  Rollback VERSI: mengembalikan environment ke image (digest) terakhir yang diketahui baik.
  Tanpa -Image: diambil dari riwayat deploy (baris "ok" terakhir yang image-nya beda dari image sekarang).
  Catatan: restart image yang sama BUKAN rollback versi.
#>
param(
    [Parameter(Mandatory = $true)][ValidateSet("staging", "production")][string]$Environment,
    [string]$Image = ""
)
$ErrorActionPreference = "Stop"
. "$PSScriptRoot\common.ps1"

Use-Environment $Environment
$current = Get-CurrentImage
$version = ""
$commit = ""
if (-not $Image) {
    $good = Get-History $Environment | Where-Object { $_.result -eq "ok" -and $_.image -ne $current }
    if (-not $good) { throw "Tidak ada versi baik sebelumnya di riwayat $Environment" }
    $last = @($good)[-1]
    $Image = $last.image; $version = $last.version; $commit = $last.commit
}
Write-Step "ROLLBACK $Environment"
Write-Step "  dari : $current"
Write-Step "  ke   : $Image ($version)"
$ErrorActionPreference = "Continue"
& "$PSScriptRoot\deploy.ps1" -Environment $Environment -Image $Image -ExpectVersion $version -ExpectCommit $commit -NoAutoRollback
if ($LASTEXITCODE -ne 0) { throw "Rollback gagal, lihat runbook bagian troubleshooting" }
Write-Step "ROLLBACK SELESAI"
