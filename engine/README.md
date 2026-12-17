# engine/

Paket pemrosesan Python untuk fase produksi. Setiap subfolder adalah modul terpisah agar
tanggung jawabnya jelas dan mudah diuji.

| Folder | Tanggung jawab | Fase |
| --- | --- | --- |
| `scanner/` | Pemindaian folder, validasi file, metadata, thumbnail, durasi | 1 |
| `audio/` | Metadata audio, waveform, normalisasi EBU R128, mixing, cache | 2 |
| `playlist/` | Playlist builder, urutan, Pin Top 3, anti-duplikat, timestamp | 3 |
| `timeline/` | Timeline Planner terpusat dan algoritma L1, L2, L3, L4 | 3 |
| `rendering/` | Render graph, worker FFmpeg, encoder GPU, antrean, validasi FFprobe | 4 |
| `visual/` | Pemilihan visual, gerakan kamera, transisi, color, masking, overlay | 5 |
| `looper/` | Model loop, mask, gerakan, compositing | 5 |
| `visualizer/` | Spectrum Bars, Circular Spectrum, Waveform, Frequency Particles | 5 |
| `lyrics/` | Impor LRC/SRT/TXT, timestamp, karaoke, integrasi transkripsi | 6 |

Status per PHASE 1:

- `scanner/` **sudah berisi kode**: `scanner.py` (penelusuran folder rekursif, validasi ekstensi,
  SHA-256, batas jumlah file, klasifikasi visual/audio) dan `media.py` (probe metadata lewat
  `ffmpeg -i`, thumbnail JPEG 320×180 untuk gambar, frame video, dan waveform audio). Gambar
  divalidasi dengan Pillow. Bila FFmpeg tidak tersedia, file audio/video ditandai tidak valid
  dengan pesan yang jelas, bukan diberi metadata palsu.
- Folder lain masih kosong (hanya `.gitkeep`) dan akan diisi pada fasenya.

Dependensi mesin yang ditambahkan: `pillow` dan `imageio-ffmpeg` (menyertakan binary FFmpeg
statis). `FFMPEG_PATH` dapat diisi untuk memakai instalasi FFmpeg milik pengguna.
