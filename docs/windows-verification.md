# Verifikasi Windows, Tauri, Docker, dan PostgreSQL

Dokumen ini berisi checklist dan langkah untuk memverifikasi aplikasi di mesin Windows 10/11
64-bit. Semua fitur sebelumnya hanya diuji di VM Linux, jadi setiap langkah di sini adalah
**belum terverifikasi**. Tandai setiap kotak setelah hasilnya terlihat langsung. Bila gagal,
catat pesan error dan perintah yang gagal di tabel bukti di bagian akhir.

## 0. Persiapan mesin

Siapkan mesin Windows 10/11 64-bit dengan:

- [ ] Node.js 22 atau lebih baru dan npm.
- [ ] Python 3.12.
- [ ] Rust melalui rustup (channel stable) dan **Visual Studio Build Tools** dengan beban kerja
      "Desktop development with C++". Ini syarat kompilasi Tauri.
- [ ] WebView2 (sudah ada di Windows 10/11 yang diperbarui; cek di
      `C:\Program Files (x86)\Microsoft\EdgeWebView\Application`).
- [ ] Docker Desktop dengan WSL 2 aktif, atau Docker Engine yang bisa diakses dari PowerShell.
- [ ] FFmpeg dan FFprobe asli untuk Windows (misalnya build BtbN atau gyan.dev). Simpan folder
      `bin` di tempat tetap dan catat path `ffmpeg.exe` dan `ffprobe.exe`.
- [ ] Materi uji nyata: satu folder berisi 1–2 file video pendek (MP4), 1–2 gambar (PNG/JPG),
      dan 1–2 file audio (MP3/WAV), semuanya di path yang mengandung spasi, misalnya
      `D:\Bahan Uji\Video Klip`.
- [ ] Koneksi internet untuk `npm install`, `cargo build` pertama kali, dan unduhan image Docker.
- [ ] Git untuk melihat commit yang diuji (`git rev-parse HEAD`).

Catat versi alat di tabel bukti (Node, Python, Rust, Cargo, Docker, Compose, PostgreSQL, FFmpeg).

## 1. Persiapan backend dan web di Windows

Jalankan dari PowerShell di folder repo.

- [ ] `Set-ExecutionPolicy -Scope Process Bypass` bila PowerShell menolak skrip.
- [ ] `.\scripts\setup.ps1`. Skrip membuat `.venv`, memasang dependensi Python dan JavaScript,
      menyalin `.env`, dan menjalankan migrasi SQLite.
- [ ] Cek `.env`: `DATABASE_URL=sqlite:///./data/satset.db`, `APP_ENV=development`,
      `CORS_ORIGINS` memuat `http://localhost:1420`, `http://127.0.0.1:1420`,
      `http://tauri.localhost`, `https://tauri.localhost`, dan `tauri://localhost`.
- [ ] `.venv\Scripts\Activate.ps1`.

Perintah cek cepat (catat semua hasil):

- [ ] `python -m alembic -c backend\alembic.ini upgrade head` selesai tanpa error.
- [ ] `python -m pytest backend\tests -q` lulus. Catatan: `test_devices_api.py` melewati
      (`skip`) tes yang memakai skrip `ffprobe` palsu karena skrip itu khusus POSIX. Catat jumlah
      lulus, gagal, dan skip. Tes yang di-skip harus diuji manual di bagian 3.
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
      tanpa bukti. Kembalikan nilai ke `120` atau hapus setelah selesai.
- [ ] Uji pemulihan: mulai render panjang, matikan backend paksa (Ctrl+C atau tutup terminal), lalu
      jalankan lagi. Job yang tadi `running` harus menjadi `failed` dengan log, dan job `queued`
      lokal harus masuk antrean ulang.
- [ ] Register akun di Settings, login, logout. Setelah logout, token lama harus ditolak.
- [ ] Jalankan `python -m app.cli create-admin --email admin@example.com --password "rahasia123" --name Admin`
      dari folder `backend`, lalu buka Admin Dashboard (`npm run dev:admin`) dengan `apps\admin\.env`
      berisi `AUTH_SECRET` sendiri. Cek organisasi, lisensi, pengguna, perangkat, audit log.

## 3. Desktop Tauri di Windows

Jalankan backend lebih dulu (`npm run dev:api`) di terminal terpisah, dengan venv aktif.

- [ ] `npm run dev:desktop`. Kompilasi Rust pertama kali lama; tunggu sampai jendela muncul.
- [ ] Jendela menampilkan badge **Tauri Runtime**, bukan "Mode Browser".
- [ ] Kartu "Koneksi backend" menampilkan "Sehat" dan data health nyata.
- [ ] Tombol "Pilih folder bahan" membuka dialog folder bawaan Windows. Pilih folder bahan uji.
      Path lengkap muncul. Batal di dialog tidak menghasilkan error.
- [ ] Ubuntu/emulator tidak dipakai; ini harus jendela native Windows.
- [ ] Status agen perangkat berubah menjadi `online`, dan perangkat muncul di Admin Dashboard
      (tab Perangkat) dengan platform `windows`.
- [ ] Lisensi perangkat tervalidasi (tampil di kartu bawah). Untuk menguji blokir lisensi, cabut
      lisensi di Admin Dashboard, tunggu satu heartbeat (15 detik), lalu coba kirim render hibrida.
      Render harus ditolak dengan pesan lisensi.
- [ ] Tutup backend, tunggu sekitar 30 detik, pastikan agen memakai masa tenggang offline 72 jam
      bila lisensi sebelumnya valid. Nyalakan backend lagi.
- [ ] Uji hybrid render: di web Render Queue, pilih `deviceId` perangkat Windows, buat render job
      untuk proyek uji. Desktop mengambil perintah, mengunduh aset, menjalankan FFmpeg lokal,
      mengunggah hasil, dan job menjadi `completed`.
      **Titik rawan yang harus dibuktikan:** `deviceAgent.ts` memanggil `ffmpeg` tanpa path
      lengkap. Pastikan `ffmpeg.exe` ada di `PATH` Windows. Backend juga memvalidasi hasil unggahan
      dengan FFprobe; `imageio-ffmpeg` tidak menyertakan `ffprobe.exe`, jadi set `FFPROBE_PATH` ke
      `ffprobe.exe` asli di `.env` backend. Bila salah satu gagal, catat pesannya.
- [ ] Cek folder sementara hasil render hibrida (`%TEMP%\satset-render-<commandId>`) dan pastikan
      file `output.mp4` ada serta bisa diputar.
- [ ] Build installer: `npm run build:desktop`. Cari installer NSIS di
      `apps\desktop\src-tauri\target\release\bundle\nsis\`.
- [ ] Pasang installer di mesin yang sama (atau mesin Windows lain tanpa Node/Rust), jalankan dari
      Start Menu, lalu ulangi cek jendela, health, dialog folder, dan heartbeat perangkat.
- [ ] Catat ukuran installer dan waktu build.

## 4. Docker Compose (PostgreSQL + Redis + backend + web)

Jalankan dari root repo di PowerShell. Docker Desktop harus aktif.

- [ ] Buat file `.env` Docker terpisah bila perlu, atau pakai nilai default. Untuk uji ini set
      minimal `POSTGRES_PASSWORD` dan `AUTH_SECRET` acak. Jangan pakai default di luar lokal.
- [ ] `docker compose -f infrastructure\docker-compose.yml up --build -d`.
- [ ] `docker compose -f infrastructure\docker-compose.yml ps`: `db` dan `redis` sehat, `backend`
      sehat, `web` berjalan.
- [ ] `docker compose -f infrastructure\docker-compose.yml logs backend`: migrasi Alembic berjalan
      sampai `head`, uvicorn mendengar di port 8000, tidak ada traceback.
- [ ] `http://127.0.0.1:8000/api/v1/health`: `database.dialect: postgresql`, `connected: true`,
      `schema_revision` sama dengan `head` di container.
- [ ] `http://localhost:3000`: web dimuat lewat nginx, dan panggilan `/api/v1/...` diteruskan ke
      backend. Cek di DevTools bahwa tidak ada error CORS.
- [ ] Buat proyek, pindai aset dari folder yang di-mount ke container, dan jalankan satu render
      lokal. Catatan: folder Windows tidak terlihat di dalam container kecuali di-mount; untuk uji
      ini cukup pakai folder kecil yang di-mount, atau uji API saja.
- [ ] Render job selesai dan file ada di volume `backenddata`. Jalankan
      `docker compose -f infrastructure\docker-compose.yml restart backend`, lalu cek job dan file
      masih ada.
- [ ] Restart seluruh stack dengan `down` lalu `up -d` **tanpa** `-v`; data PostgreSQL dan file
      render harus tetap ada karena volume `pgdata` dan `backenddata`.
- [ ] Cek biner di container: `docker compose -f infrastructure\docker-compose.yml exec backend sh -c "which ffmpeg ffprobe && ffmpeg -version && ffprobe -version"`.
      Image backend memasang paket `ffmpeg` Debian sehingga `/usr/bin/ffmpeg` dan `/usr/bin/ffprobe`
      tersedia, dan build gagal lebih awal bila salah satunya hilang.
- [ ] Jalankan `python -m pytest backend\tests\test_container_checks.py -q` di mesin Windows yang
      `ffmpeg` dan `ffprobe`-nya ada di `PATH`, atau di host/CI dengan biner itu. Tes ini membaca
      `backend.Dockerfile`, menjalankan cek versi `ffmpeg`/`ffprobe` di lingkungan PATH bersih, dan
      memverifikasi urutan pencarian `ffprobe` untuk validasi hybrid (`FFPROBE_PATH`, `ffprobe` di
      samping `FFMPEG_PATH`, lalu `PATH`). Di VM pengembangan tanpa biner asli, dua tes lingkungan
      bersih di-skip; di mesin dengan biner keduanya harus lulus. Jangan menjalankannya di dalam
      container backend karena `backend.Dockerfile` tidak disalin ke image.
- [ ] Uji hybrid upload di container: buat perangkat dan unggah output. Backend memvalidasi file
      dengan `ffprobe` dari image, jadi unggahan harus berhasil dan job menjadi `completed`. Bila
      gagal dengan pesan FFprobe tidak ditemukan, catat sebagai temuan.
- [ ] Uji autentikasi di Compose: restart dengan `APP_ENV=production` dan `AUTH_SECRET` acak, lalu
      pastikan endpoint data menolak tanpa Bearer token (HTTP 401). Jangan pakai mode ini dengan
      `AUTH_SECRET` default.
- [ ] `docker compose -f infrastructure\docker-compose.yml down` setelah selesai (tambahkan `-v`
      hanya bila ingin menghapus data uji).

## 5. PostgreSQL di luar Docker

Gunakan ini untuk memisahkan masalah PostgreSQL dari masalah Docker. Siapkan PostgreSQL 17 lokal
atau pakai container `db` saja dengan port `127.0.0.1:5432`.

- [ ] Buat database dan user kosong, misalnya database `satset_verify` dan user `satset_verify`.
      Perhatikan bahwa contoh di `.env.example` memakai password `satset`; password default Compose
      adalah `satset_local_dev`. Samakan dengan yang dipakai.
- [ ] Set di `.env` (backup `.env` lama):
      `DATABASE_URL=postgresql+psycopg://satset_verify:<password>@localhost:5432/satset_verify`.
- [ ] `python -m alembic -c backend\alembic.ini upgrade head` dari nol. Harus selesai tanpa error.
- [ ] `python -m alembic -c backend\alembic.ini current` menunjukkan `head`.
- [ ] Jalankan `npm run dev:api` dan buka `/api/v1/health`. Pastikan `dialect: postgresql`,
      `connected: true`, revisi `head`.
- [ ] Ulangi alur inti: register, login, buat proyek, simpan konfigurasi (riwayat versi), pindai
      aset, playlist, timeline L1–L4, render, batch, overlay, lirik, dan YouTube status. Semua data
      harus bertahan setelah backend di-restart.
- [ ] Uji downgrade dan upgrade ulang **hanya di database uji kosong**:
      `python -m alembic -c backend\alembic.ini downgrade base` lalu `upgrade head`.
- [ ] Cek isolasi organisasi dan batas kuota lisensi berjalan di PostgreSQL seperti di SQLite.
- [ ] Kembalikan `.env` ke SQLite setelah selesai, atau simpan sebagai `.env.postgres`.

## 6. Titik rawan yang sudah diketahui

Periksa ini secara khusus; jangan anggap lulus tanpa bukti:

- Image Docker backend sekarang memasang paket Debian `ffmpeg` (`/usr/bin/ffmpeg` dan
  `/usr/bin/ffprobe`), dan build menjalankan `ffmpeg -version` serta `ffprobe -version` sebagai
  pemeriksaan. Render lokal di container tetap memakai binary `imageio-ffmpeg` bila `FFMPEG_PATH`
  kosong, sedangkan validasi output hybrid memakai `/usr/bin/ffprobe` dari `PATH`. Perubahan image
  ini belum di-build di VM Linux karena Docker tidak tersedia; buktikan lewat langkah bagian 4.
- Di Windows, `ffprobe` tidak disertakan `imageio-ffmpeg`. Validasi output hybrid dan `FFPROBE_PATH`
  perlu dicek di Windows dan PostgreSQL.
- Desktop hybrid memanggil `ffmpeg` dari `PATH` Windows, bukan dari `FFMPEG_PATH` backend.
- `CORS_ORIGINS` harus memuat origin Tauri. Di build rilis Windows originnya
  `http://tauri.localhost` atau `https://tauri.localhost`; di dev `http://localhost:1420`.
- Path Windows dengan spasi dan backslash dipakai di `build_command` FFmpeg, folder output, dan
  folder sementara desktop.
- `.env.example` untuk PostgreSQL memakai password `satset`, berbeda dari default Compose
  `satset_local_dev`.
- Watchdog heartbeat hanya teruji di Linux. Uji manual di Windows sulit dipicu; tes pytest di
  Windows harus lulus dan itu menjadi bukti utama.
- `test_devices_api.py` melewati tes `ffprobe` palsu di Windows, jadi unggahan hybrid harus diuji
  manual.

## 7. Pemecahan masalah singkat

- Backend menandai semua video tidak valid: set `FFMPEG_PATH` ke `ffmpeg.exe` lengkap di `.env`,
  atau pasang FFmpeg di `PATH`.
- Render lokal jalan tetapi validasi hybrid gagal di Windows: set `FFPROBE_PATH` ke `ffprobe.exe`
  lengkap. Di Docker, pasang ulang image (`up --build`) bila `ffprobe` tidak ditemukan.
- Desktop tidak terhubung ke backend: pastikan backend di `127.0.0.1:8000`, cek `CORS_ORIGINS`,
  dan lihat DevTools jendela Tauri bila perlu.
- `npm run dev:desktop` gagal kompilasi: pastikan Rust stable, MSVC Build Tools terpasang, dan
  jalankan dari "x64 Native Tools Command Prompt" bila linker tidak ditemukan.
- Docker Compose gagal build web: pastikan `package-lock.json` ada di root dan Docker Desktop
  berjalan dengan WSL 2.
- PostgreSQL menolak koneksi: cek `pg_hba.conf`, password, dan port 5432 tidak dipakai instans
  lain.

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
| Docker Compose | build, health, web, persistensi | | | |
| PostgreSQL lokal | migrasi, health, alur inti | | | |

Setelah semua kotak terisi, perbarui `docs/agent-handoff.md` dan `README.md` agar batasan yang
sudah terverifikasi dihapus.
