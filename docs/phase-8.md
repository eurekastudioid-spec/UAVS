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
- Token perangkat dikembalikan sekali saat registrasi dan disimpan sebagai hash.
- Status perangkat diperbarui dari heartbeat (`online`) dan hasil perintah (`busy`/`online`).
- Render job dapat ditargetkan ke perangkat lewat `deviceId` pada pembuatan atau endpoint `POST /projects/{project_id}/render-jobs/{job_id}/dispatch`.
- Saat render job ditargetkan ke perangkat, backend membuat perintah `render` untuk perangkat tersebut dan tidak memprosesnya di worker in-process.
- Hasil perintah `render` disinkronkan ke status, progres, dan output render job.
- Desktop agent melakukan koneksi keluar: registrasi, heartbeat berkala, polling perintah, dan pelaporan hasil.

## Batasan
- Desktop agent mengeksekusi perintah render dengan FFmpeg lokal melalui perintah Tauri `run_ffmpeg`, memuat spesifikasi render dari backend, dan melaporkan progres nyata; perintah lain yang belum didukung tetap dilaporkan gagal.
- Belum ada WebSocket; polling HTTP dipakai.
- Autentikasi pengguna dan lisensi belum ada (FASE 9).
- Desktop native dan build Tauri belum diuji di lingkungan ini.