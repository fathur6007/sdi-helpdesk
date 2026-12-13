# Skrip Demo (10 menit) dan Drill

Siapkan sebelum demo: Docker Desktop *Engine running*, runner `run.cmd` terbuka, tab browser:
GitHub Actions, `http://localhost:8081/dashboard`, `http://localhost:8082/version`.

## Urutan demo
| Menit | Langkah | Yang ditunjukkan |
|---|---|---|
| 0-2 | Commit, pipeline, image digest | Tab Actions run terakhir (hijau), job summary berisi digest, `/version` staging & production menunjukkan commit sama |
| 2-4 | Transaksi + rilis v1.1.0 | Buat tiket di production; merge PR v1.1.0; staging otomatis; approve; production v1.1.0; tiket tadi masih ada |
| 4-6 | CI menolak tes gagal + drill alert & rollback | Run merah (Drill 1); dashboard ALERT lalu pulih (Drill 2) |
| 6-8 | Restore backup + benchmark | Drill 3; tabel benchmark baseline vs perbaikan |
| 8-10 | Cadangan / tanya jawab | Runbook, laporan |

## Drill 1: Pipeline gagal
1. Catat versi production: `Invoke-RestMethod http://localhost:8082/version`.
2. Buat commit berisi tes yang sengaja gagal (`tests/test_drill_fail.py`, label SIMULASI), push ke `main`.
3. Bukti: job **Lint & tes bisnis** merah; job build/deploy **skipped**; `/version` production **tidak berubah**.
4. Pulihkan: `git revert HEAD` lalu push.

## Drill 2: Gangguan setelah rilis (staging, SIMULASI 503)
1. Aktifkan fault: `.\scripts\deploy.ps1 -Environment staging -Image <image-sekarang> -FaultMode business_503 -NoAutoRollback`
   (smoke test akan gagal = deteksi; catat waktu).
2. Kirim traffic: `python scripts\bench.py --url http://localhost:8081 --path /api/tickets -n 50 -c 5 --label fault`
3. Bukti: dashboard `ALERT` (error rate 100%); log: `docker logs helpdesk-staging-app-1 2>&1 | Select-String fault_injected`.
4. Diagnosis: `/health` 200 tetapi rute bisnis 503, `/version` → `fault_mode: business_503` → penyebab konfigurasi.
5. Rollback konfigurasi: deploy ulang tanpa `-FaultMode` (config `FAULT_MODE=off`).
6. Traffic pemulihan: `python scripts\bench.py --url http://localhost:8081 --path /api/tickets -n 50 -c 5 --label recovery`
   lalu smoke test. Dashboard kembali `OK`.
7. Rollback **versi**: `.\scripts\rollback.ps1 -Environment staging` (v1.1.0 → v1.0.0), cek `/version`, lalu promosikan lagi v1.1.0.
8. Catat waktu deteksi, tindakan, verifikasi → postmortem.

## Drill 3: Pemulihan data (staging)
```powershell
.\scripts\dbtool.ps1 -Environment staging count
.\scripts\backup.ps1 -Environment staging                 # catat nama file
Invoke-RestMethod http://localhost:8081/api/tickets/3     # record ada
.\scripts\dbtool.ps1 -Environment staging delete 3        # SIMULASI kehilangan data
Invoke-RestMethod http://localhost:8081/api/tickets/3     # 404
.\scripts\restore.ps1 -Environment staging -BackupName <file>
Invoke-RestMethod http://localhost:8081/api/tickets/3     # record kembali
```

## Drill 4: Data tetap ada
```powershell
$t = Invoke-RestMethod -Method Post -ContentType application/json -Uri http://localhost:8082/api/tickets `
     -Body '{"title":"Uji data persisten","location":"Lab 1","category":"lainnya","reporter":"Fathur"}'
.\scripts\recreate.ps1 -Environment production
Invoke-RestMethod "http://localhost:8082/api/tickets/$($t.ticket.id)"   # masih ada
```

## Eksperimen kinerja
Kondisi sama: staging, data seed + 20.000 tiket sintetis, 100 request `/api/summary`, concurrency 10, laptop sama.
```powershell
.\scripts\dbtool.ps1 -Environment staging seed-bulk 20000
.\scripts\bench.ps1 -Environment staging -Label baseline-v1.0.0     # saat staging v1.0.0
# setelah staging v1.1.0 (ringkasan pakai GROUP BY + index)
.\scripts\bench.ps1 -Environment staging -Label perbaikan-v1.1.0
```
