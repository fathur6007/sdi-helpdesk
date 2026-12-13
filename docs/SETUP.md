# Pengaturan satu kali (GitHub + laptop)

## 1. Repository
Buat repository **publik** `sdi-helpdesk` di akun `fathur6007`, lalu push kode ini ke branch `main`.

## 2. Environment di GitHub
Settings → Environments:
- **staging**: tambahkan secret `SECRET_KEY` (string acak, mis. hasil `python -c "import secrets;print(secrets.token_hex(32))"`).
- **production**: tambahkan secret `SECRET_KEY` (string acak **lain**), lalu centang
  **Required reviewers** dan pilih `fathur6007`. Ini yang membuat promosi ke production butuh persetujuan.

## 3. Izin workflow
Settings → Actions → General:
- Workflow permissions: **Read and write permissions** (agar boleh push image ke GHCR).
- Fork pull request workflows: **Require approval for all external contributors** (runner ada di laptop pribadi).

## 4. Self-hosted runner di laptop (Windows)
Settings → Actions → Runners → **New self-hosted runner** → Windows x64. Ikuti perintah yang ditampilkan GitHub
(download, `config.cmd --url ... --token ...`), lalu jalankan:
```powershell
cd C:\actions-runner
.\run.cmd
```
Biarkan jendela ini terbuka selama deploy/demo. Runner memakai Docker Desktop di laptop yang sama,
jadi Docker Desktop harus berstatus *Engine running*.

## 5. Package GHCR
Setelah run pertama, buka Packages → `sdi-helpdesk` → Package settings → ubah visibility ke **Public**
(agar dosen bisa `docker pull`). Pastikan repository `sdi-helpdesk` punya akses ke package tersebut.

## 6. Tag rilis
Setelah versi lolos di production:
```powershell
git tag -a v1.0.0 -m "Rilis stabil v1.0.0"
git push origin v1.0.0
```
