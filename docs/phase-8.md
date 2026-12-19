# PHASE 8 — Hybrid Worker

Status: backend foundation plus outbound desktop connection and render-job dispatch implemented.

## Yang ditambahkan
- Model `Device` diperluas dengan `token_hash`.
- Model baru `DeviceCommand` untuk antrean perintah perangkat.
- Migrasi `20261217_a1b2c3d4e5f6_phase_8_hybrid_worker.py`.
- Endpoint `/api/v1/devices`:
  - `POST /devices/register`
  - `GET /devices`, `GET /devices/{id}`, `DELETE /devices/{id}`
  - `POST /devices/{id}/heartbeat` dengan `X-Device-Token`
  - `POST /devices/{id}/commands`
  - `GET /devices/{id}/commands`
  - `POST /devices/{id}/commands/{command_id}/result`
  - `POST /devices/{id}/commands/{command_id}/output` untuk upload file hasil render (streaming)
- Token perangkat dikembalikan sekali saat registrasi dan disimpan sebagai hash.
- Status perangkat diperbarui dari heartbeat (`online`) dan hasil perintah (`busy`/`online`).
- Render job dapat ditargetkan ke perangkat lewat `deviceId` pada pembuatan atau endpoint `POST /projects/{project_id}/render-jobs/{job_id}/dispatch`.
- Saat render job ditargetkan ke perangkat, backend membuat perintah `render` untuk perangkat tersebut dan tidak memprosesnya di worker in-process.
- Hasil perintah `render` disinkronkan ke status, progres, dan output render job.
- Desktop agent melakukan koneksi keluar: registrasi, heartbeat berkala, polling perintah, dan pelaporan hasil.
- Setelah render lokal selesai, desktop mengunggah file output lewat perintah Tauri `upload_file` (streaming dari disk), lalu melaporkan `succeeded` dengan path output server. `RenderJob.outputPath` menunjuk file di server, bukan path lokal desktop.
- Desktop mengunduh aset lewat perintah Tauri `download_file` yang menulis ke disk per chunk; file tidak lagi dimuat seluruhnya ke memori.
- Backend menulis body upload ke file `.part`, membatasi ukuran dengan `RENDER_OUTPUT_MAX_BYTES` (default 2 GiB, HTTP 413 bila lewat), memvalidasi hasil dengan FFprobe (HTTP 422 bila bukan video valid, 503 bila FFprobe tidak tersedia), lalu memindahkan file ke path akhir.
- Upload ulang untuk perintah atau render job yang sudah selesai ditolak dengan HTTP 409; upload ganda yang berjalan bersamaan juga ditolak 409. Batas ukuran juga dikirim di render-spec (`maxOutputBytes`) agar desktop menolak file besar sebelum mengunggah.
- Saat server mulai, semua file `.part` sisa upload di folder output render dihapus. File hasil final (`.mp4`) dan file lain tidak disentuh.
- Perintah desktop yang tidak menunjukkan aktivitas lebih lama dari `DEVICE_COMMAND_TIMEOUT_SECONDS`
  (default 900 detik; 0 = nonaktif) ditandai `failed`, render job `queued`/`running` miliknya
  ditandai `failed` dengan log, dan perangkat `busy` dikembalikan ke `online`. Pemeriksaan berjalan
  berkala di backend (`DEVICE_COMMAND_RECLAIM_INTERVAL_SECONDS`, default 30 detik). Laporan hasil
  terlambat dari desktop tidak dapat mengubah perintah atau job yang sudah selesai.
- Eksekusi FFmpeg di desktop (`run_ffmpeg`) menghentikan proses dan mengembalikan error bila tidak
  ada baris progres `time=` selama 120 detik, sehingga desktop yang macet tidak menunggu selamanya.

## Batasan
- Desktop agent mengeksekusi perintah render dengan FFmpeg lokal melalui perintah Tauri `run_ffmpeg`, memuat spesifikasi render dari backend, dan melaporkan progres nyata; perintah lain yang belum didukung tetap dilaporkan gagal.
- Belum ada WebSocket; polling HTTP dipakai.
- Autentikasi pengguna dan lisensi ditambahkan pada PHASE 9 (lihat `docs/phase-9.md`).
- Desktop native dan build Tauri belum diuji di lingkungan ini.
- File output tetap tersimpan di folder temp desktop sampai dibersihkan; backend menyimpan salinan server sebagai sumber hasil.
- Validasi output butuh FFprobe. Cari lewat `FFPROBE_PATH`, lalu file `ffprobe` di samping `FFMPEG_PATH`, lalu `ffprobe` di `PATH`. Binary `imageio-ffmpeg` hanya berisi FFmpeg; tanpa FFprobe upload akan ditolak dengan HTTP 503.
- Pembersihan `.part` saat mulai menghapus semua file `.part` di folder output. Pada deployment dengan beberapa worker, worker yang baru mulai dapat menghapus upload yang sedang berjalan di worker lain. Untuk saat ini backend berjalan dengan satu proses.