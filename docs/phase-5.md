# PHASE 5 — Visual Studio, Looper, Visualizer

Status: selesai untuk bagian visual dasar.

## Yang ditambahkan
- Backend: pengaturan visual per proyek di `GET/PUT /api/v1/projects/{project_id}/visual-settings`.
- Engine: `engine/visual/filters.py` membangun filter FFmpeg nyata untuk gerakan kamera, color grading, transisi fade, dan visualizer.
- Render: `render.py` membaca pengaturan visual proyek dan memakainya di render job.
- Frontend: halaman Video Studio, Looper Studio, dan Visualizer memakai endpoint yang sama.
- `RELEASE_STAGE` diperbarui ke `PHASE 5`.

## Fitur
- Gerakan kamera: Ken Burns, zoom in/out, dan pan kiri/kanan/atas/bawah dengan kekuatan 1.0x sampai 2.0x.
- Color grading: brightness, contrast, dan saturation.
- Transisi fade in/out antarsegmen.
- Loop visual video yang lebih pendek dari audio.
- Visualizer: waveform, frequency bars, dan spectrum dengan warna, posisi, serta transparansi.

## Batasan
- Looper saat ini mengulang seluruh visual video, belum mengedit objek atau mask.
- Spectrum memakai warna bawaan FFmpeg; pilihan warna berlaku untuk waveform dan bars.
- Masking objek, overlay logo, greenscreen, dan efek partikel belum dibangun.

## Verifikasi
- Pytest: 49 passed, termasuk tes API visual dan render nyata dengan tiga model visualizer.
- Ruff: bersih.
- Typecheck dan build web: lulus.
- Halaman Video Studio, Looper Studio, dan Visualizer diperiksa di browser pada lebar kecil dan besar. Simpan pengaturan berhasil dan nilai tersimpan di backend.
- Perbaikan dari pemeriksaan browser: status modul aktif di sidebar, pesan "Pengaturan tersimpan" yang terbawa antarseksi, dan tampilan input warna saat nonaktif.
