# PHASE 11 — Batch Render, Overlay Logo, dan Pemulihan Job

Status: selesai dan teruji di lingkungan pengembangan Linux ini (SQLite + FFmpeg dari
`imageio-ffmpeg`). Tidak ada migrasi database baru; seluruh fitur memakai tabel yang sudah ada
(`render_batches`, `render_jobs.batch_id`, `overlays`).

## 1. Batch render

- Endpoint baru di bawah `/api/v1/projects/{project_id}/render-batches`:
  - `POST /render-batches` — membuat satu `RenderBatch` dan satu render job untuk setiap mode
    logika yang diminta (`L1`, `L2`, `L3`, `L4`; default keempatnya). Body:
    `{name?, modes?, settings?, deviceId?}`. Semua job memakai default konfigurasi proyek yang
    digabung dengan `settings` payload, lalu diberi `batch_id` dan nama `"<nama batch> · <mode>"`.
  - `GET /render-batches` — daftar batch proyek dengan status agregat terbaru.
  - `GET /render-batches/{batch_id}` — detail batch beserta seluruh job-nya.
- Status batch dihitung ulang dari status job setiap kali job dibuat, mulai berjalan, selesai,
  gagal, atau dibatalkan: `queued`, `running`, `completed`, `partial`, `failed`, atau `cancelled`.
  `started_at` dan `completed_at` batch terisi mengikuti job.
- `licenses.enforce_limit(..., count=N)` sekarang menerima jumlah render yang akan dibuat. Batch
  memeriksa sisa kuota untuk seluruh mode sekaligus, jadi batch tidak bisa melewati batas paket.
- Job batch bisa dikirim ke perangkat hybrid (`deviceId`): setiap mode mendapat satu perintah
  `render` untuk perangkat tersebut.
- Web Render Queue punya tombol **Mulai batch L1–L4** dan menampilkan label batch pada setiap job.

## 2. Overlay logo

- Endpoint baru di bawah `/api/v1/projects/{project_id}/overlays`:
  - `GET /overlays` — daftar overlay logo proyek.
  - `POST /overlays` — tambah overlay logo: `{name, assetId, enabled?, config?}`. `assetId` harus
    aset gambar valid milik proyek (PNG, JPG, WebP, BMP); aset audio atau aset tidak valid ditolak
    dengan 400.
  - `PATCH /overlays/{overlay_id}` — ubah nama, gambar, status aktif, atau konfigurasi.
  - `DELETE /overlays/{overlay_id}` — hapus overlay.
- `config`: `position` (`top-left`, `top-right`, `bottom-left`, `bottom-right`, `center`),
  `widthPercent` (1–100 dari lebar video), `opacity` (0–1), `marginPercent` (0–20 dari sisi video).
- Render FFmpeg menambahkan setiap overlay aktif sebagai input gambar, menskalakannya sesuai
  `widthPercent`, memberi transparansi lewat `colorchannelmixer`, lalu menempelkannya dengan filter
  `overlay` setelah visualizer. Overlay nonaktif atau asetnya hilang dilewati.
- Render spec untuk perangkat hybrid ikut memuat path aset overlay di daftar `assets`.
- Visual Studio (bagian Video Studio) punya kartu **Overlay logo** untuk menambah, menonaktifkan,
  mengaktifkan, dan menghapus overlay proyek.

## 3. Pemulihan job macet

- Saat backend mulai, job berstatus `running` yang tertinggal dari proses sebelumnya ditandai
  `failed` dengan pesan "Backend berhenti saat render berjalan; jalankan ulang render." dan satu
  log error; status batch terkait ikut diperbarui.
- Job berstatus `queued` untuk render lokal (tanpa `device_id`) dimasukkan ulang ke antrean worker
  saat backend mulai. Job untuk perangkat hybrid tidak diubah.
- `recover_stuck_render_jobs` menerima `older_than_seconds` untuk pemakaian manual dengan ambang
  waktu.
- Heartbeat saat backend masih hidup: worker render mencatat waktu kemajuan terakhir untuk setiap
  proses FFmpeg. Thread watchdog memeriksa setiap beberapa detik dan menghentikan proses yang tidak
  mengirim kemajuan (`time=...`) selama `RENDER_STALL_TIMEOUT_SECONDS` (default 120 detik; 0 berarti
  nonaktif). Job yang macet diperlakukan seperti kegagalan encoder: dicoba dengan encoder CPU bila
  tersedia, lalu ditandai `failed` dengan pesan "FFmpeg macet: tidak ada kemajuan selama ... detik".

## Pengujian

`backend/tests/test_phase11_features.py`:

- CRUD overlay logo, penolakan aset audio, validasi konfigurasi, dan 404 untuk overlay yang tidak
  ada.
- Render nyata dengan latar putih dan logo merah: frame hasil render diperiksa pikselnya — logo
  merah muncul di kiri atas, latar putih di area lain; setelah overlay dinonaktifkan, piksel yang
  sama kembali putih. Output juga didekode FFmpeg tanpa error.
- Batch `L1` + `L2`: 2 job terhubung ke batch, keduanya selesai dengan video valid, status batch
  menjadi `completed` dengan waktu mulai dan selesai; mode tidak valid ditolak 422.
- `enforce_limit` dengan `count`: 500 render masih diizinkan pada paket Pro, 501 ditolak.
- Pemulihan job `running` menjadi `failed` beserta log, status batch menjadi `failed`, dan job
  `queued` lokal dikembalikan untuk antre ulang; ambang `older_than_seconds` dihormati.
- Render spec perangkat hybrid memuat filter overlay dan aset logo di daftar `assets`.

## Hasil verifikasi

- Backend: seluruh tes pytest lulus (92 tes, termasuk 6 tes PHASE 11).
- Ruff bersih; `npm run typecheck` lulus; 29 tes JavaScript lulus; build web/admin/desktop UI lulus.
- Tidak ada perubahan skema dan tidak ada migrasi baru.

## Batasan yang tersisa

- Lirik belum dibakar ke video: binary FFmpeg di lingkungan pengembangan tidak menemukan font
  sistem (drawtext/subtitles butuh font); fitur ini menunggu konfigurasi font yang bisa diuji.
- Overlay hanya untuk gambar diam; overlay video dan animasi belum ada.
- Batch hanya membuat job per mode logika untuk satu proyek; belum ada penjadwalan batch atau
  antrean prioritas.
- Heartbeat hanya mencakup proses FFmpeg di backend ini. Probe encoder memakai batas waktu 30
  detik per pemanggilan FFmpeg, tetapi pekerjaan lain sebelum FFmpeg mulai (misalnya query database
  yang menggantung) belum tercakup watchdog.
- Belum ada refresh token, lupa kata sandi, verifikasi email, 2FA, atau rate limit login.
- Desktop native Tauri, Docker Compose, PostgreSQL live, dan Google OAuth nyata belum diuji di VM
  ini.
