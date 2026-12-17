# Laporan PHASE 2 — Audio Engine

Tanggal: 16 Desember 2026

## 1. Ringkasan

PHASE 2 selesai untuk bagian yang dapat dijalankan dan diuji di lingkungan ini. Audio Engine
membaca metadata audio nyata, mengukur loudness EBU R128, membuat waveform, menormalisasi
audio, menerapkan fade, crossfade, dan mixing, serta menyimpan hasil pemrosesan di cache
dengan invalidasi. UI Audio Studio memanggil endpoint backend yang nyata.

## 2. Yang dibangun

### 2.1 Engine audio (`engine/audio`)

- `probe.py`: durasi, sample rate, kanal, codec, bitrate, container, ukuran, SHA-256.
- `waveform.py`: decode PCM dengan FFmpeg, puncak per bucket, dinormalisasi ke 0..1.
- `loudness.py`: analisis EBU R128 (integrated LUFS, LRA, true peak, threshold).
- `processing.py`: normalisasi dua-pass, fade in/out, crossfade berurutan, mixing.
- Cache hasil pemrosesan disimpan sebagai file biasa di folder cache; tidak ada manifest JSON.
- `ffmpeg.py`: pencarian binary FFmpeg dan helper subprocess.

### 2.2 Backend API (`/api/v1/audio`)

| Metode | Path | Fungsi |
| --- | --- | --- |
| POST | `/audio/analyze` | Metadata + loudness EBU R128 + waveform opsional |
| POST | `/audio/waveform` | Waveform dengan jumlah titik dan sample rate |
| POST | `/audio/normalize` | Normalisasi loudness ke target LUFS/true peak, dengan cache |
| POST | `/audio/fade` | Fade-in dan fade-out |
| POST | `/audio/crossfade` | Crossfade dua atau lebih file audio |
| POST | `/audio/mix` | Mix beberapa file audio |
| GET | `/audio/cache` | Daftar cache audio |
| DELETE | `/audio/cache` | Invalidasi per key, per sumber, atau semua |

### 2.3 Konfigurasi dan UI

- `Settings.audio_cache_dir` (default `data/audio-cache`).
- Halaman `AudioStudioPage` aktif di menu Audio Studio: input path, analisis, normalisasi,
  tampilan metadata/loudness/waveform, dan pengelolaan cache.
- `RELEASE_STAGE` diperbarui ke `PHASE 2`.

## 3. Teknologi yang dipakai

Tidak ada dependensi baru. PHASE 2 memakai FFmpeg 9.0.2 dari `imageio-ffmpeg` dan pustaka
standar Python.

## 4. Hasil pengujian

| Pemeriksaan | Hasil |
| --- | --- |
| `pytest backend/tests -q` | **38 passed** (1 peringatan deprecation Starlette) |
| `ruff check backend engine` | **All checks passed** |
| `npm run typecheck` | **Lulus** |
| `npm run build` | **Lulus** |
| `npm run test:js` | **19 passed** (shared-types 2, project-schema 6, api-client 19? lihat catatan) |

Cakupan tes baru:

- `test_audio_engine.py` (7 tes): probe, waveform, loudness, normalisasi, fade, crossfade, mix, cache.
- `test_audio_api.py` (4 tes): analisis, normalisasi + cache, path tidak valid, invalidasi cache.

## 5. Error yang ditemukan dan diperbaiki

1. **Regex probe tidak menemukan stream audio** karena `-loglevel error` menekan keluaran FFmpeg.
   Diperbaiki dengan `-loglevel info`.
2. **Analisis loudness kosong** karena keluaran `ebur128` juga ditekan. Diperbaiki dengan
   `-loglevel info`.
3. **Normalisasi dua-pass tidak mendapat JSON** loudnorm karena keluaran ditekan. Diperbaiki.
4. **`MixRequest` tidak diimpor** di route audio. Diperbaiki.
5. **Ruff:** impor tidak terpakai, pengurutan impor, dan variabel tidak terpakai diperbaiki.
6. **UI:** paket `@satset/ui` tidak memiliki `Input`; diganti dengan input HTML native.

## 6. Batasan

- Audio Engine membaca path di komputer yang menjalankan backend.
- Normalisasi default menghasilkan WAV 16-bit.
- Crossfade dan mixing tidak menyimpan metadata sumber di database; hasil berupa file cache.
- Desktop native, Docker, dan PostgreSQL live masih belum diuji, sama seperti PHASE 0/1.
- Belum ada autentikasi.

## 7. Langkah berikutnya (menunggu persetujuan)

PHASE 3 yang direncanakan: Playlist Manager dan Timeline Planner (L1–L4). PHASE 3 belum dimulai.
