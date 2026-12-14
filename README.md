# SDI Helpdesk Fasilitas

Final Project mata kuliah **Software Deployment and Implementation (TI247010)**, FTI Perbanas Institute.
Tema 5: **Helpdesk fasilitas**. Dikerjakan oleh **Fathur Rahman (2314000027)**, individu.

Aplikasi sengaja dibuat kecil. Fokusnya adalah **proses rilis**: aplikasi dibangun, dirilis, dipantau,
dan dipulihkan secara otomatis dan bisa diulang.

| Fitur bisnis | Cara |
|---|---|
| Buat tiket | Layar **Buat Tiket** atau `POST /api/tickets` |
| Ubah status (baru → dikerjakan → selesai) | Tombol di **Daftar Tiket** atau `PATCH /api/tickets/<id>/status` |
| Lihat ringkasan tiket per status | Layar **Ringkasan** atau `GET /api/summary` |

Aturan bisnis: status hanya boleh **maju satu langkah**. Tiket yang sudah `selesai` tidak bisa diubah (HTTP 409).
Data awal berupa 4 tiket sintetis (seed).

## Arsitektur

```mermaid
flowchart LR
  dev[Push ke GitHub] --> ci[GitHub Actions: lint + pytest]
  ci -->|lulus| build[Build image + push GHCR<br/>tag sha-xxxxxxx dan versi, digest dicatat]
  build --> scan[Trivy scan + SBOM]
  build --> stg[Self-hosted runner di laptop<br/>deploy staging :8081 + smoke test]
  stg -->|persetujuan manual| prod[deploy production demo :8082<br/>DIGEST SAMA + smoke test]
  subgraph Laptop - Docker Desktop
    stgc[(helpdesk-staging<br/>volume data sendiri)]
    prodc[(helpdesk-production<br/>volume data sendiri)]
  end
  stg --> stgc
  prod --> prodc
```

Satu container berisi Flask + Gunicorn (1 proses, 8 thread) dan SQLite di volume `/data`.

| | Staging | Production demo |
|---|---|---|
| Nama proyek Compose | `helpdesk-staging` | `helpdesk-production` |
| Port | 8081 | 8082 |
| Volume data | `helpdesk-staging_data` | `helpdesk-production_data` |
| Secret `SECRET_KEY` | secret environment GitHub `staging` | secret environment GitHub `production` |
| Fault injection | boleh (simulasi) | selalu mati |

## Endpoint operasional

| Endpoint | Fungsi |
|---|---|
| `/health` | Proses hidup |
| `/ready` | Database bisa dipakai |
| `/version` | Versi, commit, environment |
| `/metrics` | Metrik format Prometheus (teks) |
| `/api/metrics` | Metrik JSON: request valid, 4xx, 5xx, success rate, P95, status alert |
| `/dashboard` | Dashboard sederhana (refresh tiap 3 detik) |

Setiap respons membawa header `X-Request-ID`. Log berformat JSON (satu baris per request dan per span).
Lihat [docs/RUNBOOK.md](docs/RUNBOOK.md) untuk definisi metrik dan alert.

## Prasyarat

- Windows 10/11 dengan **Docker Desktop** (Engine running), **Git**, **Python 3.10+**
- Akun GitHub, repository publik `sdi-helpdesk`
- Untuk deployment otomatis: **GitHub self-hosted runner** terpasang di laptop yang sama dengan Docker

## Dari clone sampai berjalan

### A. Jalankan tes di laptop (tanpa Docker)
```powershell
git clone https://github.com/fathur6007/sdi-helpdesk.git
cd sdi-helpdesk
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
pytest -v
```

### B. Jalankan aplikasi dengan Docker (image dari GHCR, tanpa build)
Package `ghcr.io/fathur6007/sdi-helpdesk` bersifat publik, jadi tidak perlu login. Jalankan dari folder hasil clone:
```powershell
Set-ExecutionPolicy -Scope Process Bypass -Force          # izinkan skrip .ps1 hanya di jendela ini
Copy-Item .env.example deploy\staging.secret.env           # lalu ganti nilai SECRET_KEY dengan string acak
.\scripts\deploy.ps1 -Environment staging -Image ghcr.io/fathur6007/sdi-helpdesk:1.1.0 -ExpectVersion 1.1.0
Invoke-RestMethod http://localhost:8081/version            # version 1.1.0, environment staging
# buka http://localhost:8081 (aplikasi) dan http://localhost:8081/dashboard
```
`deploy.ps1` menarik image, menjalankan container lewat Compose (port 8081, volume `helpdesk-staging_data`),
mengukur downtime, lalu menjalankan smoke test. Production demo sama, dengan `deploy\production.secret.env`
dan `-Environment production` (port 8082). Menghentikan: `docker stop helpdesk-staging-app-1`
(container dan volume data tetap ada; nyalakan lagi dengan `docker start helpdesk-staging-app-1`).

### B2. Build image sendiri dari source (opsional)
```powershell
docker build -t sdi-helpdesk:local --build-arg APP_VERSION=local --build-arg GIT_SHA=$(git rev-parse HEAD) .
$env:IMAGE_REF="sdi-helpdesk:local"; $env:APP_ENV="staging"; $env:HOST_PORT="8090"; $env:SECRET_KEY="ganti-string-acak"
docker compose -p helpdesk-local up -d
Invoke-RestMethod http://localhost:8090/version            # version local
```
(`deploy.ps1` selalu melakukan `docker pull`, sehingga untuk image hasil build lokal dipakai Compose langsung.)

### C. Pipeline otomatis (cara yang dinilai)
1. Push ke `main` → workflow **release** berjalan: tes → build & push GHCR → scan + SBOM → deploy staging.
2. Buka tab **Actions**, job **Promosi ke production demo** menunggu persetujuan → klik **Review deployments → Approve**.
3. Job production men-deploy **digest yang sama** lalu menjalankan smoke test.

Pengaturan satu kali di GitHub (lihat [docs/SETUP.md](docs/SETUP.md)): environment `staging` dan `production`
(production dengan *required reviewer*), secret `SECRET_KEY` di masing-masing environment, dan self-hosted runner.

## Skrip operasional (PowerShell, folder `scripts/`)

| Skrip | Fungsi |
|---|---|
| `deploy.ps1` | Deploy image (digest) ke staging/production, ukur downtime, smoke test, rollback otomatis bila gagal |
| `rollback.ps1` | Rollback **versi** ke image baik terakhir dari riwayat deploy |
| `backup.ps1` | Backup database (SQLite online backup) |
| `restore.ps1` | Restore **data** dari file backup |
| `bench.ps1` / `bench.py` | Eksperimen kinerja 100 request + CPU/RAM |
| `smoke_test.py` | Cek versi + satu transaksi bisnis |

Riwayat deploy disimpan di `%USERPROFILE%\sdi-helpdesk-state\<env>-history.csv` (di luar repo).

## Strategi rilis

**Recreate**: container lama dihentikan lalu diganti container baru dengan image baru. Ada downtime singkat yang
diukur oleh `deploy.ps1` (waktu dari recreate sampai `/ready` = 200) dan dicatat di riwayat deploy.
Alasan: satu laptop, satu volume SQLite (tidak aman ditulis dua container sekaligus), dan sederhana untuk dijelaskan.
Tidak ada klaim zero downtime.

## Keamanan

- Container berjalan sebagai user non-root (`appuser`, uid 10001), dengan batas CPU 1 dan RAM 256 MB.
- Tidak ada secret di repo. `.env.example` hanya placeholder; `*.secret.env` di-`.gitignore`.
- Hasil scan Trivy dan SBOM CycloneDX tersedia sebagai artifact `release-evidence` di setiap run workflow.
- Job deploy hanya berjalan pada push ke `main` (bukan pull request dari fork), karena runner ada di laptop pribadi.

## Dokumen
- [docs/SETUP.md](docs/SETUP.md): pengaturan GitHub dan runner
- [docs/RUNBOOK.md](docs/RUNBOOK.md): rilis, rollback, backup, restore, troubleshooting, alert
- [docs/DEMO.md](docs/DEMO.md): skrip demo 10 menit dan drill
- [docs/AI_USAGE.md](docs/AI_USAGE.md): catatan penggunaan AI

## Lisensi
MIT, lihat [LICENSE](LICENSE).
