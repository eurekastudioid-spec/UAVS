# Agent Handoff — ULTIMATE AUTO VIDEO STUDIO

Status: PHASE 0 sampai PHASE 11 selesai. Aplikasi siap untuk verifikasi di mesin Windows dengan
Rust/Tauri, Docker, PostgreSQL, dan kredensial Google OAuth.

## Project

- Name: ULTIMATE AUTO VIDEO STUDIO
- Stack: React + TypeScript + Vite + Tailwind + shadcn/ui + Zustand + TanStack Query; Tauri 2/Rust;
  FastAPI + SQLAlchemy + Alembic + SQLite/PostgreSQL; FFmpeg.
- Branch: `freebuff/ac3f4f712a07712b3559c6ed` (lokal, belum di-push).

## Read first

- `README.md`
- `docs/phase-11.md`
- `docs/phase-10.md`
- `docs/phase-9.md`
- `docs/architecture.md`

## Run commands

- Setup once: `bash scripts/setup.sh` (Windows: `.\\scripts\\setup.ps1`)
- Dev (web + API): `npm run dev`
- Admin dashboard: `npm run dev:admin`
- Desktop: `npm run dev:desktop` (butuh Rust)
- Backend tests: `PYTHONPATH="$PWD:$PWD/backend" .venv/bin/python -m pytest backend/tests -q`
- Python lint: `.venv/bin/python -m ruff check backend engine`
- JS tests: `npm run test:js`
- Typecheck: `npm run typecheck`
- Build: `npm run build`

## Ringkasan fase

- PHASE 0–8: fondasi, Project Manager, Audio Engine, Timeline L1–L4, Render Queue FFmpeg,
  Visual Studio/looper/visualizer, Lyrics & Timeline Editor, YouTube Agent, Hybrid Worker.
- PHASE 9: autentikasi Bearer + pencabutan token saat logout, lisensi berpaket, CLI superadmin,
  Admin API, Admin Dashboard, dan deployment.
- PHASE 10: integrasi konfigurasi proyek ke render, pemilihan encoder + fallback GPU ke CPU,
  cache probe encoder, error worker ditangani, tes integrasi render L1–L4 dan alur akun penuh,
  dokumen rilis.
- PHASE 11: batch render L1–L4 (`/render-batches`) dengan status agregat dan kuota per jumlah
  render, overlay logo (`/overlays`) yang ditempel FFmpeg ke video, serta pemulihan job `running`
  yang macet dan antre ulang job `queued` lokal saat backend mulai. Saat backend masih hidup,
  watchdog heartbeat menghentikan FFmpeg yang tidak membuat kemajuan dan menggagalkan atau mencoba
  ulang job dengan encoder lain.

## Known limits

- Desktop native Tauri, Docker Compose, PostgreSQL live, dan Google OAuth nyata belum diuji di VM
  Linux ini.
- Lirik belum dibakar ke video (butuh font sistem yang tidak tersedia di VM pengembangan);
  overlay hanya untuk gambar diam, belum video atau animasi.
- Heartbeat mendeteksi FFmpeg yang macet saat backend hidup (`RENDER_STALL_TIMEOUT_SECONDS`,
  default 120 detik). Perintah desktop hybrid yang tidak aktif lebih lama dari
  `DEVICE_COMMAND_TIMEOUT_SECONDS` (default 900 detik; 0 = nonaktif) ditandai gagal beserta render
  job-nya, dan FFmpeg desktop dihentikan setelah 120 detik tanpa progres. Kode Rust desktop belum
  dikompilasi di VM Linux ini.
- Belum ada refresh token, lupa kata sandi, verifikasi email, 2FA, atau rate limit login.

## Next step

Jalankan verifikasi di Windows + Rust + Docker + PostgreSQL memakai checklist
`docs/windows-verification.md`, isi kredensial Google OAuth nyata, lalu uji installer NSIS dan
dialog native.
