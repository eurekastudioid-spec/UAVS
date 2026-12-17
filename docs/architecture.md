# Arsitektur

Dokumen ini menjelaskan keputusan teknis PHASE 0 dan PHASE 1 serta rencana sambungan untuk fase berikutnya.

## 1. Gambaran sistem

```text
┌──────────────────────┐        HTTPS / JSON        ┌──────────────────────────┐
│  Web shell (React)   │ ─────────────────────────▶ │  Backend API (FastAPI)   │
│  apps/web :3000      │ ◀───────────────────────── │  /api/v1                 │
└──────────────────────┘    health, data proyek     └────────────┬─────────────┘
                                                                   │ SQLAlchemy
┌──────────────────────┐        HTTP lokal          ┌────────────▼─────────────┐
│ Desktop shell (Tauri)│ ─────────────────────────▶ │ SQLite (lokal)           │
│ apps/desktop :1420   │ ◀───────────────────────── │ atau PostgreSQL (server) │
└─────────┬────────────┘                            └──────────────────────────┘
          │ perintah Rust (invoke)
          ▼
   dialog folder native (PHASE 0)
   audio / renderer FFmpeg (FASE 2–5, belum ada)
```

- **Desktop** adalah tempat file lokal dan proses berat (audio, render) berjalan.
- **Web** adalah tempat manajemen proyek, konfigurasi, channel, dan monitoring.
- **Backend** menyimpan metadata, status pekerjaan, menjalankan pemindai aset (PHASE 1), dan kelak
  menjadi perantara aman hybrid. Karena pemindai berjalan di backend, folder yang dipindai adalah
  folder di komputer tempat backend berjalan.

## 2. Prinsip yang dipegang sejak PHASE 0

1. **Tidak ada data palsu.** Indikator hanya menampilkan hasil nyata dari endpoint health. Data yang
   tidak tersedia ditampilkan sebagai tidak tersedia.
2. **Tidak ada tombol palsu.** Halaman modul yang belum dibangun tidak memiliki tombol aksi produksi.
3. **Skema berversi.** Konfigurasi proyek memiliki `schemaVersion` (saat ini `1`) dan parser ketat.
   Database memiliki revisi Alembic dan tabel `project_configs` yang menyimpan versi konfigurasi.
4. **Migrasi, bukan `create_all`, di aplikasi.** Aplikasi produksi membaca skema hasil migrasi.
   `create_all` hanya dipakai di fixture tes.
5. **Portabel SQLite ↔ PostgreSQL.** ID berupa string UUID, tipe `JSON` generik, timestamp dengan
   zona waktu, dan penamaan constraint eksplisit.
6. **Rahasia tidak di frontend.** Tidak ada master license key atau token di kode frontend.

## 3. Backend

| Lapisan | Lokasi | Tanggung jawab |
| --- | --- | --- |
| Entrypoint | `backend/app/main.py` | Membuat aplikasi FastAPI, CORS, router `/api/v1` |
| Konfigurasi | `backend/app/core/config.py` | Pydantic Settings dari `.env` root/backend dan environment |
| Database | `backend/app/db/base.py`, `session.py` | `Base`, naming convention, engine, session, `PRAGMA foreign_keys=ON` untuk SQLite |
| Model | `backend/app/models/*.py` | 27 tabel dibagi per domain |
| Skema | `backend/app/schemas/health.py`, `projects.py`, `assets.py` | Kontrak Pydantic (camelCase, ketat untuk konfigurasi) |
| Route | `backend/app/api/routes/health.py`, `projects.py`, `presets.py`, `assets.py` | Endpoint `/api/v1` |
| Dependensi API | `backend/app/api/deps.py` | Resolusi organisasi dari header `X-Organization-Id` atau workspace lokal |
| Layanan | `backend/app/services/workspace.py`, `projects.py`, `presets.py`, `assets.py` | Bootstrap workspace, CRUD proyek, versi konfigurasi, preset, sinkronisasi aset |
| Mesin pemindai | `engine/scanner/scanner.py`, `media.py` | Validasi media, metadata, thumbnail (Pillow + FFmpeg) |

### Endpoint PHASE 0

`GET /api/v1/health` menjalankan `SELECT 1`, membaca dialek database, dan membaca revisi
`alembic_version`.

- `status: "ok"` — database tersambung dan migrasi sudah diterapkan.
- `status: "degraded"` — database tidak tersambung atau tabel migrasi belum ada. Respons tetap HTTP
  200 agar UI dapat menampilkan diagnosis; `message` menjelaskan tindakan.

`GET /` mengembalikan identitas layanan. `/docs` menyediakan Swagger UI. Endpoint playlist,
timeline, render, dan YouTube sengaja belum ada sampai fasenya.

### Endpoint PHASE 1

| Grup | Endpoint | Catatan |
| --- | --- | --- |
| Proyek | `GET/POST /projects`, `GET/PATCH/DELETE /projects/{id}` | Daftar dengan `q` dan `status`; hapus ikut membersihkan file thumbnail |
| Aksi proyek | `POST /projects/{id}/duplicate`, `POST /projects/import`, `GET /projects/{id}/export` | Format ekspor `satset-studio.project` versi 1; impor dengan nama bentrok diberi akhiran `(impor)` |
| Konfigurasi | `PUT /projects/{id}/config`, `GET /projects/{id}/configs`, `GET /projects/{id}/configs/{version}`, `POST /projects/{id}/configs/{version}/restore` | Setiap perubahan berbeda menambah versi; isi sama tidak menambah versi; restore bersifat non-destruktif |
| Preset | `GET/POST /presets`, `DELETE /presets/{id}` | Tiga preset bawaan per workspace lokal; preset bawaan tidak dapat dihapus |
| Aset | `GET /projects/{id}/assets`, `POST /projects/{id}/scan`, `GET /projects/{id}/assets/{asset_id}/thumbnail` | Scan per jenis (`visual`/`audio`); sinkronisasi hanya untuk jenis yang dipindai |

Keputusan penting PHASE 1:

- **Validasi ganda.** `ProjectConfig` di Pydantic memakai `extra="forbid"` dan `strict=True` dengan
  nama field camelCase yang sama dengan skema Zod. `schemaVersion` harus `1`.
- **Konfigurasi aktif = baris terbaru yang ditunjuk `projects.current_config_version`.** Ganti nama
  proyek lewat PATCH juga menambah versi konfigurasi agar `config.name` tetap sinkron.
- **Isolasi data awal.** Tanpa header `X-Organization-Id`, request memakai organisasi lokal (slug
  `local`) yang dibuat sekali saat pertama dipakai beserta pengguna lokal, keanggotaan, preset
  bawaan, dan audit `workspace.bootstrap`. Semua query proyek, aset, thumbnail, dan preset dibatasi
  `organization_id`. Ini isolasi data, bukan autentikasi; batas keamanan baru ada di FASE 9.
- **Thumbnail di disk, metadata di database.** Nama file thumbnail disimpan di
  `assets.metadata["thumbnail_file"]` dan file berada di `THUMBNAIL_DIR` (default
  `data/thumbnails`). Menghapus aset atau proyek ikut menghapus file thumbnail.
- **FFmpeg dari `FFMPEG_PATH` atau `imageio-ffmpeg`.** Bila FFmpeg tidak tersedia, file audio/video
  ditandai tidak valid dengan pesan jelas. Tidak ada metadata pengganti yang dikarang.
- **Audit log** mencatat `project.created`, `project.updated`, `project.config.saved`,
  `project.config.restored`, `project.duplicated`, `project.imported`, `project.deleted`,
  `project.assets.scanned`, `preset.created`, dan `preset.deleted`.

### Rencana database per domain

| Domain | Tabel |
| --- | --- |
| Identitas & komersial | `users`, `organizations`, `memberships`, `devices`, `licenses`, `audit_logs` |
| Proyek & aset | `projects`, `project_configs`, `assets`, `presets` |
| Playlist & visual | `playlists`, `playlist_tracks`, `visual_assignments` |
| Timeline | `timeline_tracks`, `timeline_clips` |
| Render | `render_batches`, `render_jobs`, `render_logs` |
| Lirik & efek | `lyrics`, `lyrics_segments`, `overlays`, `visual_effects` |
| YouTube & jadwal | `youtube_channels`, `youtube_tokens`, `youtube_uploads`, `youtube_analytics`, `schedules` |

Keputusan penting:

- **Timeline adalah sumber data render.** `timeline_tracks` dan `timeline_clips` menyimpan posisi,
  durasi, in-point, dan payload efek. Timeline Planner (FASE 3) akan menulis ke tabel ini; Render
  Engine (FASE 4) membacanya.
- **Konfigurasi proyek diarsipkan.** Setiap simpan membuat baris `project_configs` dengan nomor versi
  unik per proyek; `projects.current_config_version` menunjuk versi aktif.
- **Penghapusan proyek.** Data milik proyek dihapus lewat cascade. `youtube_uploads.project_id` dan
  `timeline_clips.asset_id` di-`SET NULL`. `audit_logs` dipertahankan (`SET NULL`) karena bersifat
  audit. Playlist track dan assignment ikut terhapus bila aset dihapus agar tidak ada referensi
  yatim.
- **Token YouTube tidak pernah disimpan mentah.** Kolom `youtube_tokens` bernama
  `access_token_encrypted` dan `refresh_token_encrypted`; enkripsi Fernet diturunkan dari
  `YOUTUBE_TOKEN_KEY` atau `GOOGLE_OAUTH_CLIENT_SECRET` dan diimplementasikan di FASE 7.
- **Metrik yang tidak tersedia tetap `NULL`.** Kolom seperti `estimated_revenue_micros` dan
  `rpm_micros` nullable; UI wajib menampilkan "tidak tersedia" alih-alih nol palsu.

### Migrasi

- Revisi awal: `backend/migrations/versions/20261216_370e5a13a4c9_initial_schema.py`.
- Dihasilkan dengan Alembic autogenerate, lalu diuji: `upgrade head`, `check` (tidak ada drift antara
  model dan migrasi), dan `downgrade base`.
- SQL offline untuk dialek PostgreSQL berhasil dibuat (28 `CREATE TABLE` termasuk `alembic_version`).
  Penerapan ke server PostgreSQL sungguhan belum diuji di lingkungan ini.

## 4. Frontend web

| Bagian | Lokasi | Catatan |
| --- | --- | --- |
| State modul & sidebar | `apps/web/src/stores/ui.ts` | Zustand |
| Pengaturan API | `apps/web/src/stores/settings.ts` | Zustand `persist` ke `localStorage`, kunci `satset-studio-settings` |
| Query health | `apps/web/src/lib/health.ts` | TanStack Query, refetch 30 detik, retry mati agar error cepat terlihat |
| Daftar modul | `apps/web/src/lib/modules.ts` | 12 menu beserta fase dan ruang lingkup |
| Komponen | `packages/ui` | Button, Badge, Card, `cn`, token tema Tailwind v4 (pola shadcn/ui dengan CVA) |
| Klien API | `packages/api-client` | Timeout, validasi runtime respons health/proyek/aset/preset, pesan error Bahasa Indonesia (termasuk daftar validasi FastAPI) |
| Skema proyek | `packages/project-schema` | Zod ketat, `CURRENT_PROJECT_SCHEMA_VERSION = 1` |
| Query proyek | `apps/web/src/lib/projects.ts` | Klien per base URL, query key per proyek, hook daftar/detail/riwayat/aset/preset |
| Halaman proyek | `apps/web/src/pages/ProjectsPage.tsx` | Daftar, pencarian, saringan status, dialog proyek baru, impor file |
| Editor proyek | `apps/web/src/components/projects/ProjectEditor.tsx` | Form konfigurasi, auto-save debounce 900 ms, validasi Zod, duplikat/ekspor/hapus |
| Tab proyek | `ProjectHistory.tsx`, `ProjectAssets.tsx`, `ProjectPresets.tsx`, `FormControls.tsx` | Riwayat dan restore, pemindai dan kartu aset, preset, kontrol formulir |

Alamat backend dapat diubah di halaman Settings tanpa build ulang. Nilai disimpan di browser dan
query health otomatis memakai base URL baru. Saat modul berganti, halaman kembali ke posisi atas.

Tailwind CSS v4 dipakai lewat `@tailwindcss/vite`; token warna ada di `packages/ui/src/theme.css`.
Tidak ada komponen Radix tambahan; komponen yang dibutuhkan (tombol, badge, kartu, kontrol formulir)
cukup dengan pola CVA yang kompatibel dengan shadcn/ui.

Alur auto-save editor proyek:

1. Draf lokal divalidasi dengan `ProjectConfigSchema` (Zod). Bila tidak valid, auto-save berhenti
   dan pesan berbahasa Indonesia ditampilkan per field.
2. Bila valid dan berbeda dari salinan server, setelah 900 ms perubahan metadata dikirim lewat PATCH
   (bila perlu) lalu konfigurasi dikirim lewat PUT.
3. Respons server disimpan ke cache TanStack Query; daftar proyek dan riwayat versi diinvalidasi.
4. Draf hanya diganti dengan nilai hasil normalisasi server bila pengguna tidak mengetik lagi selama
   penyimpanan. Dua tab yang menyunting proyek sama belum ditangani (simpan terakhir menang).

## 5. Desktop shell

- `apps/desktop/src-tauri` adalah crate Rust Tauri 2.
- Satu perintah: `pick_folder(app: AppHandle) -> Result<Option<String>, String>`. Perintah
  memanggil `app.dialog().file().pick_folder(callback)` dan mengirim hasil lewat channel `tokio`
  ke future yang di-await, sehingga tidak memblokir main thread.
- Plugin dialog diinisialisasi di `lib.rs`; izin ada di `capabilities/default.json`
  (`core:default`, `dialog:default`). Perintah milik aplikasi sendiri (`pick_folder`) dapat dipanggil
  dari jendela utama berdasarkan mekanisme default Tauri 2.
- CSP membatasi `connect-src` ke backend lokal `127.0.0.1`/`localhost` dan HTTPS; tidak ada akses
  jaringan lain.
- Pada PHASE 1 desktop belum memanggil endpoint proyek atau scan. Pemindaian aset dijalankan backend
  dan dipicu dari web Project Manager; pengiriman path dari dialog desktop ke backend dijadwalkan
  bersama integrasi hybrid (FASE 8).
- Frontend desktop menggunakan `invoke("pick_folder")` dan menampilkan pesan jelas bila dijalankan
  di browser biasa.

## 6. Rencana hybrid (FASE 8)

Belum diimplementasikan. Rancangan yang akan dipakai:

1. Desktop melakukan registrasi perangkat dan mendapat token perangkat (disimpan aman di sisi OS).
2. Desktop membuka koneksi **keluar** (outbound) WebSocket/HTTPS ke backend. Tidak ada port masuk
   yang dibuka di komputer pengguna.
3. Web membuat pekerjaan; backend menyimpan `render_jobs` dan mengirim perintah ke perangkat yang
   sesuai organisasi.
4. Desktop memproses file lokal, mengirim progres nyata dan log; backend memperbarui status yang
   dilihat web.
5. Autentikasi perangkat, otorisasi per organisasi, dan enkripsi token diuji sebelum fitur dianggap
   selesai.

## 7. Mesin produksi (fase berikutnya)

`engine/` sudah dipisah per tanggung jawab. Alur target:

```text
Asset Scanner → Metadata Analyzer → Playlist Builder → Visual Assignment
→ Timeline Planner (satu untuk L1-L4) → Render Graph Generator → FFmpeg Worker
→ Output Validator (FFprobe) → selesai
```

Keputusan yang akan dijaga:

- Keempat mode L1–L4 memakai **satu Timeline Planner** dan menghasilkan data timeline yang sama.
- Progres render dihitung dari progres nyata FFmpeg, bukan timer.
- Encoder GPU dideteksi dan diuji; bila gagal, render jatuh ke encoder CPU dan kegagalan dicatat.
- Visualizer, Looper masking, overlay, dan teks harus dikomposisikan ke hasil akhir, bukan hanya
  pratinjau.
- Playlist tidak boleh menghilangkan atau menggandakan lagu tanpa izin pengaturan pengguna.
- Semua algoritma L1–L4 dan kompositing wajib memiliki unit test dan integration test.
