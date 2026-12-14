# iSewa — Sistem Sewa iPhone (Secure Containerized Application)

Aplikasi web Python/Flask + SQLite untuk mengelola penyewaan iPhone, dikemas dengan Docker.

## Fitur dan hak akses
| Fitur | Admin | Staff |
|---|---|---|
| Dashboard operasional | ✔ | ✔ |
| Total pendapatan | ✔ | ✘ |
| Unit iPhone: lihat | ✔ | ✔ |
| Unit iPhone: tambah / ubah / hapus | ✔ | ✘ |
| Pelanggan: lihat / tambah / ubah | ✔ | ✔ (NIK disamarkan, tidak bisa diubah) |
| Pelanggan: hapus | ✔ | ✘ |
| Sewa: buat dan pengembalian | ✔ | ✔ |
| Sewa: batalkan | ✔ | ✘ |
| Kelola pengguna dan log aktivitas | ✔ | ✘ |

Role **Staff** adalah padanan role "USER" pada instruksi tugas.

## Menjalankan dengan Docker
Pastikan Docker Desktop aktif, lalu buka terminal di folder proyek.

```bash
python buat_env.py                      # membuat .env berisi secret acak
docker build -t isewa:1.0 .
docker run -d --name isewa -p 5000:5000 --env-file .env isewa:1.0
```

Buka http://localhost:5000. Username `admin` atau `staff`, password ada di file `.env`.

### Versi hardened (disarankan)
```bash
docker rm -f isewa                      # jika container di atas masih ada
docker compose up -d --build
```

## Menjalankan tanpa Docker (pengembangan)
Windows PowerShell:
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python buat_env.py
Get-Content .env | Where-Object {$_ -match '^[A-Z]'} | ForEach-Object { $k,$v = $_ -split '=',2; Set-Item "env:$k" $v }
python app.py
```
Linux/macOS: `set -a; . ./.env; set +a; python app.py`
(Gunicorn tidak berjalan native di Windows; di dalam container tidak masalah.)

Password di `.env` hanya dipakai saat database pertama kali dibuat. Untuk mengulang dari nol:
`docker compose down -v`.

## Aplikasi desktop (CustomTkinter)
Antarmuka desktop memakai database SQLite, aturan hak akses, kunci akun, dan log audit yang sama
dengan versi web, jadi data keduanya tersinkron jika menunjuk ke file database yang sama.

```bash
pip install -r requirements.txt -r requirements-gui.txt
python buat_env.py      # sekali saja, bila .env belum ada
python gui.py
```
Windows: cukup klik dua kali `jalankan_gui.bat`. Tkinter harus ikut terpasang (pada installer Python
untuk Windows sudah termasuk; di Linux: `sudo apt install python3-tk`).

Pintasan: `Ctrl+1..5` pindah halaman, `Ctrl+N` aksi utama halaman, `Ctrl+F` cari, `F5` muat ulang,
`Ctrl+L` kunci. Layar terkunci otomatis setelah 30 menit tanpa aktivitas.

Ikon dan font ada di `desktop/assets/`. Jika ingin mengubahnya: `pip install -r requirements-tools.txt`
lalu `python tools/make_assets.py`. Default database berada di `data/isewa.db`; ubah dengan
variabel lingkungan `DATABASE_PATH`.

## Pengujian
```bash
pip install -r requirements-dev.txt
python -m pytest -v
```

## Bukti untuk laporan (jalankan di komputer sendiri)
```bash
docker build -t isewa:1.0 .                  # proses build
docker images isewa                          # docker images
docker compose up -d
docker ps                                    # docker ps
docker exec isewa id                         # harus uid=10001, bukan root
docker inspect isewa --format "ReadOnly={{.HostConfig.ReadonlyRootfs}} CapDrop={{.HostConfig.CapDrop}} SecOpt={{.HostConfig.SecurityOpt}}"
docker run --rm isewa:1.0 ls -a /app         # .env tidak ada di dalam image
docker logs isewa                            # log AUDIT
docker scout cves isewa:1.0                  # vulnerability scan (jika tersedia)
```

## Struktur
```
app.py            route dan fitur
db.py             skema dan akses SQLite
security.py       authentication, RBAC, audit log, security header
templates/ static/
gui.py            pintu masuk aplikasi desktop; kodenya di desktop/
Dockerfile  docker-compose.yml  .dockerignore  .env.example
buat_env.py       pembuat secret
tests/            pengujian keamanan otomatis
screenshots/      tampilan aplikasi
laporan/          laporan BAB 1-7
```

## Upload ke GitHub
```bash
git init && git add . && git commit -m "iSewa: secure containerized application"
git branch -M main
git remote add origin <URL-repository-Anda>
git push -u origin main
```
`.env` sudah masuk `.gitignore`, jadi tidak ikut ter-upload.
