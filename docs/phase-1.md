# Laporan PHASE 1 — Project Manager, Config Manager, dan Asset Scanner

Tanggal: 16 Desember 2026

## 1. Ringkasan

PHASE 1 selesai untuk bagian yang dapat dijalankan dan diverifikasi di lingkungan pengembangan ini.
Project Manager sudah aktif di web: proyek dapat dibuat, diubah, diduplikasi, diekspor, diimpor,
dan dihapus. Konfigurasi proyek disimpan berversi dengan auto-save, riwayat, dan pemulihan versi.
Preset bawaan dan preset pengguna tersedia. Pemindai aset memvalidasi file media nyata, membaca
metadata dan durasi, membuat thumbnail, dan menandai file rusak.

Yang **belum** dapat diverifikasi di lingkungan ini tetap sama seperti PHASE 0:

| Hal | Status | Alasan |
| --- | --- | --- |
| Kompilasi Rust / jendela Tauri / dialog native | Belum diuji | Rust, Cargo, webkit2gtk, dan rsvg2 tidak tersedia di VM Linux ini |
| PostgreSQL live | Belum diuji | Server PostgreSQL tidak tersedia; skema tidak berubah di PHASE 1 |
| Docker Compose | Belum diuji | Docker tidak tersedia di VM ini; Dockerfile dan Compose sudah disesuaikan |
| Installer Windows NSIS | Belum dibuat | Memerlukan Rust di Windows 10/11 |
| Pemindaian folder langsung dari desktop | Belum ada | Desktop masih mengirim health check dan path folder; integrasi hybrid di FASE 8 |

Tidak ada fitur fase produksi (audio engine, playlist builder, timeline planner, render FFmpeg,
YouTube, lisensi) yang diklaim selesai. Pengaturan render dan playlist di PHASE 1 baru disimpan dan
divalidasi, belum dirender.

## 2. Yang dibangun

### 2.1 Backend API (`/api/v1`)

| Metode | Path | Fungsi |
| --- | --- | --- |
| GET | `/projects?q=&status=` | Daftar proyek dengan pencarian nama dan saringan status |
| POST | `/projects` | Buat proyek + konfigurasi versi 1 |
| POST | `/projects/import` | Impor dokumen ekspor menjadi proyek baru |
| GET | `/projects/{id}` | Detail proyek + konfigurasi aktif + jumlah aset |
| PATCH | `/projects/{id}` | Ubah nama, deskripsi, status (ganti nama membuat versi konfigurasi baru) |
| DELETE | `/projects/{id}` | Hapus proyek, konfigurasi, aset, dan file thumbnail |
| POST | `/projects/{id}/duplicate` | Duplikasi proyek dengan konfigurasi aktif sebagai versi 1 |
| PUT | `/projects/{id}/config` | Simpan konfigurasi tervalidasi sebagai versi baru |
| GET | `/projects/{id}/configs` | Riwayat versi konfigurasi |
| GET | `/projects/{id}/configs/{version}` | Isi lengkap satu versi |
| POST | `/projects/{id}/configs/{version}/restore` | Pulihkan versi lama sebagai versi baru |
| GET | `/projects/{id}/export` | Ekspor dokumen JSON (`satset-studio.project`, formatVersion 1) |
| GET | `/projects/{id}/assets` | Daftar aset proyek |
| POST | `/projects/{id}/scan` | Pindai folder visual atau audio |
| GET | `/projects/{id}/assets/{asset_id}/thumbnail` | Thumbnail JPEG aset |
| GET | `/presets` | Daftar preset (bawaan + milik pengguna) |
| POST | `/presets` | Simpan preset dari pengaturan render dan playlist |
| DELETE | `/presets/{id}` | Hapus preset milik pengguna (preset bawaan dilindungi) |

Semua endpoint proyek, aset, dan preset dibatasi per organisasi. Setiap perubahan penting dicatat di
`audit_logs`.

### 2.2 Config Manager

- **Validasi ganda.** Web memvalidasi dengan Zod (`@satset/project-schema`), backend memvalidasi
  dengan Pydantic mode ketat (`extra="forbid"`, `strict=True`). Field asing, FPS tidak didukung,
  bitrate di luar 500–200.000 kbps (video) atau 64–512 kbps (audio), mode selain L1–L4, dan
  `schemaVersion` selain 1 ditolak.
- **Versi.** Setiap simpan yang berbeda membuat baris baru di `project_configs` dengan nomor versi
  unik per proyek. Menyimpan isi yang sama tidak menambah versi.
- **Pemulihan non-destruktif.** Memulihkan versi lama menambah versi baru; riwayat tidak dihapus.
- **Ganti nama.** Mengganti nama lewat PATCH juga mengarsipkan versi konfigurasi dengan nama baru
  agar `config.name` selalu sama dengan nama proyek.
- **Ekspor/impor.** Dokumen ekspor memuat format, versi format, waktu ekspor, generator, metadata
  proyek, dan konfigurasi. Impor memvalidasi ulang seluruh dokumen. Bila nama sudah dipakai, nama
  baru diberi akhiran `(impor)`, `(impor 2)`, dan seterusnya. Aset tidak ikut diekspor karena file
  media berada di komputer pengguna.
- **Preset.** Tiga preset bawaan berisi pengaturan nyata: YouTube 1080p 30fps, YouTube 1080p 60fps,
  dan YouTube 4K 60fps H.265. Preset hanya menimpa bagian `render` dan `playlist`; folder tetap milik
  proyek. Preset pengguna dapat dibuat dan dihapus; preset bawaan tidak dapat dihapus.

### 2.3 Pemindai aset (`engine/scanner`)

- **Format visual:** MP4, MOV, MKV, WebM, AVI, JPG, JPEG, PNG, WebP, BMP.
- **Format audio:** MP3, WAV, FLAC, AAC, M4A, OGG.
- **Validasi:** ekstensi dikenal, file tidak kosong, gambar diverifikasi Pillow, audio/video
  diperiksa FFmpeg. File rusak tetap dicatat sebagai aset dengan `isValid: false` dan pesan
  kesalahan yang jelas.
- **Metadata nyata:** durasi, lebar × tinggi, FPS, codec video/audio, bitrate, sample rate, jumlah
  kanal, container, format gambar, dan SHA-256.
- **Thumbnail JPEG 320×180:** gambar (Pillow), frame video pada detik ≤1 (FFmpeg), dan waveform
  audio (FFmpeg `showwavespic`). Thumbnail disimpan di `data/thumbnails/` dan disajikan lewat
  endpoint yang dibatasi per proyek.
- **Sinkronisasi:** memindai ulang folder yang sama memperbarui baris aset; aset dari folder itu
  yang filenya sudah hilang akan dihapus beserta thumbnail-nya. Memindai folder audio tidak
  menghapus aset visual, dan sebaliknya.
- **Batas:** rekursif, melewati file/direktori tersembunyi dan symlink, maksimal 2.000 file media
  per pemindaian (dapat diubah lewat `ASSET_SCAN_MAX_FILES`).
- **FFmpeg:** memakai `FFMPEG_PATH` bila diisi, lalu binary statis dari paket `imageio-ffmpeg`
  (FFmpeg 9.0.2 di lingkungan ini). Bila FFmpeg tidak tersedia, file audio/video ditandai tidak
  valid dengan pesan "FFmpeg tidak tersedia"; tidak ada metadata yang dikarang.

### 2.4 Isolasi data awal

- Tanpa header `X-Organization-Id`, request memakai workspace lokal (slug `local`) yang dibuat sekali
  saat pertama dipakai, lengkap dengan pengguna lokal, keanggotaan, tiga preset bawaan, dan audit
  log `workspace.bootstrap`.
- Dengan header `X-Organization-Id`, request hanya melihat data organisasi tersebut. ID organisasi
  yang tidak ada menghasilkan 404. Proyek, konfigurasi, aset, thumbnail, dan preset organisasi lain
  tidak dapat dibaca, diubah, atau dihapus (diuji).
- **Ini bukan batas keamanan.** Belum ada autentikasi; siapa pun yang dapat memanggil API dapat
  mengirim header organisasi mana pun. Autentikasi dan otorisasi penuh dijadwalkan FASE 9.

### 2.5 Web Project Manager

- Daftar proyek dengan pencarian (debounce 250 ms), saringan status, jumlah aset, penanda aset tidak
  valid, versi konfigurasi, dan waktu pembaruan.
- Dialog "Proyek baru" dengan pilihan preset awal. Tombol "Impor proyek" membaca file JSON (maksimal
  1 MB) dan menampilkan pesan kesalahan yang jelas.
- Editor proyek dengan tab **Konfigurasi**, **Riwayat**, dan **Aset**:
  - Identitas proyek, folder visual/audio/output, render (resolusi, FPS, codec, encoder, kontrol
    bitrate, bitrate video/audio), dan playlist (mode L1–L4, acak, Pin Top 3, izin duplikat, target
    durasi, random seed).
  - Auto-save dengan debounce 900 ms untuk perubahan valid; isian tidak valid menampilkan pesan
    berbahasa Indonesia dan tidak disimpan. Tombol "Simpan sekarang" dan "Coba simpan lagi" tersedia.
  - Aksi Duplikat, Ekspor (unduh file `.satset-project.json`), dan Hapus dengan konfirmasi.
  - Riwayat versi: lihat JSON, pulihkan versi lama.
  - Preset: terapkan, simpan dari pengaturan saat ini, hapus preset milik pengguna.
  - Aset: tombol pindai per folder, ringkasan hasil pindai, saringan Semua/Visual/Audio/Tidak valid,
    kartu aset dengan thumbnail, durasi, ukuran, resolusi, codec, FPS, kanal, SHA-256, dan pesan
    kesalahan untuk file rusak.
- Halaman modul lain tetap berupa halaman informatif tanpa tombol produksi palsu. Dashboard
  diperbarui ke PHASE 1.

## 3. File yang dibuat dan diubah

### Baru

- `engine/__init__.py`, `engine/scanner/__init__.py`, `engine/scanner/scanner.py`,
  `engine/scanner/media.py`
- `backend/app/schemas/projects.py`, `backend/app/schemas/assets.py`
- `backend/app/services/__init__.py`, `workspace.py`, `projects.py`, `presets.py`, `assets.py`
- `backend/app/api/deps.py`, `backend/app/api/routes/projects.py`, `presets.py`, `assets.py`
- `backend/tests/test_projects.py`, `backend/tests/test_assets.py`
- `apps/web/src/pages/ProjectsPage.tsx`
- `apps/web/src/components/projects/ProjectEditor.tsx`, `ProjectHistory.tsx`, `ProjectAssets.tsx`,
  `ProjectPresets.tsx`, `FormControls.tsx`
- `apps/web/src/lib/projects.ts`
- `docs/phase-1.md`, `docs/screenshots/project-manager-1440.png`,
  `docs/screenshots/project-assets-1440.png`

### Diubah

- `backend/app/api/router.py`, `backend/app/core/config.py`, `backend/app/services/projects.py`
  (pembersihan thumbnail saat hapus), `backend/requirements.txt`, `backend/pyproject.toml`
- `backend/tests/conftest.py` (override `get_settings` dengan folder thumbnail sementara)
- `packages/api-client/src/index.ts` + tes, `packages/api-client/package.json`
- `packages/project-schema/src/index.ts` (ekspor tipe `ProjectFolders`, `ProjectRender`,
  `ProjectPlaylist`)
- `packages/shared-types/src/index.ts` (`RELEASE_STAGE = "PHASE 1"`)
- `packages/ui/src/button.tsx` (varian `danger`)
- `apps/web/src/App.tsx`, `lib/modules.ts`, `lib/format.ts`, `pages/DashboardPage.tsx`,
  `pages/ModulePage.tsx`, `pages/SettingsPage.tsx`, `components/Sidebar.tsx`
- `apps/desktop/src/App.tsx` (teks batas PHASE 1)
- `infrastructure/backend.Dockerfile`, `infrastructure/docker-compose.yml`, `.env.example`,
  `engine/README.md`, `package.json`, `README.md`, `docs/architecture.md`
- `docs/screenshots/dashboard-1440.png` (diperbarui)

Tidak ada migrasi baru: seluruh tabel yang dibutuhkan (`projects`, `project_configs`, `assets`,
`presets`, `audit_logs`) sudah dibuat pada migrasi awal PHASE 0.

## 4. Teknologi yang ditambahkan

| Komponen | Versi | Kegunaan |
| --- | --- | --- |
| Pillow | 12.3.0 | Validasi gambar, dimensi, thumbnail gambar |
| imageio-ffmpeg | 0.6.x (FFmpeg statis 9.0.2) | Probe metadata audio/video dan pembuatan thumbnail frame/waveform |
| `@satset/project-schema` di `@satset/api-client` | workspace | Validasi runtime konfigurasi proyek pada respons API |

Tidak ada dependensi JavaScript eksternal baru.

## 5. Perintah menjalankan aplikasi

```bash
# sekali saja (memasang Pillow + imageio-ffmpeg dari requirements)
bash scripts/setup.sh            # Windows: .\scripts\setup.ps1
source .venv/bin/activate        # Windows: .\.venv\Scripts\Activate.ps1

# backend + web
npm run dev                      # web http://localhost:3000, API http://127.0.0.1:8000
```

Di lingkungan ini backend dijalankan dengan:

```bash
.venv/bin/python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

## 6. Hasil pengujian

| Pemeriksaan | Hasil |
| --- | --- |
| `pytest backend/tests -q` | **25 passed** (1 peringatan deprecation Starlette TestClient tentang httpx) |
| `ruff check backend engine` | **All checks passed** |
| `npm run typecheck` (web + desktop) | **Lulus** |
| `npm run build` | **Lulus** — web 499,09 kB JS (gzip 147,01 kB) + 61,26 kB CSS; UI desktop 397,82 kB JS (gzip 120,87 kB) + 32,57 kB CSS |
| `npm run test:js` | **27 passed** — shared-types 2, project-schema 6, api-client 19 |
| `alembic upgrade head` / `check` / `downgrade base` (tes migrasi) | **Lulus** (skema tidak berubah) |
| Health lewat proxy Vite `/api/v1/health` | `status: ok`, SQLite, revisi `370e5a13a4c9` |

Cakupan tes backend baru:

- `test_projects.py` (7 tes): bootstrap workspace lokal, isolasi antarorganisasi, CRUD, versi
  konfigurasi, deduplikasi simpan, riwayat, pemulihan, ganti nama, validasi payload tidak valid,
  duplikasi, ekspor/impor (termasuk format/versi salah dan nama bentrok), preset bawaan/pengguna,
  pencarian dan saringan status, daftar endpoint OpenAPI.
- `test_assets.py` (8 tes): metadata nyata MP4/MP3/WAV/PNG/JPG/WebP, thumbnail JPEG 320×180,
  file rusak, folder bersarang, file tersembunyi dan non-media dilewati, batas jumlah file, folder
  tidak ada/bukan folder, perilaku tanpa FFmpeg, upsert/rescan, pembersihan aset dan thumbnail yang
  hilang, hapus proyek membersihkan thumbnail, isolasi aset dan thumbnail antarorganisasi, pesan
  kesalahan API.

Pengujian browser (Playwright, 1440×900, terhadap backend + web yang berjalan):

1. Dashboard menampilkan badge PHASE 1, status "Sehat", dan tombol "Buka Project Manager".
2. Membuat proyek "Lagu Senja Vol. 1" dengan preset 4K 60fps H.265; nilai awal 2160p, 60 fps, L2
   tampil di formulir.
3. Mengisi folder dan mengubah pengaturan; bitrate 300 ditolak dengan pesan
   "Bitrate video: harus 500 sampai 200.000 kbps." dan tombol simpan nonaktif. Setelah diperbaiki,
   auto-save menyimpan versi 2.
4. Perubahan kedua (target durasi) tersimpan sebagai versi 3. Tab Riwayat menampilkan versi 3, 2, 1;
   "Lihat" menampilkan JSON versi 1; "Pulihkan" membuat versi 4 dan mengembalikan formulir ke isi
   versi 1.
5. Folder diisi ulang (versi 5). Pemindaian folder visual: 4 file (2 gambar, 2 video) valid dengan
   metadata dan thumbnail. Pemindaian folder audio: 3 file, 2 valid, 1 tidak valid (`rusak.mp3`).
   Enam thumbnail tampil (320×180); aset visual tetap ada setelah scan audio.
6. Preset "Gaya Senja 720p" disimpan dari pengaturan saat ini, diterapkan kembali, preset bawaan
   "YouTube 1080p 60fps" diterapkan (versi 7), preset pengguna diterapkan (versi 8), lalu preset
   pengguna dihapus. Preset bawaan tidak memiliki tombol hapus.
7. Ekspor menghasilkan file `Lagu-Senja-Vol.-1.satset-project.json` (1.026 byte) dengan isi sesuai.
   Impor file yang sama membuat proyek "Lagu Senja Vol. 1 (impor)" dengan konfigurasi dan folder
   yang sama, riwayat mulai versi 1. Duplikasi membuat "(impor) (Salinan)".
8. Kedua proyek salinan dihapus lewat konfirmasi; proyek asli tetap ada. Pencarian "senja"
   menemukan proyek; pencarian tanpa hasil dan saringan "Aktif" menampilkan pesan kosong yang benar.
9. Halaman dimuat ulang: proyek, konfigurasi versi 8, folder, dan 7 aset tetap ada; 6 thumbnail
   tetap termuat.
10. Halaman Settings tetap berfungsi ("Terhubung dan sehat"). Setelah data uji dibersihkan, daftar
    proyek menampilkan keadaan kosong yang benar.

Tangkapan layar: [project-manager-1440.png](screenshots/project-manager-1440.png),
[project-assets-1440.png](screenshots/project-assets-1440.png),
[dashboard-1440.png](screenshots/dashboard-1440.png).

## 7. Error yang ditemukan dan diperbaiki

1. **Scan audio menghapus aset visual proyek.** Sinkronisasi awalnya membandingkan semua aset proyek
   dengan hasil scan satu jenis folder. Diperbaiki: sinkronisasi hanya untuk `kind` yang dipindai.
   Diuji dengan scan visual lalu audio pada proyek yang sama.
2. **URL thumbnail dari klien API kehilangan base URL.** `assetThumbnailUrl` awalnya mengembalikan
   path tanpa `/api/v1`. Diperbaiki dan ditambah tes.
3. **Tipe `ProjectRender` dan `ProjectPlaylist` tidak diekspor** oleh `@satset/project-schema`
   sehingga typecheck klien gagal. Tipe ditambahkan.
4. **Folder kosong berisi spasi menghasilkan HTTP 400, bukan 422.** Validator `AssetScanRequest`
   sekarang memangkas spasi dan menolak folder kosong sebagai kesalahan validasi.
5. **Pesan FFmpeg tidak tersedia terlalu umum.** Probe sekarang memeriksa keberadaan executable dan
   mengembalikan pesan "FFmpeg tidak tersedia" yang jelas.
6. **File thumbnail tertinggal di disk setelah proyek dihapus.** Layanan hapus proyek sekarang
   menghapus file thumbnail milik aset proyek; tes memverifikasi file hilang.
7. **Pesan validasi bitrate kurang spesifik.** Pesan sekarang menyebut rentang yang benar
   (500–200.000 kbps untuk video, 64–512 kbps untuk audio, bilangan bulat positif untuk target
   durasi).
8. **Docker backend tidak menyalin paket `engine/`** sehingga `import engine` akan gagal di
   container, dan folder thumbnail default tidak dapat ditulis pengguna container. Dockerfile
   sekarang menyalin `engine/` ke `/app/engine`, membuat `/app/data`, dan Compose memakai volume
   `backenddata` dengan `THUMBNAIL_DIR=/app/data/thumbnails`. Belum dijalankan karena Docker tidak
   tersedia.

## 8. Batasan dan hal yang belum diuji

1. **Desktop native belum diuji.** Kode Rust/Tauri tidak berubah sejak PHASE 0 dan belum pernah
   dikompilasi di lingkungan ini. Pemindaian aset dijalankan oleh backend, bukan oleh jendela
   desktop. Di Windows, folder lokal dapat dipindai selama backend berjalan di komputer yang sama.
2. **Browser tidak dapat membaca path folder sendiri.** Path folder diketik di formulir dan dibaca
   oleh backend. Bila backend berjalan di komputer lain, yang dipindai adalah filesystem komputer
   backend. Integrasi dialog folder desktop ke pemindai dijadwalkan bersama hybrid worker (FASE 8).
3. **FFprobe belum dipakai.** Metadata audio/video dibaca dari keluaran `ffmpeg -i`. Format umum
   (MP4/MOV/MKV/WebM/AVI, MP3/WAV/FLAC/AAC/M4A/OGG) diuji; container atau codec yang tidak lazim
   dapat gagal dibaca dan akan ditandai tidak valid, bukan diberi data palsu. Validasi output
   dengan FFprobe dijadwalkan FASE 4.
4. **Belum ada autentikasi.** Header `X-Organization-Id` hanya memisahkan data, bukan mengamankan
   API. Jangan buka port backend ke internet.
5. **Auto-save belum menangani konflik antar-tab.** Dua tab yang menyunting proyek yang sama secara
   bersamaan dapat saling menimpa (simpan terakhir menang). Belum ada penguncian atau penggabungan.
6. **Ekspor tidak menyertakan aset dan file media.** Hanya metadata proyek dan konfigurasi.
7. **Render dan playlist belum berjalan.** Pengaturan encoder, bitrate, dan mode L1–L4 baru
   disimpan dan divalidasi. Belum ada pemrosesan audio, penyusunan playlist, atau render video.
8. **Preset bawaan hanya dibuat untuk workspace lokal.** Organisasi lain yang dibuat lewat header
   mulai tanpa preset sampai alur pembuatan organisasi (FASE 9) menambahkan preset.
9. **Belum ada penghapusan aset satu per satu.** Aset mengikuti isi folder saat dipindai ulang.
10. **Docker, PostgreSQL live, dan Compose belum dijalankan** di lingkungan ini. Perubahan Docker
    hanya diperiksa secara statis.
11. **Pengujian memakai media buatan sendiri** (gambar, MP4 H.264/AAC, MP3, WAV, file rusak).
    File nyata pengguna dengan ukuran besar, nama Unicode, atau path Windows belum diuji.

## 9. Yang masih membutuhkan konfigurasi atau tindakan pengguna

1. **Tidak ada konfigurasi wajib baru.** FFmpeg sudah tersedia lewat `imageio-ffmpeg` setelah
   `pip install -r backend/requirements-dev.txt` (atau `scripts/setup.*`).
2. **Opsional:** isi `FFMPEG_PATH` di `.env` bila ingin memakai instalasi FFmpeg sendiri, misalnya
   `C:\ffmpeg\bin\ffmpeg.exe` di Windows. Isi `ASSET_SCAN_MAX_FILES` bila folder berisi lebih dari
   2.000 file media. Isi `THUMBNAIL_DIR` bila ingin menyimpan thumbnail di lokasi lain.
3. **Windows + Rust** tetap diperlukan untuk menjalankan desktop native dan membuat installer
   (lihat `docs/phase-0.md` bagian 8).
4. **Docker/PostgreSQL:** jalankan Compose di mesin yang memiliki Docker untuk menguji backend
   dengan PostgreSQL dan volume thumbnail.

## 10. Langkah berikutnya (menunggu persetujuan)

PHASE 2 yang direncanakan: Audio Engine — pembacaan metadata audio lanjutan, waveform, normalisasi
EBU R128, target loudness, true peak, fade/crossfade, mixing, cache audio, dan invalidasi cache.
PHASE 2 belum dimulai.
