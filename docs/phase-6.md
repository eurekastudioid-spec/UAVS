# PHASE 6 — Lyrics & Karaoke dan Timeline Editor

Status: selesai untuk impor/editor lirik dan edit clip timeline.

## Yang ditambahkan

- Engine: `engine/lyrics/parser.py` mem-parse LRC, SRT, dan TXT menjadi segmen `startMs`, `endMs`,
  `text`.
- Backend lirik: CRUD `/api/v1/projects/{project_id}/lyrics` dan
  `PUT /api/v1/projects/{project_id}/lyrics/{lyrics_id}/segments`.
- Backend timeline editor: `PATCH /timeline/tracks/{track_id}`, `PATCH /timeline/clips/{clip_id}`,
  `POST /timeline/clips/{clip_id}/split`, dan `DELETE /timeline/clips/{clip_id}`.
- Preview audio: `GET /api/v1/projects/{project_id}/assets/{asset_id}/audio`.
- Render: `render.py` memakai input audio per segmen dengan `-ss`/`-t` dan concat filter audio,
  memasangkan visual berdasarkan waktu mulai clip, mengisi gap dengan layar hitam dan audio hening,
  serta memakai in point visual. Posisi, trim audio, in point, split, dan hapus clip di timeline
  berlaku pada render job berikutnya.
- Frontend: halaman `LyricsPage` dan `TimelineEditorPage`, modul sidebar `lyrics` dan `timeline`
  aktif.
- `RELEASE_STAGE` diperbarui ke `PHASE 6`.

## Fitur

### Lyrics & Karaoke

- Impor lirik LRC, SRT, dan TXT per proyek.
- LRC: timestamp baris dibaca dari `[mm:ss.xx]`; akhir segmen memakai timestamp baris berikutnya,
  baris terakhir memakai `start + 5000 ms`.
- SRT: rentang waktu dari `00:00:01,000 --> 00:00:02,500`.
- TXT: tiap baris tidak kosong menjadi segmen dengan `startMs = 0`, `endMs = 0`.
- BOM di awal file dan newline Windows/Mac dinormalisasi. Judul, nama track, dan teks segmen
  yang hanya berisi spasi ditolak.
- Editor segmen: ubah waktu mulai, waktu selesai, dan teks per baris; tambah atau hapus baris.
- Preview karaoke memakai `<audio>` dari endpoint audio aset; baris aktif disorot sesuai
  `currentTime`.
- Bahasa dan judul lirik dapat diubah; lirik dapat dihapus.

### Timeline Editor

- Menampilkan track visual dan audio beserta clip dari Timeline Planner.
- Ubah posisi mulai dan in point clip dalam detik, serta durasi clip audio.
- Validasi: durasi harus lebih dari nol, `in point + durasi` tidak boleh melebihi durasi sumber
  aset, dan clip tidak boleh bertumpang tindih dengan clip lain di track yang sama.
- Posisi clip audio yang berurutan dengan celah dirender sebagai gap hitam dan hening. Visual
  dipasangkan dengan segmen audio berdasarkan waktu mulai clip.
- Potong clip di tengah; clip kedua mendapat `in point` lanjutan dan clip setelahnya bergeser.
- Hapus clip dan rapikan posisi clip tersisa.
- Kunci track menolak perubahan clip.
- Perubahan clip dipakai oleh render job berikutnya, termasuk posisi, gap, trim audio, split
  audio, dan in point visual.

## Batasan

- Lirik belum dibakar ke video. Binary FFmpeg dari `imageio-ffmpeg` di lingkungan ini tidak
  menyertakan filter `subtitles`, `ass`, maupun `drawtext`, sehingga hasil uji filter bernilai
  `False`. Halaman Lyrics menyediakan impor, editor segmen, dan preview karaoke; komposisi lirik
  ke video menyusul.
- TXT tanpa timestamp menghasilkan segmen dengan waktu 0; pengguna perlu mengisi waktu secara
  manual sebelum preview bermakna.
- Belum ada transkripsi otomatis, gaya huruf/warna/animasi karaoke, atau rotasi 3D.
- Timeline Editor memakai input angka, belum drag and drop, zoom, snap, marker, atau undo/redo.
- Durasi clip visual belum memendekkan segmen render; panjang segmen mengikuti clip audio. Input
  durasi clip visual dinonaktifkan di UI, sedangkan posisi dan in point tetap dapat diubah.
- Visibilitas track belum dipakai render. Kontrol sembunyikan track dihapus dari UI; field
  `visible` masih tersimpan di model dan API untuk kebutuhan mendatang.

## Verifikasi

- Ruff: bersih.
- Backend: 54 passed, termasuk tes parser LRC/SRT/TXT, CRUD lirik, validasi teks kosong, stream
  audio, edit/split/hapus clip, kunci track, penolakan clip bertumpang tindih, serta render nyata
  setelah split audio dan gap.
- JavaScript: 27 passed.
- Typecheck dan build web: lulus.
- Browser: halaman Lyrics & Karaoke dan Timeline Editor diperiksa pada lebar 500 px dan 1440 px.
  Impor LRC, edit/tambah/simpan segmen lirik, stream audio (206), sorotan baris lewat seek, trim,
  split, gap clip, kunci/buka kunci track, dan hapus clip berhasil. Tidak ada overflow horizontal
  atau error konsol. Pemutaran audio penuh tidak diamati di browser headless.
- Tombol sembunyikan track dihapus karena render belum memakai visibilitas track; teks UI dan
  dokumentasi disesuaikan.
- Review ulang PHASE 6 memperbaiki: render gagal setelah split audio karena visual dipasangkan
  berdasarkan indeks, posisi clip dan gap diabaikan render, clip bertumpang tindih diterima,
  judul/nama track/teks segmen berisi spasi saja lolos validasi, dan BOM/newline lama tidak
  dinormalisasi.
- Pemeriksaan browser menambahkan umpan balik status di dekat tombol aksi: “Segmen tersimpan.”,
  “Clip tersimpan.”, “Clip dipotong menjadi dua.”, “Clip dihapus.”, “Track dikunci.”, dan
  “Kunci track dibuka.”
