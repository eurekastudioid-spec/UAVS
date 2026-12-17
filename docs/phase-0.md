# Laporan PHASE 0 — Fondasi

Tanggal: 16 Desember 2026

## 1. Ringkasan

PHASE 0 selesai untuk bagian yang dapat dijalankan dan diverifikasi di lingkungan pengembangan ini.
Fondasi terdiri dari monorepo, backend FastAPI, database 27 tabel dengan migrasi Alembic, web shell
React, desktop shell Tauri 2 (kode lengkap, belum dikompilasi di sini), konfigurasi Docker, dan
pengujian.

Yang **belum** dapat diverifikasi di lingkungan ini:

| Hal | Status | Alasan |
| --- | --- | --- |
| Kompilasi Rust / jendela Tauri / dialog native | Belum diuji | Rust, Cargo, webkit2gtk, dan rsvg2 tidak terpasang di VM Linux ini |
| PostgreSQL live | Belum diuji | Server PostgreSQL tidak tersedia; migrasi diuji di SQLite dan SQL offline PostgreSQL dihasilkan |
| Docker Compose | Belum diuji | Docker tidak tersedia di VM ini |
| Redis, FFmpeg, GPU encoding | Belum dipakai | Memang bagian FASE 2–5, bukan PHASE 0 |
| Installer Windows NSIS | Belum dibuat | Memerlukan Rust di Windows 10/11 |

Tidak ada fitur fase produksi yang diklaim selesai. Modul FASE 1–10 belum dibangun.

## 2. Lingkungan yang diperiksa

| Komponen | Temuan |
| --- | --- |
| OS | Linux x86_64 (Ubuntu 24.04, gVisor), 2 CPU, 4 GiB RAM |
| Node.js / npm | v24.22.1 / 11.19.1 |
| Python / pip | 3.12.3 / 24.0 (di dalam `.venv` diperbarui) |
| Git | 2.43.0 |
| Rust / Cargo | Tidak tersedia |
| FFmpeg / FFprobe | Tidak tersedia |
| PostgreSQL / Redis / Docker | Tidak tersedia |
| Repositori awal | Kosong (hanya `.git`), branch `freebuff/ac3f4f712a07712b3559c6ed` |

## 3. Teknologi yang dipasang

**JavaScript (npm workspaces, 97 paket):**

- React 19.3.1, React DOM 19.3.1, Vite 8.4.4, TypeScript 7.0.2
- Tailwind CSS 4.3.5 + `@tailwindcss/vite` 4.3.5
- Zustand 5.1.0, TanStack Query 5.108.7, Zod 4.6.7, lucide-react 1.92.0
- class-variance-authority 0.7.1, clsx 2.1.1, tailwind-merge 3.7.3
- Vitest 5.1.2, `@tauri-apps/cli` 2.13.1, `@tauri-apps/api` 2.13.0, concurrently 10.1.0
- Lockfile: `package-lock.json` (dibuat oleh `npm install`)

**Python (`.venv`):**

- FastAPI 0.168.1, Uvicorn 0.57.0, SQLAlchemy 2.1.10, Alembic 1.20.1
- psycopg 3.3.10 (binary), pydantic-settings 2.16.4
- pytest 9.2.0, httpx 0.29.0, Ruff 0.17.7

**Desktop (dideklarasikan, belum di-resolve karena Cargo tidak ada):**

- crate `tauri` 2, `tauri-build` 2, `tauri-plugin-dialog` 2, `serde` 1, `serde_json` 1, `tokio` 1
- Target installer: NSIS (Windows)

**Container:** PostgreSQL 17 Alpine, Redis 7 Alpine, Python 3.12 slim, Node 24 Alpine, nginx stable Alpine.

## 4. File yang dibuat

### Root

`.gitignore`, `.editorconfig`, `.dockerignore`, `.env.example`, `package.json`, `package-lock.json`,
`tsconfig.base.json`, `README.md`, `data/.gitkeep`.

### Backend

- `backend/requirements.txt`, `backend/requirements-dev.txt`, `backend/pyproject.toml`
- `backend/app/main.py` — aplikasi FastAPI
- `backend/app/core/config.py` — Pydantic Settings
- `backend/app/db/base.py`, `backend/app/db/session.py` — Base, engine, session, FK SQLite
- `backend/app/models/identity.py` — User, Organization, Membership, Device, License, AuditLog
- `backend/app/models/projects.py` — Project, ProjectConfig, Asset, Preset
- `backend/app/models/playlists.py` — Playlist, PlaylistTrack, VisualAssignment
- `backend/app/models/timeline.py` — TimelineTrack, TimelineClip
- `backend/app/models/render.py` — RenderBatch, RenderJob, RenderLog
- `backend/app/models/lyrics.py` — Lyrics, LyricsSegment, Overlay, VisualEffect
- `backend/app/models/youtube.py` — YouTubeChannel, YouTubeToken, YouTubeUpload, YouTubeAnalytics, Schedule
- `backend/app/models/__init__.py` — registrasi 27 tabel
- `backend/app/schemas/health.py` — kontrak respons health
- `backend/app/api/router.py`, `backend/app/api/routes/health.py` — router API v1
- `backend/alembic.ini`, `backend/migrations/env.py`, `backend/migrations/script.py.mako`
- `backend/migrations/versions/20261216_370e5a13a4c9_initial_schema.py` — migrasi awal 27 tabel
- `backend/tests/conftest.py`, `test_health.py`, `test_schema.py`, `test_migration.py`

### Paket bersama

- `packages/shared-types/` — `APP_NAME`, `STUDIO_MODULE_IDS`, tipe `HealthResponse`, tes
- `packages/project-schema/` — skema proyek Zod berversi, default, validasi impor, tes
- `packages/api-client/` — `StudioApiClient`, `ApiError`, timeout, guard respons, tes
- `packages/ui/` — `Button`, `Badge`, `Card`, `cn`, token tema; pola shadcn/ui
- `packages/timeline-core/README.md` + `.gitkeep` — disediakan untuk FASE 3/6

### Web (`apps/web`)

- `package.json`, `tsconfig.json`, `vite.config.ts` (proxy `/api`), `index.html`, `components.json`
- `public/favicon.svg`
- `src/main.tsx`, `src/App.tsx`, `src/index.css`, `src/vite-env.d.ts`
- `src/components/Sidebar.tsx` — 12 menu, drawer mobile
- `src/components/Topbar.tsx` — status backend + tombol uji ulang
- `src/pages/DashboardPage.tsx` — hero, status sistem nyata, kesiapan fondasi, peta fase
- `src/pages/SettingsPage.tsx` — ubah base URL, validasi, simpan, reset, uji koneksi
- `src/pages/ModulePage.tsx` — halaman jujur untuk modul yang belum aktif
- `src/stores/ui.ts`, `src/stores/settings.ts`
- `src/lib/modules.ts`, `health.ts`, `errors.ts`, `format.ts`

### Desktop (`apps/desktop`)

- `package.json`, `tsconfig.json`, `vite.config.ts` (port 1420, env dari root), `index.html`
- `public/favicon.svg`
- `src/main.tsx`, `src/App.tsx`, `src/index.css`, `src/vite-env.d.ts`
- `src-tauri/Cargo.toml`, `build.rs`, `src/main.rs`, `src/lib.rs` — perintah `pick_folder`
- `src-tauri/tauri.conf.json` — jendela, CSP, bundle NSIS
- `src-tauri/capabilities/default.json` — `core:default`, `dialog:default`
- `src-tauri/icons/32x32.png`, `128x128.png`, `128x128@2x.png`, `icon.ico`

### Infrastruktur, skrip, dokumen

- `infrastructure/docker-compose.yml`, `backend.Dockerfile`, `web.Dockerfile`, `nginx.conf`
- `scripts/setup.sh`, `scripts/setup.ps1`, `scripts/generate_icons.py`
- `apps/admin/README.md`, `engine/README.md`, `.gitkeep` untuk semua subfolder `engine/`
- `docs/architecture.md`, `docs/phase-0.md`, `docs/screenshots/dashboard-1440.png`, `settings-1440.png`
- `tests/.gitkeep` untuk tes integrasi/E2E lintas modul pada fase berikutnya

Total baris kode sumber utama (Python + TypeScript/TSX): sekitar 3.700 baris.

## 5. Perintah menjalankan aplikasi

```bash
# sekali saja
bash scripts/setup.sh            # Windows: .\scripts\setup.ps1
source .venv/bin/activate        # Windows: .\.venv\Scripts\Activate.ps1

# backend + web
npm run dev                      # web http://localhost:3000, API http://127.0.0.1:8000

# desktop (butuh Rust; jalankan di Windows 10/11)
npm run dev:api                  # di terminal pertama
npm run dev:desktop              # di terminal kedua, venv aktif

# Docker (butuh Docker)
docker compose -f infrastructure/docker-compose.yml up --build
```

Selama pengembangan ini, backend dan web dijalankan di latar belakang dan web ditampilkan di panel
Browser melalui `cloud_show_dev_server(3000)`.

## 6. Hasil pengujian

| Pemeriksaan | Hasil |
| --- | --- |
| `pytest backend/tests -q` | **11 passed** (1 peringatan deprecation dari Starlette TestClient tentang httpx) |
| `ruff check backend` | **All checks passed** |
| `npm run typecheck` (web + desktop) | **Lulus** |
| `npm run build` (web + UI desktop) | **Lulus** — web 430 kB JS / 130 kB gzip, desktop UI 303 kB JS / 95 kB gzip |
| `npm run test:js` | **17 passed** — shared-types 2, project-schema 6, api-client 9 |
| `alembic upgrade head` pada SQLite lokal | **Lulus**, revisi `370e5a13a4c9` |
| `alembic check` (tes migrasi) | **Lulus**, tidak ada drift model vs migrasi |
| `alembic downgrade base` (tes migrasi) | **Lulus** |
| SQL offline PostgreSQL (`upgrade head --sql`) | **Lulus**, 28 `CREATE TABLE` (27 tabel + `alembic_version`) |
| `GET /api/v1/health` langsung | `status: ok`, SQLite, revisi `370e5a13a4c9` |
| Health lewat proxy Vite `/api/v1/health` | `status: ok` |
| Pemeriksaan browser pada 1440×900 | Dashboard tampil, status "Sehat", 12 menu terlihat |
| Navigasi & interaksi web | Settings, validasi URL, simpan URL, uji koneksi, reset, buka/tutup halaman modul, scroll kembali ke atas — berhasil |
| Kompilasi Tauri/Rust | **Tidak dapat dijalankan** — `tauri info` melaporkan rustc, Cargo, webkit2gtk, rsvg2 tidak ada |

Catatan pengujian browser: interaksi diuji dengan Playwright terhadap web shell yang berjalan.
Pengujian ini tidak mencakup aplikasi desktop native. Build UI desktop diuji, tetapi jendela Tauri,
perintah `pick_folder`, dan installer Windows belum dijalankan.

## 7. Error yang ditemukan dan diperbaiki

1. **Tes cascade gagal pada `AuditLog`.** Awalnya tes mengharapkan audit log ikut terhapus bersama
   proyek. Rancangan yang benar adalah audit tetap ada dengan `organization_id` di-`SET NULL`.
   Ekspektasi tes diperbaiki dan ditambah asersi bahwa audit log bertahan.
2. **Ruff:** urutan impor di `models/identity.py` dan peringatan "Yoda condition" di
   `tests/test_migration.py` diperbaiki.
3. **Menu sidebar terpotong pada layar pendek.** Padding header, item, dan footer dikurangi sehingga
   12 menu muat nyaman.
4. **Posisi scroll terbawa saat berpindah modul.** Ditambahkan reset `window.scrollTo(0, 0)` saat
   modul aktif berubah.
5. **Favicon 404 di konsol browser.** Ditambahkan `favicon.svg` di web dan desktop.
6. **Waktu server diberi label UTC padahal diformat ke zona waktu lokal.** Label diubah menjadi
   "Waktu server".
7. **Tipe `React.ReactNode` tanpa impor di desktop.** Diganti dengan impor tipe `ReactNode`.

## 8. Yang masih membutuhkan konfigurasi atau tindakan pengguna

1. **Windows + Rust** untuk menjalankan desktop native:
   - Pasang Rust dari <https://rustup.rs/>.
   - Pasang Visual Studio Build Tools dengan beban kerja "Desktop development with C++".
   - Jalankan `npm run dev:api` lalu `npm run dev:desktop`.
   - Uji tombol "Pilih folder bahan" dan laporkan bila ada error kompilasi Rust.
2. **Google OAuth / YouTube API** belum dibutuhkan sampai FASE 7. Saat itu diperlukan project di
   Google Cloud Console dengan YouTube Data API v3 dan YouTube Analytics API aktif, OAuth client
   bertipe Desktop, serta kunci enkripsi token di backend. Jangan menaruh kredensial di frontend.
3. **Provider transkripsi** (FASE 6) belum dipilih; konfigurasi provider akan dibuat saat itu.
4. **Kredensial produksi**: ganti `POSTGRES_PASSWORD`, gunakan HTTPS di belakang reverse proxy, dan
   jangan mengekspos backend sebelum autentikasi FASE 9 ada.
5. **Docker/PostgreSQL live**: jika ingin menguji sekarang, jalankan Compose di mesin yang memiliki
   Docker lalu buka `/api/v1/health`; diharapkan `database.dialect` bernilai `postgresql`.

## 9. Langkah berikutnya (menunggu persetujuan)

PHASE 1 yang direncanakan: UI/UX lanjutan, Project Manager (CRUD proyek, konfigurasi berversi,
auto-save, riwayat, impor/ekspor, preset), Asset Scanner (validasi file, metadata, thumbnail, durasi
audio/video), dan Config Manager yang terhubung ke backend beserta isolasi data awal.

PHASE 1 belum dimulai.
