# Runbook Operasional SDI Helpdesk

Semua perintah dijalankan dari root repo di PowerShell. `<env>` = `staging` atau `production`.
Riwayat deploy: `%USERPROFILE%\sdi-helpdesk-state\<env>-history.csv`.

## 1. Rilis
1. Naikkan versi di file `VERSION` (mis. `1.1.0`), commit lewat pull request, merge ke `main`.
2. Workflow **release**: tes → build & push image (`ghcr.io/fathur6007/sdi-helpdesk:sha-<7>` + tag versi) →
   scan + SBOM → deploy staging otomatis + smoke test.
3. Cek staging: `Invoke-RestMethod http://localhost:8081/version` (versi & commit harus sesuai).
4. Di GitHub Actions klik **Review deployments → Approve** untuk production.
5. Job production men-deploy **digest yang sama**, smoke test, lalu cek `http://localhost:8082/version`.
6. Buat tag git `vX.Y.Z` pada commit tersebut.

Deploy manual (darurat, image yang sudah ada di GHCR):
```powershell
.\scripts\deploy.ps1 -Environment staging -Image ghcr.io/fathur6007/sdi-helpdesk@sha256:<digest> -ExpectVersion 1.1.0
```

## 2. Rollback versi (image)
Gunakan bila versi baru bermasalah. Mengganti image ke **digest lain** yang terakhir diketahui baik.
```powershell
.\scripts\rollback.ps1 -Environment <env>                 # otomatis dari riwayat
.\scripts\rollback.ps1 -Environment <env> -Image <ref>    # ke image tertentu
```
Verifikasi: `/version` menunjukkan versi lama, smoke test lolos, dashboard kembali OK setelah traffic pemulihan.
Restart image yang sama **bukan** rollback versi.

## 3. Rollback konfigurasi
Bila penyebabnya konfigurasi (mis. `FAULT_MODE`), kembalikan nilai di `deploy/<env>.env` ke nilai baik
(`FAULT_MODE=off`), lalu deploy ulang image yang sedang berjalan:
```powershell
.\scripts\deploy.ps1 -Environment staging -Image (docker inspect --format "{{.Config.Image}}" helpdesk-staging-app-1)
```

## 4. Backup data
```powershell
.\scripts\backup.ps1 -Environment <env>
```
Menghasilkan `/data/backups/helpdesk-<waktu>.db` di volume dan salinan di `%USERPROFILE%\sdi-helpdesk-state\backups\<env>\`.

## 5. Restore data
Prosedur ini **berbeda** dari rollback versi: image tetap, hanya isi database yang dikembalikan.
```powershell
.\scripts\restore.ps1 -Environment <env> -BackupName helpdesk-<waktu>.db
```
Verifikasi: `Invoke-RestMethod http://localhost:<port>/api/tickets/<id>` mengembalikan record yang tadinya hilang.

## 6. Monitoring dan alert
| Metrik | Definisi |
|---|---|
| Window | 300 detik terakhir (sliding window di memori) |
| Request valid | Request rute bisnis dengan status 2xx/3xx atau 5xx. Endpoint operasional tidak dihitung |
| 4xx | Input pengguna salah, dihitung terpisah, **tidak** dianggap gangguan |
| Success rate | 2xx-3xx ÷ request valid |
| Error rate | 5xx ÷ request valid |
| P95 | Nearest-rank: urutkan durasi request valid, ambil elemen ke-⌈0,95 × n⌉ |

| Status alert | Kondisi |
|---|---|
| `STALE` | Tidak ada traffic bisnis selama 120 detik (data basi) |
| `INSUFFICIENT_DATA` | Request valid < 20 dalam window (data tidak cukup untuk menilai) |
| `ALERT` | Error rate > 5% **atau** P95 > 500 ms |
| `OK` | Selain di atas |

Ambang bisa diubah lewat environment variable `ALERT_ERROR_RATE`, `ALERT_P95_MS`, `ALERT_MIN_REQUESTS`, `STALE_AFTER_SEC`.
Metrik di memori proses hilang saat container diganti (keterbatasan yang disadari untuk aplikasi kecil).

Tracing: setiap operasi database dicatat sebagai **span** (log `event=span`) dengan `span_id`, `parent_id`, dan
`request_id` yang sama dengan log request. Ini tracing di dalam satu aplikasi, bukan tracing terdistribusi.

Melihat log satu transaksi:
```powershell
docker logs helpdesk-staging-app-1 2>&1 | Select-String "<request_id>"
```

## 7. Troubleshooting
| Gejala | Diagnosis | Tindakan |
|---|---|---|
| Job deploy menunggu "Waiting for a runner" | Runner di laptop mati | Jalankan `C:\actions-runner\run.cmd` |
| `docker pull` gagal `denied` | Belum login GHCR / package private | `docker login ghcr.io`, atau jadikan package public |
| `error during connect ... dockerDesktopLinuxEngine` | Docker Desktop belum jalan | Buka Docker Desktop, tunggu *Engine running* |
| Smoke test gagal `/ready` | Container crash / DB tidak terbaca | `docker logs <container>`; cek volume; rollback |
| Rute bisnis 503, `/health` 200 | Fault injection aktif (staging) | Cek `/version` → `fault_mode`; rollback konfigurasi (bagian 3) |
| `SECRET_KEY ... belum diatur` | Secret environment hilang | Tambah secret di GitHub Environment atau `deploy/<env>.secret.env` |
| Port 8081/8082 dipakai | Aplikasi lain memakai port | `Get-NetTCPConnection -LocalPort 8081`; hentikan prosesnya |
