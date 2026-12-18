# PHASE 10 — Integrasi Penuh, Perbaikan Bug, Optimasi, Rilis

Status: pekerjaan yang dapat diverifikasi di lingkungan pengembangan Linux ini selesai. Desktop
native Tauri, Docker Compose, PostgreSQL live, dan Google OAuth nyata tetap belum dapat dijalankan
di sini (tidak ada Rust/Windows, Docker, server PostgreSQL, dan kredensial Google).

## Perbaikan bug dan integrasi

- **Pengaturan render proyek dipakai oleh render job.** Sebelumnya job hanya memakai `width` dan
  `height` dari form; `encoder`, `fps`, `videoCodec`, `bitrateKbps`, dan `audioBitrateKbps` dari
  Config Manager diabaikan. Sekarang `create_render_job` menggabungkan default dari konfigurasi
  proyek aktif dengan `settings` payload (payload tetap menang).
- **Encoder dihormati dan GPU fallback berjalan.** Pilihan `encoder` (`auto`, `cpu`, `nvenc`,
  `qsv`, `amf`) dan `videoCodec` (`h264`, `h265`) kini menentukan encoder FFmpeg. `auto` mencoba
  NVENC, QSV, AMF, lalu CPU. Bila encoder GPU gagal saat encode nyata, job otomatis mencoba ulang
  dengan encoder CPU (`libx264`/`libx265`) dan mencatat peringatan fallback di log job.
- **Probe encoder di-cache** per path FFmpeg (`lru_cache`), jadi deteksi encoder tidak menjalankan
  subprocess probe berulang untuk setiap render job di proses yang sama.
- **FPS dari konfigurasi dipakai** di filter visual, kamera, visualizer, dan input gap (sebelumnya
  selalu 30 fps). Bitrate video/audio dari konfigurasi juga diteruskan ke FFmpeg.
- **Bug segmen tanpa visual diperbaiki.** `_segments` sebelumnya bisa memunculkan `NameError`
  (`visual_asset`) bila clip audio tidak memiliki clip visual; variabel kini diinisialisasi.
- **Query aset di `_segments` digabung** menjadi satu query untuk semua clip, bukan satu query per
  clip.
- **Error worker render tidak lagi hilang diam-diam.** Bila proses render melempar exception tak
  terduga, job ditandai `failed` dengan pesan error dan log, tidak tertinggal di status `running`.
- **Render Queue web membaca konfigurasi proyek** untuk nilai awal resolusi dan mode timeline.
- Batas 24 tabel dan migrasi tidak berubah pada PHASE 10; tidak ada migrasi baru.

## Pengujian integrasi baru

`backend/tests/test_phase10_integration.py`:

- Render nyata L1, L2, L3, dan L4 dari folder media (gambar + WAV) sampai status `completed`;
  output diperiksa dapat didekode FFmpeg tanpa error.
- Render job memakai default konfigurasi proyek (resolusi 720p, 25 fps, encoder `cpu`, bitrate),
  dan override payload tetap menang.
- Urutan kandidat encoder untuk H.264/H.265, pemilihan `auto`/`cpu`/tidak valid, dan error bila
  tidak ada encoder tersedia.
- Fallback runtime: encoder GPU yang lolos probe tetapi gagal saat encode dirender ulang dengan
  `libx264`, dengan log peringatan fallback.
- `mark_job_failed` mengisi status, error, waktu selesai, dan log.
- Alur terautentikasi penuh: register, proyek, scan, playlist, timeline, render, pemakaian lisensi
  terhitung, logout mencabut token.

## Hasil verifikasi

- Backend: 86 tes pytest lulus (termasuk tes PHASE 0–9 dan 6 tes PHASE 10).
- Ruff: bersih.
- Frontend: 29 tes JavaScript lulus, `npm run typecheck` lulus, build web/admin/desktop UI lulus.
- Smoke test browser: backend + web berjalan, Dashboard menampilkan status "Sehat" dengan database
  SQLite terbaca, Render Queue memuat proyek nyata dan memakai mode serta resolusi dari konfigurasi
  proyek. `alembic upgrade head` pada database pengembangan berhasil ke revisi `b2c3d4e5f6a7`.

## Checklist acceptance test

| Butir | Status |
| --- | --- |
| Backend berjalan, database diakses | Lulus (SQLite) |
| Web berjalan | Lulus (build + smoke browser) |
| Pengguna membuat proyek, impor audio/video, metadata dibaca | Lulus (tes) |
| Normalisasi audio, playlist dibuat | Lulus (tes PHASE 2–3) |
| L1, L2, L3, L4 menghasilkan video valid | Lulus (tes integrasi PHASE 10) |
| Visualizer, looper, lyrics sinkron, timeline edit | Lulus lewat tes PHASE 5–6 |
| Batch rendering, GPU fallback, render queue | Render queue + GPU fallback diuji; batch job belum punya endpoint khusus |
| Overlay logo | Belum ada (tetap batasan PHASE 5) |
| Lisensi divalidasi | Lulus (tes PHASE 8–9) |
| Web dan desktop berkomunikasi | Alur device API diuji; jendela Tauri native belum dijalankan |
| YouTube OAuth dan upload | Diuji dengan mock; kredensial Google nyata belum ada |
| Desktop native berjalan | Belum diverifikasi di Linux ini |

## Batasan yang tersisa

- Lirik belum dibakar ke video dan overlay logo belum didukung (FFmpeg `imageio` tanpa filter
  `subtitles`/`drawtext`; overlay logo belum dibuat).
- Belum ada batch render API khusus; `RenderJob.batch_id` ada di skema tetapi belum dipakai.
- Fallback encoder berjalan di render lokal backend. Perangkat hybrid memakai encoder yang dipilih
  server saat spesifikasi render dibuat; fallback otomatis di sisi desktop belum ada.
- Job yang berstatus `running` saat proses backend mati belum dipulihkan otomatis.
- Belum ada refresh token, lupa kata sandi, verifikasi email, 2FA, atau rate limit login.
- Docker Compose, PostgreSQL live, dan desktop native Tauri belum diuji di lingkungan ini.
