# Fungsi bersama untuk skrip deploy/rollback/backup/restore.
# Kompatibel dengan Windows PowerShell 5.1 dan PowerShell 7.

$RepoRoot = Split-Path -Parent $PSScriptRoot

# Folder state di LUAR repo, supaya tidak terhapus saat runner melakukan checkout ulang.
if ($env:HELPDESK_STATE_DIR) { $StateDir = $env:HELPDESK_STATE_DIR }
else { $StateDir = Join-Path $HOME "sdi-helpdesk-state" }
New-Item -ItemType Directory -Force -Path $StateDir | Out-Null

function Write-Step($msg) { Write-Host ("[{0}] {1}" -f (Get-Date -Format "HH:mm:ss"), $msg) }

function Import-EnvFile($path) {
    if (-not (Test-Path $path)) { throw "File konfigurasi tidak ditemukan: $path" }
    foreach ($line in Get-Content $path) {
        $t = $line.Trim()
        if ($t -eq "" -or $t.StartsWith("#")) { continue }
        $i = $t.IndexOf("=")
        if ($i -lt 1) { continue }
        $name = $t.Substring(0, $i).Trim()
        $value = $t.Substring($i + 1).Trim()
        Set-Item -Path "Env:$name" -Value $value
    }
}

function Use-Environment($envName) {
    if ($envName -notin @("staging", "production")) { throw "Environment harus staging atau production" }
    Import-EnvFile (Join-Path $RepoRoot "deploy\$envName.env")
    # Secret: utamakan environment variable (dari GitHub Environment secret).
    # Jika tidak ada, baca file lokal deploy\<env>.secret.env (di-.gitignore).
    if (-not $env:SECRET_KEY) {
        $secretFile = Join-Path $RepoRoot "deploy\$envName.secret.env"
        if (Test-Path $secretFile) { Import-EnvFile $secretFile }
    }
    if (-not $env:SECRET_KEY) { throw "SECRET_KEY untuk $envName belum diatur (secret GitHub atau deploy\$envName.secret.env)" }
}

# Catatan PowerShell 5.1: bila $ErrorActionPreference = "Stop", tulisan ke stderr dari program
# native (docker) dianggap error fatal walau programnya sukses. Karena itu fungsi di bawah
# memakai "Continue" secara lokal dan memeriksa $LASTEXITCODE sendiri.

function Invoke-Docker {
    $ErrorActionPreference = "Continue"
    & docker @args
    if ($LASTEXITCODE -ne 0) { throw "docker $args gagal (exit $LASTEXITCODE)" }
}

function Invoke-Compose {
    # Menjalankan docker compose dengan file compose.yaml di root repo.
    $ErrorActionPreference = "Continue"
    & docker compose -f (Join-Path $RepoRoot "compose.yaml") @args
    if ($LASTEXITCODE -ne 0) { throw "docker compose $args gagal (exit $LASTEXITCODE)" }
}

function Get-CurrentImage {
    $ErrorActionPreference = "Continue"
    $name = "$($env:COMPOSE_PROJECT_NAME)-app-1"
    $img = & docker inspect --format "{{.Config.Image}}" $name 2>$null
    if ($LASTEXITCODE -ne 0) { return $null }
    return "$img".Trim()
}

function Wait-Ready($port, $timeoutSec = 60) {
    $deadline = (Get-Date).AddSeconds($timeoutSec)
    while ((Get-Date) -lt $deadline) {
        try {
            $r = Invoke-WebRequest -UseBasicParsing -TimeoutSec 2 -Uri "http://localhost:$port/ready"
            if ($r.StatusCode -eq 200) { return $true }
        } catch { }
        Start-Sleep -Milliseconds 250
    }
    return $false
}

function Add-History($envName, $image, $version, $commit, $result, $downtimeSec) {
    $file = Join-Path $StateDir "$envName-history.csv"
    if (-not (Test-Path $file)) { "time,environment,image,version,commit,result,downtime_sec" | Out-File -Encoding ascii $file }
    $line = "{0},{1},{2},{3},{4},{5},{6}" -f (Get-Date -Format "yyyy-MM-ddTHH:mm:ss"), $envName, $image, $version, $commit, $result, $downtimeSec
    $line | Out-File -Encoding ascii -Append $file
}

function Get-History($envName) {
    $file = Join-Path $StateDir "$envName-history.csv"
    if (-not (Test-Path $file)) { return @() }
    return @(Import-Csv $file)
}

function Get-Python {
    if (Get-Command python -ErrorAction SilentlyContinue) { return "python" }
    if (Get-Command py -ErrorAction SilentlyContinue) { return "py" }
    throw "Python tidak ditemukan"
}
