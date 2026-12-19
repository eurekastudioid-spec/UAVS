# ULTIMATE AUTO VIDEO STUDIO

Software produksi video dan otomatisasi YouTube: **desktop agent** untuk bekerja dengan file lokal,
**web app** untuk manajemen, dan **backend API** sebagai jembatan keduanya.

> **Status saat ini: PHASE 11 selesai (Batch Render, Overlay Logo, dan Pemulihan Job).**
> Audio Engine, Playlist Manager, Timeline Planner L1–L4, Render Queue dengan batch, visual efek
> dan overlay logo, editor lirik dan timeline, YouTube Agent, Hybrid Worker, serta sistem akun
> dan lisensi sudah aktif. Lihat [docs/phase-11.md](docs/phase-11.md) untuk rincian dan batasan.

![Project Manager](docs/screenshots/project-manager-1440.png)

## Yang sudah bekerja

**PHASE 0 — fondasi**

- Monorepo npm workspaces + paket Python: `apps/`, `packages/`, `backend/`, `engine/`,
  `infrastructure/`, `docs/`, `scripts/`, `tests/`.
- Backend FastAPI dengan `GET /api/v1/health` yang memeriksa database dan revisi migrasi, OpenAPI di
  `/docs`, dan CORS terbatas.
- Database 27 tabel (SQLAlchemy 2 + Alembic). SQLite lokal; PostgreSQL didukung lewat `DATABASE_URL`.
- Web shell React dengan 12 menu sidebar, Dashboard status nyata, Settings untuk mengubah dan menguji
  alamat backend, halaman modul yang jujur tanpa tombol palsu, tema gelap navy, responsif.
- Kontrak bersama: tipe health (`@satset/shared-types`), skema proyek berversi Zod
  (`@satset/project-schema`), klien HTTP bertipe (`@satset/api-client`), komponen UI ala shadcn/ui
  (`@satset/ui`).
- Desktop shell Tauri 2 + Rust dengan perintah native `pick_folder`, izin minimum, dan CSP.
- Docker Compose untuk PostgreSQL, Redis, backend, dan web (nginx).

**PHASE 1 — Project Manager, Config Manager, Asset Scanner**

- **Project Manager** di web: daftar proyek dengan pencarian dan saringan status, buat proyek dengan
  preset awal, ubah identitas, duplikat, ekspor, impor, dan hapus dengan konfirmasi.
- **Config Manager**: konfigurasi proyek berversi (`schemaVersion 1`) dengan validasi Zod di web dan
  Pydantic ketat di backend. Auto-save (debounce 900 ms), riwayat versi, lihat JSON, dan pulihkan
  versi lama tanpa menghapus riwayat. Menyimpan isi yang sama tidak menambah versi.
- **Preset**: tiga preset bawaan (YouTube 1080p 30fps, 1080p 60fps, 4K 60fps H.265) dan preset
  milik pengguna. Preset hanya menimpa pengaturan render dan playlist.
- **Ekspor/impor** dokumen JSON `satset-studio.project` formatVersion 1. Nama yang bentrok saat
  impor diberi akhiran `(impor)`.
- **Pemindai aset** (`engine/scanner`): validasi file, metadata nyata (durasi, resolusi, FPS, codec,
  bitrate, sample rate, kanal, SHA-256), thumbnail JPEG 320×180 untuk gambar, frame video, dan
  waveform audio. File rusak ditandai tidak valid dengan pesan jelas. Rescan menyinkronkan aset dan
  membersihkan thumbnail aset yang hilang.
- **Isolasi data awal**: workspace lokal dibuat otomatis; header `X-Organization-Id` memisahkan data
  antarorganisasi di API (belum menjadi batas keamanan karena autentikasi baru ada di FASE 9).
- **Pengujian**: tes backend (pytest), tes JavaScript (Vitest), typecheck, dan build.

**PHASE 2 — Audio Engine**

- **Audio Studio** di web: pilih proyek dan aset audio, lalu jalankan analisis atau normalisasi.
- **Analisis audio** (`engine/audio`): metadata nyata, loudness EBU R128, waveform, dan cache audio.
- **Normalisasi** ke target LUFS dengan true peak dan LRA; hasil disimpan di cache dan metadata aset.
- **Cache audio** dapat dilihat dan dikosongkan dari halaman Audio Studio.

**PHASE 3 — Playlist Manager dan Timeline Planner**

- **Playlist Manager** di web: buat playlist, tambah track audio, dan atur urutan track.
- **Timeline Planner** dengan empat mode: L1 satu visual berulang, L2 visual acak, L3 visual berurutan,
  dan L4 audio serta visual acak.
- Dukungan Pin Top 3, hindari duplikat, target durasi, dan visual assignment per proyek.

**PHASE 4 — Render Queue**

- **Render Queue** di web: pilih proyek, buat render job, pantau progres, batalkan job, dan lihat log.
- **Render FFmpeg** di backend: encoder probe dengan fallback ke `libx264`, antrean worker in-process,
  progres nyata, pembatalan, dan validasi file output.
- Hasil render disimpan di folder output proyek di bawah `data/renders/`.

**PHASE 5 — Visual Studio, Looper, Visualizer**

- **Video Studio** di web: gerakan kamera (Ken Burns, zoom, pan), color grading (brightness, contrast,
  saturation), dan transisi fade antarsegmen.
- **Looper Studio**: visual video yang lebih pendek dari audio diulang sampai durasi segmen selesai.
- **Visualizer**: waveform, frequency bars, dan spectrum dengan warna, posisi, serta transparansi.
- Pengaturan visual disimpan per proyek dan dipakai langsung oleh render job berikutnya.

**PHASE 6 — Lyrics & Karaoke dan Timeline Editor**

- **Lyrics & Karaoke** di web: impor lirik LRC, SRT, atau TXT, edit timestamp dan teks per baris,
  simpan, hapus, dan cek sinkronisasi dengan audio proyek lewat preview karaoke.
- **Parser lirik** (`engine/lyrics`): LRC dengan timestamp baris, SRT dengan rentang waktu, dan TXT
  tanpa waktu. Segmen disimpan di database dan dapat diganti seluruhnya lewat API.
- **Preview audio** aset proyek lewat `GET /projects/{id}/assets/{asset_id}/audio`.
- **Timeline Editor** di web: ubah posisi dan in point clip, ubah durasi clip audio, potong clip
  di tengah, hapus clip, serta kunci track. Clip yang bertumpang tindih ditolak.
- **Render mengikuti timeline**: posisi clip, gap (layar hitam dan hening), trim serta in point
  audio, dan in point visual dipakai saat render job berikutnya.

**PHASE 7 — YouTube Agent**

- **Koneksi channel** lewat Google OAuth 2.0 resmi (`youtube.upload`, `youtube.readonly`,
  `yt-analytics.readonly`). State OAuth ditandatangani HMAC dan kedaluwarsa 600 detik.
- **Token terenkripsi** di backend dengan Fernet (kunci dari `YOUTUBE_TOKEN_KEY` atau client
  secret). Access token di-refresh otomatis; kredensial tidak pernah dikirim ke frontend.
- **Multi-channel**: daftar channel, sinkronkan metadata, putuskan channel, dan pilih channel
  untuk analitik. Tanpa kredensial Google, UI menampilkan status belum dikonfigurasi.
- **Draft upload** dari render job `completed` yang file output-nya ada: channel, judul,
  deskripsi, tag, kategori, privasi, dan jadwal opsional. Upload terjadwal wajib `private`.
- **Upload langsung atau terjadwal** lewat YouTube Data API v3 dengan upload resumable dari worker
  in-process. Status: `draft`, `scheduled`, `queued`, `uploading`, `uploaded`, `failed`; draft atau
  upload gagal bisa diedit dan dikembalikan ke draft.
- **Sinkronisasi analitik harian** channel lewat YouTube Analytics API. Metrik yang tidak tersedia
  disimpan `null` dan ditampilkan "Tidak tersedia".
- Detail kontrak dan batasan: [docs/phase-7.md](docs/phase-7.md).

**PHASE 8 — Hybrid Worker**

- Perangkat desktop terdaftar dengan token sendiri, heartbeat, dan polling perintah lewat koneksi
  keluar (tanpa membuka port di komputer pengguna).
- Render job dapat dikirim ke perangkat (`deviceId`); desktop merender dengan FFmpeg lokal,
  melaporkan progres, mengunggah hasil secara streaming, dan backend memvalidasi hasil dengan
  FFprobe. Sisa file `.part` dibersihkan saat server mulai.
- Detail: [docs/phase-8.md](docs/phase-8.md).

**PHASE 9 — Autentikasi, Lisensi, Admin**

- Akun pengguna (register, login, token Bearer), isolasi data antarorganisasi berdasarkan
  membership, dan panel **Akun dan lisensi** di halaman Settings web.
- Paket komersial Free, Personal, Pro, Agency, Enterprise dengan batas perangkat, proyek, dan
  render per bulan; trial 14 hari untuk organisasi baru; kunci lisensi `SATSET-...` hanya disimpan
  sebagai hash HMAC di database.
- Validasi lisensi perangkat dengan masa tenggang offline 72 jam; desktop menolak render bila
  lisensi tidak aktif dan masa tenggang habis.
- CLI superadmin (`python -m app.cli create-admin`), API `/api/v1/admin/*`, dan Admin Dashboard di
  `apps/admin` (`npm run dev:admin`) untuk organisasi, lisensi, pengguna, perangkat, dan audit log.
- Detail, batasan, dan langkah deployment: [docs/phase-9.md](docs/phase-9.md).

**PHASE 10 — Integrasi Penuh, Perbaikan Bug, Optimasi, Rilis**

- Render job memakai seluruh konfigurasi render proyek (`resolution`, `fps`, `videoCodec`,
  `encoder`, bitrate) dengan override dari payload; Render Queue web memuat resolusi dan mode awal
  dari konfigurasi proyek.
- Encoder GPU dipilih sesuai preferensi dan otomatis fallback ke encoder CPU bila gagal saat
  encode; fallback dicatat di log job. Probe encoder di-cache per path FFmpeg.
- Error tak terduga di worker render menandai job `failed` dengan pesan, bukan tertinggal di
  `running`. Query aset timeline digabung menjadi satu query.
- Tes integrasi baru: render nyata L1–L4, default konfigurasi proyek, urutan/pemilihan encoder,
  fallback GPU ke CPU, kegagalan worker, dan alur akun penuh sampai logout.
- Detail, checklist acceptance test, dan batasan: [docs/phase-10.md](docs/phase-10.md).

**PHASE 11 — Batch Render, Overlay Logo, dan Pemulihan Job**

- **Batch render**: `POST /projects/{id}/render-batches` membuat satu batch berisi job untuk mode
  `L1`–`L4` sekaligus (opsional `deviceId` untuk perangkat hybrid). Status batch (`queued`,
  `running`, `completed`, `partial`, `failed`, `cancelled`) dihitung dari job-jobnya; kuota lisensi
  diperiksa untuk seluruh mode dalam batch. Tombol **Mulai batch L1–L4** ada di Render Queue web.
- **Overlay logo**: CRUD `/projects/{id}/overlays` untuk logo gambar (posisi, lebar, transparansi,
  margin). Logo aktif ditempel ke video oleh FFmpeg saat render dan ikut dikirim ke perangkat
  hybrid. Kartu **Overlay logo** ada di Visual Studio (Video Studio).
- **Pemulihan job macet**: saat backend mulai, job `running` yang tertinggal ditandai `failed`
  dengan log, dan job `queued` lokal dimasukkan ulang ke antrean worker.
- Tes baru: CRUD overlay dan validasi aset, pemeriksaan piksel logo pada frame hasil render, batch
  L1+L2 sampai selesai, batas kuota per jumlah render, pemulihan job, dan render spec hybrid dengan
  overlay.
- Tanpa migrasi baru. Detail dan batasan: [docs/phase-11.md](docs/phase-11.md).

## Prasyarat

| Kebutuhan | Versi yang dipakai di pengembangan |
| --- | --- |
| Node.js + npm | Node 24.22.1, npm 11.19.1 (minimal Node 22) |
| Python | 3.12 |
| Desktop (Windows 10/11 64-bit) | Rust via rustup, Microsoft C++ Build Tools, WebView2 |
| Opsional | Docker + Docker Compose, PostgreSQL 17, Redis 7 |

FFmpeg tidak perlu dipasang manual: paket `imageio-ffmpeg` di `backend/requirements.txt`
menyertakan binary FFmpeg statis. Instalasi FFmpeg sendiri dapat dipakai lewat `FFMPEG_PATH`.

## Mulai cepat

### Windows (PowerShell)

```powershell
.\scripts\setup.ps1
.\.venv\Scripts\Activate.ps1
npm run dev
```

### Linux / macOS

```bash
bash scripts/setup.sh
source .venv/bin/activate
npm run dev
```

Lalu buka:

- Web shell: <http://localhost:3000>
- Dokumentasi API: <http://127.0.0.1:8000/docs>
- Health: <http://127.0.0.1:8000/api/v1/health>

`npm run dev` menjalankan backend (port 8000) dan web Vite (port 3000) sekaligus. Vite memproksikan
`/api` ke backend, jadi web memakai base URL relatif `/api/v1`.

### Langkah manual (jika tidak memakai skrip)

```bash
python3 -m venv .venv
source .venv/bin/activate                  # Windows: .venv\Scripts\Activate.ps1
python -m pip install -r backend/requirements-dev.txt
cp .env.example .env                       # Windows: Copy-Item .env.example .env
npm install
python -m alembic -c backend/alembic.ini upgrade head
npm run dev
```

## Perintah penting

| Perintah | Fungsi |
| --- | --- |
| `npm run dev` | Jalankan backend + web shell |
| `npm run dev:api` | Jalankan backend saja (`uvicorn --reload`) |
| `npm run dev:web` | Jalankan web Vite saja |
| `npm run dev:desktop` | Jalankan desktop Tauri (butuh Rust & prasyarat Tauri) |
| `npm run build` | Typecheck + build web dan UI desktop |
| `npm run build:desktop` | Build installer Windows NSIS (butuh Rust) |
| `npm run typecheck` | Typecheck TypeScript web dan desktop |
| `npm run db:upgrade` | Terapkan migrasi Alembic |
| `npm run db:downgrade` | Kembalikan skema ke kosong (hati-hati: menghapus tabel) |
| `npm run test` | Semua tes backend + JavaScript |
| `npm run test:python` | Tes backend (pytest) |
| `npm run test:js` | Tes paket JavaScript (Vitest) |
| `npm run lint:python` | Ruff untuk `backend` dan `engine` |

Jalankan perintah Python setelah virtual environment diaktifkan.

## Endpoint API

Semua di bawah `/api/v1`:

| Metode | Path | Fungsi |
| --- | --- | --- |
| GET | `/health` | Status layanan, database, dan revisi migrasi |
| GET/POST | `/projects` | Daftar (dengan `q`, `status`) dan buat proyek |
| POST | `/projects/import` | Impor dokumen ekspor proyek |
| GET/PATCH/DELETE | `/projects/{id}` | Detail, ubah metadata, hapus proyek |
| POST | `/projects/{id}/duplicate` | Duplikasi proyek |
| PUT | `/projects/{id}/config` | Simpan konfigurasi sebagai versi baru |
| GET | `/projects/{id}/configs` | Riwayat versi konfigurasi |
| GET | `/projects/{id}/configs/{version}` | Isi satu versi |
| POST | `/projects/{id}/configs/{version}/restore` | Pulihkan versi sebagai versi baru |
| GET | `/projects/{id}/export` | Ekspor proyek sebagai JSON |
| GET | `/projects/{id}/assets` | Daftar aset proyek |
| POST | `/projects/{id}/scan` | Pindai folder visual/audio (`{"folder","kind"}`) |
| GET | `/projects/{id}/assets/{asset_id}/thumbnail` | Thumbnail JPEG aset |
| GET | `/projects/{id}/assets/{asset_id}/audio` | Stream audio aset untuk preview |
| GET/POST | `/presets` | Daftar dan buat preset |
| DELETE | `/presets/{id}` | Hapus preset milik pengguna |
| POST | `/projects/{id}/audio/analyze` | Analisis metadata, loudness, dan waveform aset audio |
| POST | `/projects/{id}/audio/normalize` | Normalisasi aset audio ke target LUFS |
| GET/DELETE | `/audio/cache` | Daftar dan kosongkan cache audio |
| GET/POST | `/projects/{id}/playlists` | Daftar dan buat playlist |
| PATCH/DELETE | `/projects/{id}/playlists/{playlist_id}` | Ubah atau hapus playlist |
| GET/POST | `/projects/{id}/playlists/{playlist_id}/tracks` | Daftar dan tambah track playlist |
| PATCH/DELETE | `/projects/{id}/playlists/{playlist_id}/tracks/{track_id}` | Ubah atau hapus track |
| GET/POST | `/projects/{id}/visual-assignments` | Daftar dan buat visual assignment |
| DELETE | `/projects/{id}/visual-assignments/{assignment_id}` | Hapus visual assignment |
| POST | `/projects/{id}/timeline/plan` | Buat timeline dari playlist (L1–L4) |
| GET | `/projects/{id}/timeline` | Detail timeline proyek |
| PATCH | `/projects/{id}/timeline/tracks/{track_id}` | Ubah nama, kunci, atau visibilitas track |
| PATCH | `/projects/{id}/timeline/clips/{clip_id}` | Ubah posisi, durasi, atau in point clip |
| POST | `/projects/{id}/timeline/clips/{clip_id}/split` | Potong clip di titik waktu |
| DELETE | `/projects/{id}/timeline/clips/{clip_id}` | Hapus clip |
| GET/POST | `/projects/{id}/render-jobs` | Daftar dan buat render job |
| GET | `/projects/{id}/render-jobs/{job_id}` | Detail render job |
| POST | `/projects/{id}/render-jobs/{job_id}/cancel` | Batalkan render job |
| GET | `/projects/{id}/render-jobs/{job_id}/logs` | Log render job |
| GET/POST | `/projects/{id}/render-batches` | Daftar dan buat batch render L1–L4 |
| GET | `/projects/{id}/render-batches/{batch_id}` | Detail batch beserta job-jobnya |
| GET/POST | `/projects/{id}/overlays` | Daftar dan tambah overlay logo |
| PATCH/DELETE | `/projects/{id}/overlays/{overlay_id}` | Ubah atau hapus overlay logo |
| GET/PUT | `/projects/{id}/visual-settings` | Ambil dan simpan pengaturan visual proyek |
| GET/POST | `/projects/{id}/lyrics` | Daftar dan impor dokumen lirik |
| GET/PATCH/DELETE | `/projects/{id}/lyrics/{lyrics_id}` | Detail, ubah, atau hapus lirik |
| PUT | `/projects/{id}/lyrics/{lyrics_id}/segments` | Ganti seluruh segmen lirik |
| GET | `/youtube/status` | Status konfigurasi OAuth dan jumlah channel |
| POST | `/youtube/oauth/start` | Mulai OAuth Google; mengembalikan `authorizeUrl` |
| GET | `/youtube/oauth/callback` | Callback Google; menyimpan channel dan token terenkripsi |
| GET | `/youtube/channels` | Daftar channel terhubung |
| POST | `/youtube/channels/{channel_id}/sync` | Sinkronkan metadata channel |
| DELETE | `/youtube/channels/{channel_id}` | Putuskan channel dan hapus token |
| GET | `/youtube/channels/{channel_id}/analytics` | Daftar analitik tersimpan |
| POST | `/youtube/channels/{channel_id}/analytics/sync` | Sinkronkan analitik harian |
| GET/POST | `/projects/{id}/youtube/uploads` | Daftar dan buat draft upload |
| PATCH/DELETE | `/projects/{id}/youtube/uploads/{upload_id}` | Edit draft/gagal atau hapus upload |
| POST | `/projects/{id}/youtube/uploads/{upload_id}/publish` | Antrekan atau jadwalkan upload |
| POST | `/projects/{id}/youtube/uploads/{upload_id}/cancel` | Batalkan jadwal/antrean ke draft |

Header opsional `X-Organization-Id` memilih organisasi. Tanpa header, API memakai workspace lokal
yang dibuat otomatis. Lihat [docs/phase-1.md](docs/phase-1.md) sampai
[docs/phase-7.md](docs/phase-7.md) untuk kontrak lengkap.

## Struktur repositori

```text
satset-studio/
├─ apps/
│  ├─ admin/                 # disediakan untuk Admin Dashboard (FASE 9)
│  ├─ desktop/               # Tauri 2 shell + frontend React (port dev 1420)
│  │  └─ src-tauri/          # Rust: Cargo.toml, lib.rs, tauri.conf.json, capabilities, icons
│  └─ web/                   # Web shell React + Vite + Tailwind (port dev 3000)
│     └─ src/
│        ├─ components/projects/   # ProjectEditor, ProjectHistory, ProjectAssets, ProjectPresets
│        ├─ pages/                 # Dashboard, Projects, Audio, Playlist, Lyrics, Timeline, Render, Visual, YouTube, Settings
│        ├─ lib/                   # modules, health, projects (query hooks), format, errors
│        └─ stores/                # ui, settings
├─ backend/
│  ├─ app/
│  │  ├─ api/routes/         # health, projects, presets, assets, audio, playlists, timeline, lyrics, render, visual, youtube
│  │  ├─ core/               # konfigurasi
│  │  ├─ db/                 # Base, engine, session
│  │  ├─ models/             # 27 tabel SQLAlchemy per domain
│  │  ├─ schemas/            # kontrak Pydantic (health, projects, assets, audio, playlists, timeline, lyrics, render, visual, youtube)
│  │  ├─ services/           # workspace, projects, presets, assets, audio, playlists, timeline, lyrics, render, visual, youtube + youtube_queue
│  │  └─ main.py
│  ├─ migrations/            # Alembic env + versi migrasi
│  ├─ tests/                 # pytest (health, schema, projects, assets, audio, playlists, timeline, lyrics, render, visual, youtube)
│  ├─ alembic.ini
│  ├─ requirements.txt
│  └─ requirements-dev.txt
├─ engine/                   # modul Python mesin produksi
│  ├─ scanner/               # AKTIF (FASE 1): scanner.py, media.py
│  ├─ audio/                 # AKTIF (FASE 2): probe, loudness, waveform, processing
│  ├─ visual/                # AKTIF (FASE 5): filter kamera, warna, fade, visualizer
│  ├─ lyrics/                # AKTIF (FASE 6): parser LRC, SRT, TXT
│  ├─ youtube/               # AKTIF (FASE 7): state OAuth HMAC
│  └─ playlist/ timeline/ rendering/ looper/ visualizer/  # modul pendukung fase 3-5
├─ packages/
│  ├─ api-client/            # @satset/api-client (health, projects, presets, assets)
│  ├─ project-schema/        # @satset/project-schema (schemaVersion = 1)
│  ├─ shared-types/          # @satset/shared-types
│  ├─ timeline-core/         # disediakan untuk FASE 3/6
│  └─ ui/                    # @satset/ui (Button, Badge, Card, tema)
├─ infrastructure/           # docker-compose.yml, Dockerfile backend/web, nginx.conf
├─ docs/                     # arsitektur, laporan PHASE 0-7, tangkapan layar
├─ scripts/                  # setup.sh, setup.ps1, generate_icons.py
├─ tests/                    # disediakan untuk tes integrasi/E2E lintas modul
├─ data/                     # database SQLite lokal + thumbnails (tidak di-commit)
├─ package.json              # npm workspaces + skrip root
└─ tsconfig.base.json
```

## Pemindai aset dan FFmpeg

- Format visual: MP4, MOV, MKV, WebM, AVI, JPG, JPEG, PNG, WebP, BMP.
- Format audio: MP3, WAV, FLAC, AAC, M4A, OGG.
- Gambar divalidasi dan dibuat thumbnail-nya dengan Pillow. Audio/video diperiksa dengan FFmpeg
  (`ffmpeg -i` untuk metadata, frame video dan waveform audio untuk thumbnail).
- Bila FFmpeg tidak tersedia, file audio/video ditandai **tidak valid** dengan pesan yang jelas.
- Pemindaian berjalan di backend, membaca folder di komputer tempat backend berjalan. File asli
  tidak diubah atau dipindahkan. Thumbnail disimpan di `data/thumbnails/` (dapat diubah lewat
  `THUMBNAIL_DIR`).
- Batas default 2.000 file media per pemindaian (`ASSET_SCAN_MAX_FILES`). File tersembunyi dan
  symlink dilewati.

## Desktop (Tauri 2)

Desktop shell berada di `apps/desktop`. Frontend React-nya dapat dibangun di lingkungan ini
(`npm run build:desktop-ui`). Untuk menjalankan jendela native di Windows 10/11:

1. Pasang [Rust](https://rustup.rs/) dan **Visual Studio C++ Build Tools** (Desktop development with
   C++). WebView2 sudah tersedia di Windows 10/11 yang diperbarui.
2. Jalankan backend di komputer yang sama: `npm run dev:api`.
3. Aktifkan venv lalu jalankan `npm run dev:desktop`.
4. Untuk installer: `npm run build:desktop` (target NSIS di `apps/desktop/src-tauri/target/release/bundle/nsis/`).

Yang dilakukan shell desktop saat ini:

- Memeriksa `GET {VITE_DESKTOP_API_BASE_URL}/health` (default `http://127.0.0.1:8000/api/v1`).
- Memanggil perintah Rust `pick_folder` yang membuka dialog folder bawaan sistem dan hanya
  mengembalikan path. Tidak ada file yang dibaca atau diubah dari jendela desktop.
- Pemindaian aset dijalankan oleh backend lewat Project Manager di web. Pengiriman path folder dari
  dialog desktop ke backend dijadwalkan bersama integrasi hybrid (FASE 8).

**Belum diverifikasi:** kompilasi Rust/Tauri dan dialog native tidak dapat dijalankan di lingkungan
pengembangan Linux ini karena Rust, Cargo, dan pustaka webkit2gtk tidak tersedia. Lihat
[docs/phase-1.md](docs/phase-1.md) bagian 8.

## Docker Compose (PostgreSQL + Redis + backend + web)

```bash
docker compose -f infrastructure/docker-compose.yml up --build
```

- Web: <http://localhost:3000> (nginx, memproksikan `/api/` ke backend)
- API: <http://127.0.0.1:8000/docs>
- PostgreSQL: `localhost:5432`, database/user default `satset` / `satset`, password default
  `satset_local_dev` (**hanya untuk pengembangan lokal**; ganti lewat variabel lingkungan
  `POSTGRES_PASSWORD`).
- Redis disiapkan tetapi belum dipakai.
- Backend menjalankan `alembic upgrade head` otomatis saat container mulai. Image backend menyalin
  `backend/` dan `engine/`, memasang paket sistem `ffmpeg` (termasuk `ffprobe`) untuk validasi
  output hybrid, dan menyimpan thumbnail di volume `backenddata` (`/app/data/thumbnails`).
- Semua port hanya di-bind ke `127.0.0.1`.

Docker tidak tersedia di lingkungan pengembangan ini, jadi Compose belum dijalankan. Migrasi sudah
diuji terhadap SQLite; SQL offline PostgreSQL dihasilkan pada PHASE 0 dan skema tidak berubah sejak
PHASE 0. Checklist verifikasi Windows, Tauri, Docker, dan PostgreSQL ada di
[docs/windows-verification.md](docs/windows-verification.md).

## Konfigurasi

Semua variabel dijelaskan di `.env.example`.

| Variabel | Dipakai oleh | Keterangan |
| --- | --- | --- |
| `DATABASE_URL` | Backend | Default SQLite `sqlite:///./data/satset.db`; PostgreSQL: `postgresql+psycopg://user:pass@host:5432/db` |
| `CORS_ORIGINS` | Backend | Daftar origin dipisahkan koma |
| `THUMBNAIL_DIR` | Backend | Folder thumbnail aset; default `<root>/data/thumbnails` |
| `FFMPEG_PATH` | Backend | Path FFmpeg; kosong = binary dari `imageio-ffmpeg` |
| `ASSET_SCAN_MAX_FILES` | Backend | Batas file media per pemindaian; default 2000 |
| `GOOGLE_OAUTH_CLIENT_ID` | Backend | Client ID OAuth 2.0 Google untuk YouTube Agent |
| `GOOGLE_OAUTH_CLIENT_SECRET` | Backend | Client secret OAuth 2.0 Google |
| `GOOGLE_OAUTH_REDIRECT_URI` | Backend | Default `http://127.0.0.1:8000/api/v1/youtube/oauth/callback`; samakan di Google Cloud |
| `YOUTUBE_TOKEN_KEY` | Backend | Kunci enkripsi token YouTube; kosong = turunkan dari client secret |
| `YOUTUBE_POLL_SECONDS` | Backend | Interval polling worker upload YouTube; default `5` |
| `AUTH_SECRET` | Backend | Kunci tanda tangan token login dan hash kunci lisensi; wajib diganti untuk publik |
| `APP_ENV` | Backend | `development`/`test` = mode pengembangan; nilai lain (misalnya `production`) selalu mewajibkan Bearer token |
| `AUTH_REQUIRED` | Backend | `true` = semua endpoint data wajib Bearer token; `false` hanya berlaku di `development`/`test` (workspace lokal) |
| `AUTH_TOKEN_TTL_HOURS` | Backend | Umur token login (jam); default `24` |
| `LICENSE_SECRET` | Backend | Kunci hash kunci lisensi; kosong = pakai `AUTH_SECRET` |
| `LICENSE_TRIAL_DAYS` | Backend | Lama trial organisasi baru (hari); default `14` |
| `VITE_API_BASE_URL` | Web | Kosong = `/api/v1` (lewat proxy). Isi URL lengkap untuk build produksi tanpa proxy |
| `AUTH_SECRET` | Admin | Wajib di `apps/admin/.env` atau environment; server admin menolak start bila kosong. Harus beda dari secret backend |
| `VITE_ADMIN_API_BASE_URL` | Admin | Kosong = `/api/v1` (lewat proxy Vite). Isi URL lengkap untuk deploy terpisah |
| `VITE_DESKTOP_API_BASE_URL` | Desktop | Default `http://127.0.0.1:8000/api/v1` |

PHASE 0–6 berjalan tanpa API key. YouTube Agent (PHASE 7) membutuhkan kredensial Google OAuth
(`GOOGLE_OAUTH_CLIENT_ID`, `GOOGLE_OAUTH_CLIENT_SECRET`) dan redirect URI yang terdaftar di
Google Cloud Console; tanpa itu UI menampilkan status belum dikonfigurasi. Langkah lengkap ada di
[docs/phase-7.md](docs/phase-7.md).

## Keamanan dan batasan

- **Autentikasi selalu wajib di luar `development`/`test`.** Set `APP_ENV=production` (atau nilai
  lain selain `development`/`test`) dan isi `AUTH_SECRET` acak, lalu pasang HTTPS di reverse
  proxy. `AUTH_REQUIRED=false` hanya membuka workspace lokal dan header `X-Organization-Id` pada
  `APP_ENV=development` atau `test`; jangan buka port 8000 ke internet dalam mode itu.
- **Admin Dashboard wajib punya `AUTH_SECRET` sendiri.** Isi `AUTH_SECRET` berbeda di
  `apps/admin/.env` atau environment sebelum `npm run dev:admin`; tanpa itu server admin menolak
  start.
- Kunci lisensi asli hanya ditampilkan sekali oleh admin; database menyimpan hash HMAC-nya.
  Tidak ada master license key di frontend. CLI `python -m app.cli create-admin` membuat superadmin.
- Rahasia tidak boleh masuk ke repo. `.env` diabaikan Git.
- Pemindai membaca folder yang path-nya dikirim ke backend. Jalankan backend hanya di komputer
  tepercaya dan jangan ekspos endpoint scan ke jaringan publik.
- Auto-save belum menangani dua tab yang menyunting proyek sama secara bersamaan (simpan terakhir
  menang).
- Semua tombol produksi palsu sengaja tidak dibuat. Modul yang belum aktif hanya menampilkan ruang
  lingkup dan status.
- Render Queue memakai worker in-process. Jalankan satu proses backend untuk antrean render.
- Visual Studio belum mendukung masking objek, greenscreen, atau efek partikel. Overlay logo
  gambar sudah didukung (PHASE 11), tetapi overlay video dan animasi belum ada. Looper mengulang
  seluruh visual video, belum mengedit objek atau mask.
- Lirik belum dibakar ke video: filter `drawtext`/`subtitles` butuh font sistem, dan lingkungan
  pengembangan Linux ini tidak memiliki font sehingga fitur belum dapat diuji. PHASE 6 menyediakan
  impor, editor segmen, dan preview karaoke; komposisi lirik ke video menyusul.
- Timeline Editor memakai input angka, belum drag and drop, zoom, atau undo/redo. Track terkunci
  menolak perubahan clip.
- Untuk clip visual, durasi segmen mengikuti clip audio; posisi dan in point visual tetap dipakai.
  Durasi clip visual belum memendekkan segmen render.
- YouTube Agent belum diuji terhadap Google sungguhan karena tidak ada kredensial OAuth di
  lingkungan pengembangan; alur OAuth, upload, dan analitik diuji dengan mock. Token disimpan
  terenkripsi di database, tetapi belum ada endpoint thumbnail atau playlist YouTube dan belum ada
  penghapusan video dari YouTube.
- Worker upload YouTube berjalan in-process; jalankan satu proses backend. Upload yang macet di
  status `uploading` saat proses mati dipulihkan otomatis saat worker mulai. Analitik baru level
  channel harian.
- Job render yang `running` saat proses backend mati ditandai `failed` saat backend mulai ulang dan
  job `queued` lokal dimasukkan ulang ke antrean. Job lokal yang macet saat proses masih hidup
  dihentikan watchdog heartbeat (`RENDER_STALL_TIMEOUT_SECONDS`). Perintah desktop hybrid tanpa
  aktivitas lebih lama dari `DEVICE_COMMAND_TIMEOUT_SECONDS` ditandai gagal beserta job-nya, dan
  FFmpeg desktop dihentikan setelah 120 detik tanpa progres. Timeout desktop belum dikompilasi di
  VM Linux (tidak ada Cargo).
- Desktop native, Docker Compose, dan PostgreSQL live belum diuji di lingkungan pengembangan ini.
- Admin Dashboard (`apps/admin`) berjalan terpisah dari Docker Compose web; lihat
  [docs/phase-9.md](docs/phase-9.md). Belum ada refresh token, lupa kata sandi, verifikasi email,
  atau integrasi pembayaran otomatis.

## Pengujian

```bash
source .venv/bin/activate
npm run test
npm run lint:python
npm run typecheck
npm run build
```

Hasil terakhir (PHASE 11): 102 tes backend lulus dan 2 di-skip (cek biner `ffmpeg`/`ffprobe` di
lingkungan bersih, butuh biner asli), 29 tes JavaScript lulus, Ruff bersih, typecheck lulus, build
web/admin/desktop UI lulus. Rincian dan batasan ada di [docs/phase-11.md](docs/phase-11.md)
dan [docs/phase-10.md](docs/phase-10.md). Dokumen arsitektur ada di [docs/architecture.md](docs/architecture.md).
