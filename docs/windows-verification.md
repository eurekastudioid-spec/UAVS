# Verifikasi Windows, Tauri, Docker, dan PostgreSQL

Dokumen ini berisi checklist dan langkah untuk memverifikasi aplikasi di mesin Windows 10/11
64-bit. Semua fitur sebelumnya hanya diuji di VM Linux, jadi setiap langkah di sini adalah
**belum terverifikasi**. Tandai setiap kotak setelah hasilnya terlihat langsung. Bila gagal,
catat pesan error dan perintah yang gagal di tabel bukti di bagian akhir.

Semua perintah PowerShell di dokumen ini dijalankan dari **root repo**, kecuali disebut lain.
Di PowerShell, `curl` adalah alias untuk `Invoke-WebRequest`; selalu tulis `curl.exe` untuk
perintah HTTP di dokumen ini.

## 0. Persiapan mesin

Siapkan mesin Windows 10/11 64-bit dengan:

- [ ] Node.js 22 atau lebih baru dan npm (`node -v`, `npm -v`).
- [ ] Python 3.12. Pastikan perintah `python` menjalankan Python 3.12, bukan alias Microsoft
      Store (`python --version`). Bila ada, `py -3.12 --version` juga bisa dipakai.
- [ ] Git (`git --version`).
- [ ] Rust melalui rustup (channel stable: `rustc --version`, `cargo --version`) dan **Visual
      Studio Build Tools** dengan beban kerja "Desktop development with C++". Ini syarat
      kompilasi Tauri.
- [ ] WebView2 (sudah ada di Windows 10/11 yang diperbarui; cek di
      `C:\Program Files (x86)\Microsoft\EdgeWebView\Application`).
- [ ] Docker Desktop dengan WSL 2 aktif (Linux containers), dan `docker compose version` bekerja.
      Sisakan ruang disk sekitar 10 GB untuk image dan hasil build Rust.
- [ ] FFmpeg dan FFprobe asli untuk Windows (misalnya build BtbN atau gyan.dev). Ekstrak ke folder
      tanpa spasi bila bisa, misalnya `C:\ffmpeg\bin`, lalu tambahkan folder itu ke `PATH`
      Windows. Buka PowerShell baru lalu cek `where.exe ffmpeg` dan `where.exe ffprobe`.
      Bila tidak ingin mengubah `PATH`, catat path lengkap keduanya dan set `FFMPEG_PATH` serta
      `FFPROBE_PATH` di `.env` (lihat bagian 1). Pakai tanda kutip di `.env` bila path berisi
      spasi, contoh `FFPROBE_PATH="C:\Program Files\ffmpeg\bin\ffprobe.exe"`.
- [ ] Port `3000`, `3001`, `5432`, `6379`, dan `8000` bebas. Matikan service PostgreSQL lokal
      sementara bila service itu memakai port 5432.
- [ ] Materi uji nyata: satu folder berisi 1–2 file video pendek (MP4), 1–2 gambar (PNG/JPG),
      dan 1–2 file audio (MP3/WAV), semuanya di path yang mengandung spasi, misalnya
      `D:\Bahan Uji\Video Klip`.
- [ ] Koneksi internet untuk `npm install`, `cargo build` pertama kali, unduhan image Docker,
      dan unduhan tool NSIS saat build installer.

Catat versi alat di tabel bukti (Node, Python, Rust, Cargo, Docker, Compose, PostgreSQL, FFmpeg).

## 1. Persiapan backend dan web di Windows

- [ ] Bila PowerShell menolak skrip:
      `Set-ExecutionPolicy -Scope Process Bypass`.
- [ ] `.\scripts\setup.ps1`. Skrip membuat `.venv`, memasang dependensi Python dan JavaScript,
      menyalin `.env`, dan menjalankan migrasi SQLite.
- [ ] Cek `.env`: `DATABASE_URL=sqlite:///./data/satset.db`, `APP_ENV=development`,
      `CORS_ORIGINS` memuat `http://localhost:1420`, `http://127.0.0.1:1420`,
      `http://tauri.localhost`, `https://tauri.localhost`, dan `tauri://localhost`.
- [ ] `.\.venv\Scripts\Activate.ps1`. Semua perintah Python dan pytest di bawah memakai venv ini.
- [ ] Cek biner: `ffmpeg -version` dan `ffprobe -version`. Bila gagal, perbaiki `PATH` atau isi
      `FFMPEG_PATH` dan `FFPROBE_PATH` di `.env` (path absolut). Restart backend setelah mengubah
      `.env`.

Perintah cek cepat (catat semua hasil):

- [ ] `python -m alembic -c backend\alembic.ini upgrade head` selesai tanpa error.
- [ ] `python -m pytest backend\tests -q` lulus. Catatan: di Windows, tes yang memakai skrip
      `ffprobe` palsu di-skip (skrip itu khusus POSIX), dan tes lingkungan bersih di
      `test_container_checks.py` lulus hanya bila `ffmpeg`/`ffprobe` ada di `PATH`. Catat jumlah
      lulus, gagal, dan skip. Bagian yang di-skip harus diuji manual di bagian 3.
- [ ] `python -m ruff check backend engine` bersih.
- [ ] `npm run typecheck` lulus.
- [ ] `npm run test:js` lulus.
- [ ] `npm run build` lulus (web, admin, desktop UI). Peringatan ukuran chunk boleh dicatat.

## 2. Backend dan web di Windows (SQLite)

- [ ] Jalankan `npm run dev` di PowerShell dengan venv aktif.
- [ ] `http://127.0.0.1:8000/api/v1/health` mengembalikan `status: ok`, `database.dialect: sqlite`,
      dan `schema_revision` tidak kosong.
- [ ] `http://localhost:3000` terbuka. Halaman Dashboard menampilkan status backend nyata.
- [ ] Buat proyek baru di Project Manager.
- [ ] Pindai folder bahan uji. Path dengan spasi harus diterima. Thumbnail gambar dan video muncul.
      Bila file video ditandai tidak valid, periksa FFmpeg (lihat bagian 7).
- [ ] Buat preset playlist dan timeline L1–L4.
- [ ] Pilih encoder `auto`, jalankan satu render job. Tunggu sampai `completed`. Buka file hasil di
      pemutar video Windows dan cek durasi serta suara.
- [ ] Jalankan batch L1–L4. Cek status batch `completed` dan semua job selesai.
- [ ] Tambah overlay logo di Visual Studio, render ulang, dan pastikan logo tampak di video.
- [ ] Batalkan satu render job yang sedang berjalan. Status harus `cancelled` dan tidak ada proses
      `ffmpeg.exe` tersisa di Task Manager.
- [ ] Uji watchdog: set `RENDER_STALL_TIMEOUT_SECONDS=5` di `.env`, jalankan backend, lalu mulai
      render video yang cukup panjang. Ini sulit dipicu dengan FFmpeg normal; bila tidak ada
      kesempatan macet, cukup catat "tidak terpicu" dan andalkan tes pytest. Jangan klaim lulus
      tanpa bukti. Kembalikan nilai ke `120` atau hapus setelah selesai. Restart backend setelah
      mengubah `.env`.
- [ ] Uji pemulihan: mulai render panjang, matikan backend paksa (Ctrl+C atau tutup terminal), lalu
      jalankan lagi. Job yang tadi `running` harus menjadi `failed` dengan log, dan job `queued`
      lokal harus masuk antrean ulang.
- [ ] Register akun di Settings, login, logout. Setelah logout, token lama harus ditolak.
- [ ] Buat file `apps\admin\.env` berisi secret acak yang berbeda dari backend:
      `python -c "import secrets; print('AUTH_SECRET=' + secrets.token_urlsafe(48))" | Set-Content -Encoding ascii apps\admin\.env`.
      Lalu jalankan `npm run dev:admin` dan buka `http://localhost:3001`.
- [ ] Buat superadmin dari **root repo** (penting: dari sini `.env` relatif SQLite menunjuk
      database yang sama dengan backend):
      `$env:PYTHONPATH = (Join-Path $PWD 'backend'); python -m app.cli create-admin --email admin@example.com --password "rahasia123" --name Admin`.
      Jangan jalankan dari folder `backend`, karena `sqlite:///./data/satset.db` akan menunjuk
      `backend\data\satset.db` yang kosong.
- [ ] Login di Admin Dashboard dan cek organisasi, lisensi, pengguna, perangkat, audit log.

## 3. Desktop Tauri di Windows

Jalankan backend lebih dulu (`npm run dev:api`) di terminal terpisah dari root repo, dengan venv
aktif.

- [ ] `where.exe ffmpeg` dan `where.exe ffprobe` menemukan biner. Desktop memanggil `ffmpeg` dari
      `PATH`, dan backend memvalidasi hasil unggahan dengan `ffprobe` dari `PATH` atau
      `FFPROBE_PATH`.
- [ ] `npm run dev:desktop`. Kompilasi Rust pertama kali lama; tunggu sampai jendela muncul.
- [ ] Jendela menampilkan badge **Tauri Runtime**, bukan "Mode Browser".
- [ ] Kartu "Koneksi backend" menampilkan "Sehat" dan data health nyata.
- [ ] Tombol "Pilih folder bahan" membuka dialog folder bawaan Windows. Pilih folder bahan uji.
      Path lengkap muncul. Batal di dialog tidak menghasilkan error.
- [ ] Ini jendela native Windows, bukan tab browser.
- [ ] Status agen perangkat berubah menjadi `online`, dan perangkat muncul di Admin Dashboard
      (tab Perangkat) dengan platform `windows`.
- [ ] Lisensi perangkat tervalidasi (tampil di kartu bawah). Untuk menguji blokir lisensi, cabut
      lisensi di Admin Dashboard, tunggu satu heartbeat (15 detik), lalu coba kirim render hibrida.
      Render harus ditolak dengan pesan lisensi.
- [ ] Tutup backend, tunggu sekitar 30 detik, pastikan agen memakai masa tenggang offline 72 jam
      bila lisensi sebelumnya valid. Nyalakan backend lagi.
- [ ] Uji hybrid render: di web Render Queue, pilih perangkat Windows (`deviceId`), buat render job
      untuk proyek uji. Desktop mengambil perintah, mengunduh aset, menjalankan FFmpeg lokal,
      mengunggah hasil, dan job menjadi `completed`.
      **Titik rawan yang harus dibuktikan:** `deviceAgent.ts` memanggil `ffmpeg` tanpa path
      lengkap, jadi `ffmpeg.exe` wajib ada di `PATH` Windows. Backend juga memvalidasi hasil
      unggahan dengan FFprobe; pastikan `where.exe ffprobe` menemukan biner atau set `FFPROBE_PATH`
      di `.env` lalu restart backend. Bila salah satu gagal, catat pesannya.
- [ ] Cek folder sementara hasil render hibrida (`%TEMP%\satset-render-<commandId>`) dan pastikan
      file `output.mp4` ada serta bisa diputar.
- [ ] Build installer: `npm run build:desktop`. Cari installer NSIS di
      `apps\desktop\src-tauri\target\release\bundle\nsis\`.
- [ ] Pasang installer di mesin yang sama (atau mesin Windows lain tanpa Node/Rust), jalankan dari
      Start Menu, lalu ulangi cek jendela, health, dialog folder, dan heartbeat perangkat.
- [ ] Catat ukuran installer dan waktu build.

## 4. Docker Compose (PostgreSQL + Redis + backend + web)

Jalankan dari root repo di PowerShell. Docker Desktop harus aktif dengan Linux containers.

Buat file env khusus Compose, `infrastructure\.env.docker` (pola `.env.*` diabaikan Git). Jangan
pakai karakter `@`, `:`, `/`, `#`, atau `%` di password karena password dimasukkan ke URL
PostgreSQL. Contoh perintah pembuatan:

```powershell
$pw = python -c "import secrets; print(secrets.token_urlsafe(18))"
$auth = python -c "import secrets; print(secrets.token_urlsafe(48))"
@"
POSTGRES_DB=satset
POSTGRES_USER=satset
POSTGRES_PASSWORD=$pw
AUTH_SECRET=$auth
APP_ENV=development
AUTH_REQUIRED=false
"@ | Set-Content -Encoding ascii infrastructure\.env.docker
```

Lalu definisikan helper di PowerShell yang sama (setiap terminal baru perlu mendefinisikannya
lagi):

```powershell
function dc { docker compose --env-file infrastructure\.env.docker -f infrastructure\docker-compose.yml @args }
```

Langkah:

- [ ] `dc config` selesai tanpa error dan menampilkan nilai dari `infrastructure\.env.docker`.
- [ ] `dc up --build -d`. Build pertama mengunduh image dan paket `ffmpeg` Debian; tunggu sampai
      selesai.
- [ ] `dc ps`: `db` dan `redis` sehat, `backend` sehat, `web` berjalan. Bila `db` tidak sehat,
      cek port 5432 (lihat bagian 7).
- [ ] `dc logs backend`: migrasi Alembic berjalan sampai `head`, uvicorn mendengar di port 8000,
      tidak ada traceback.
- [ ] `http://127.0.0.1:8000/api/v1/health`: `database.dialect: postgresql`, `connected: true`,
      `schema_revision` sama dengan `head` di container.
- [ ] `http://localhost:3000`: web dimuat lewat nginx, dan panggilan `/api/v1/...` diteruskan ke
      backend. Cek di DevTools bahwa tidak ada error CORS.
- [ ] Cek biner di container (perhatikan tanda kutip tunggal PowerShell):
      `dc exec backend sh -c 'which ffmpeg ffprobe && ffmpeg -version | head -1 && ffprobe -version | head -1'`.
      Image backend memasang paket `ffmpeg` Debian sehingga `/usr/bin/ffmpeg` dan `/usr/bin/ffprobe`
      tersedia, dan build gagal lebih awal bila salah satunya hilang.
- [ ] Jalankan tes cek container di mesin Windows (venv aktif, dari root repo):
      `python -m pytest backend\tests\test_container_checks.py -q -rs`.
      Tes Dockerfile dan dua tes lingkungan bersih harus lulus; tes dengan `ffprobe` palsu
      di-skip di Windows. Jangan jalankan tes ini di dalam container backend: `backend.Dockerfile`
      tidak disalin ke image dan `pytest` tidak dipasang di image.
- [ ] Salin bahan uji ke container supaya bisa dipindai dari web:
      `dc cp "D:\Bahan Uji\Video Klip" backend:/app/data/bahan-uji`.
- [ ] Buat proyek di web, pindai folder `/app/data/bahan-uji` (visual dan audio), buat playlist dan
      timeline, lalu jalankan satu render lokal. Render job selesai dan file ada di volume
      `backenddata`.
- [ ] Daftarkan perangkat uji untuk unggahan hybrid lewat API:
      `$reg = curl.exe -s -X POST http://127.0.0.1:8000/api/v1/devices/register -H "Content-Type: application/json" -d '{"name":"docker-test","fingerprint":"docker-test-1","platform":"linux"}' | ConvertFrom-Json; $deviceId = $reg.device.id; $token = $reg.deviceToken; $deviceId; $token`.
      Simpan `$deviceId` dan `$token` selama sesi PowerShell ini.
- [ ] Di web Render Queue, buat render job untuk proyek uji dengan perangkat `docker-test`, lalu
      ambil perintah pending:
      `$cmd = curl.exe -s "http://127.0.0.1:8000/api/v1/devices/$deviceId/commands?status=pending" -H "X-Device-Token: $token" | ConvertFrom-Json; $commandId = $cmd[0].id; $commandId`.
- [ ] Unggah MP4 nyata sebagai output perintah:
      `curl.exe -s -X POST "http://127.0.0.1:8000/api/v1/devices/$deviceId/commands/$commandId/output" -H "X-Device-Token: $token" -H "Content-Type: application/octet-stream" --data-binary "@D:\Bahan Uji\Video Klip\klip1.mp4"`.
      Respons harus berisi `outputPath`, `duration`, dan `videoCodec`. Respons 503 berarti FFprobe
      tidak ditemukan; 422 berarti file ditolak validasi.
- [ ] Laporkan hasil perintah dan cek job menjadi `completed`:
      `curl.exe -s -X POST "http://127.0.0.1:8000/api/v1/devices/$deviceId/commands/$commandId/result" -H "X-Device-Token: $token" -H "Content-Type: application/json" -d '{"status":"succeeded","progress":100}'`.
- [ ] Jalankan `dc restart backend`, lalu cek job dan file di `dc exec backend ls /app/data/renders`
      masih ada.
- [ ] Restart seluruh stack dengan `dc down` lalu `dc up -d` **tanpa** `-v`; data PostgreSQL dan
      file render harus tetap ada karena volume `pgdata` dan `backenddata`.
- [ ] Uji autentikasi di Compose: ubah `APP_ENV=production` di `infrastructure\.env.docker`, jalankan
      `dc up -d --force-recreate backend`, lalu
      `curl.exe -i http://127.0.0.1:8000/api/v1/projects` harus membalas HTTP 401 tanpa Bearer
      token. Setelah selesai, kembalikan `APP_ENV=development` dan jalankan
      `dc up -d --force-recreate backend` lagi.
- [ ] `dc down` setelah selesai (tambahkan `-v` hanya bila ingin menghapus data uji).

Catatan: `dc down` menghentikan container `db`. Bagian 5 bisa memakai container `db` itu lagi
tanpa menghapus volume.

## 5. PostgreSQL di luar Docker

Gunakan ini untuk memisahkan masalah PostgreSQL dari masalah Docker. Cara termudah: pakai
container `db` dari Compose (tanpa backend/web Compose), lalu jalankan backend lokal di Windows.

- [ ] Dari root repo dengan helper `dc` dan `infrastructure\.env.docker` yang sama:
      `dc up -d db`.
- [ ] Buat database uji terpisah:
      `dc exec db psql -U satset -d postgres -c "CREATE DATABASE satset_verify;"`.
      Ganti `satset` bila `POSTGRES_USER` di env file berbeda. User dan password tetap memakai
      nilai di `infrastructure\.env.docker`.
- [ ] Hentikan backend dan web Compose supaya port 8000 dan 3000 bebas:
      `dc stop backend web`.
- [ ] Backup `.env` SQLite, lalu set `DATABASE_URL` di `.env` root:
      `Copy-Item .env .env.sqlite` dan
      `DATABASE_URL=postgresql+psycopg://satset:<POSTGRES_PASSWORD>@localhost:5432/satset_verify`.
      Nilai `<POSTGRES_PASSWORD>` harus sama dengan `infrastructure\.env.docker`. Compose tidak
      membaca `DATABASE_URL` dari `.env` root, jadi container `db` tidak terpengaruh.
- [ ] `python -m alembic -c backend\alembic.ini upgrade head` dari nol. Harus selesai tanpa error.
- [ ] `python -m alembic -c backend\alembic.ini current` menunjukkan `head`.
- [ ] Jalankan `npm run dev:api` dan buka `/api/v1/health`. Pastikan `dialect: postgresql`,
      `connected: true`, revisi `head`.
- [ ] Ulangi alur inti: register, login, buat proyek, simpan konfigurasi (riwayat versi), pindai
      aset, playlist, timeline L1–L4, render, batch, overlay, lirik, dan YouTube status. Semua data
      harus bertahan setelah backend di-restart (Ctrl+C lalu `npm run dev:api` lagi).
- [ ] Uji downgrade dan upgrade ulang **hanya di database uji kosong**:
      `python -m alembic -c backend\alembic.ini downgrade base` lalu
      `python -m alembic -c backend\alembic.ini upgrade head`.
- [ ] Cek isolasi organisasi dan batas kuota lisensi berjalan di PostgreSQL seperti di SQLite.
- [ ] Setelah selesai, kembalikan `.env`:
      `Copy-Item .env.sqlite .env -Force`. Jalankan `dc up -d backend web` bila ingin memakai
      Compose lagi.

Bila memakai PostgreSQL 17 lokal (bukan container), buat user dan database lewat `psql` sebagai
superuser, lalu sesuaikan `DATABASE_URL` dan password. Jangan menebak password; cek
`pg_hba.conf` bila koneksi ditolak.

## 6. Titik rawan yang sudah diketahui

Periksa ini secara khusus; jangan anggap lulus tanpa bukti:

- Image Docker backend memasang paket Debian `ffmpeg` (`/usr/bin/ffmpeg` dan `/usr/bin/ffprobe`),
  dan build menjalankan `ffmpeg -version` serta `ffprobe -version` sebagai pemeriksaan. Render
  lokal di container memakai binary `imageio-ffmpeg` bila `FFMPEG_PATH` kosong, sedangkan validasi
  output hybrid memakai `/usr/bin/ffprobe` dari `PATH`. Image ini belum pernah di-build di VM
  pengembangan karena Docker tidak tersedia; buktikan lewat langkah bagian 4.
- Image backend tidak berisi `pytest` dan `infrastructure/backend.Dockerfile`; jangan menjalankan
  tes backend di dalam container tanpa memasang pytest.
- Container backend tidak melihat folder Windows. Salin bahan uji dengan `dc cp` atau tambahkan
  bind mount sendiri.
- Di Windows, `ffprobe` tidak disertakan `imageio-ffmpeg`. Pastikan `ffprobe.exe` ada di `PATH`
  atau set `FFPROBE_PATH`; desktop hybrid juga memanggil `ffmpeg` dari `PATH`, bukan dari
  `FFMPEG_PATH` backend.
- `curl` di PowerShell adalah alias `Invoke-WebRequest`; perintah di dokumen ini memakai `curl.exe`.
- Password PostgreSQL di URL `DATABASE_URL` harus aman untuk URL (tanpa `@ : / # %`). Gunakan
  `secrets.token_urlsafe`.
- `DATABASE_URL=sqlite:///./data/satset.db` relatif terhadap folder kerja. Jalankan backend,
  Alembic, dan CLI dari root repo. Menjalankan `python -m app.cli` dari folder `backend` membuat
  database SQLite lain yang kosong.
- `.env` dibaca saat backend mulai; restart backend setelah mengubah nilainya.
- `CORS_ORIGINS` harus memuat origin Tauri. Di build rilis Windows originnya
  `http://tauri.localhost` atau `https://tauri.localhost`; di dev `http://localhost:1420`.
- Path Windows dengan spasi dan backslash dipakai di `build_command` FFmpeg, folder output, dan
  folder sementara desktop.
- `.env.example` untuk PostgreSQL memakai password `satset`, berbeda dari default Compose
  `satset_local_dev`. Dokumen ini memakai `infrastructure\.env.docker` agar tidak tertukar.
- Watchdog heartbeat hanya teruji di Linux. Uji manual di Windows sulit dipicu; tes pytest di
  Windows harus lulus dan itu menjadi bukti utama.
- Di Windows, `test_devices_api.py` dan tes `ffprobe` palsu lain di-skip, jadi unggahan hybrid
  harus diuji manual. `test_container_checks.py` di Windows hanya menjalankan tes Dockerfile dan
  dua tes biner lingkungan bersih (bila `ffmpeg`/`ffprobe` ada di `PATH`).
- Build installer NSIS mengunduh tool tambahan saat pertama kali; butuh internet.

## 7. Pemecahan masalah singkat

- Backend menandai semua video tidak valid: set `FFMPEG_PATH` ke `ffmpeg.exe` lengkap di `.env`,
  atau pasang FFmpeg di `PATH`. Restart backend.
- Render lokal jalan tetapi validasi hybrid gagal di Windows: set `FFPROBE_PATH` ke `ffprobe.exe`
  lengkap. Di Docker, jalankan `dc up --build -d` ulang bila `ffprobe` tidak ditemukan.
- `curl` di PowerShell membalas error parameter: pakai `curl.exe`, bukan `curl`.
- Container `db` gagal start karena port 5432 terpakai: hentikan service PostgreSQL Windows
  (`Get-Service *postgres*`) sementara, atau ubah port bind di Compose.
- Backend lokal gagal start karena port 8000 terpakai: hentikan container Compose
  (`dc stop backend web`).
- Admin Dashboard menolak start: isi `apps\admin\.env` dengan `AUTH_SECRET` yang berbeda dari
  backend.
- Desktop tidak terhubung ke backend: pastikan backend di `127.0.0.1:8000`, cek `CORS_ORIGINS`,
  dan lihat DevTools jendela Tauri bila perlu.
- `npm run dev:desktop` gagal kompilasi: pastikan Rust stable dan MSVC Build Tools terpasang, lalu
  jalankan dari "x64 Native Tools Command Prompt" bila linker tidak ditemukan.
- Docker Compose gagal build web: pastikan `package-lock.json` ada di root dan Docker Desktop
  berjalan dengan WSL 2.
- PostgreSQL menolak koneksi: cek `pg_hba.conf`, password, port 5432, dan karakter khusus di
  password.

## 8. Tabel bukti

Isi setelah verifikasi. Satu baris per area.

| Area | Perintah / langkah | Hasil | Bukti (log, screenshot, path file) | Tanggal |
| --- | --- | --- | --- | --- |
| Alat | versi Node, Python, Rust, Docker, FFmpeg | | | |
| Tes Windows | pytest, ruff, typecheck, test:js, build | | | |
| Web SQLite | alur proyek sampai render/batch/overlay | | | |
| Tauri dev | jendela, health, dialog folder, heartbeat | | | |
| Tauri hybrid | render dari web ke desktop lalu unggah | | | |
| Installer NSIS | build dan pasang | | | |
| Docker Compose | build, health, cek biner, hybrid upload, persistensi | | | |
| PostgreSQL lokal | migrasi, health, alur inti | | | |

Setelah semua kotak terisi, perbarui `docs/agent-handoff.md` dan `README.md` agar batasan yang
sudah terverifikasi dihapus.
