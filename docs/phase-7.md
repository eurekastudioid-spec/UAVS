# PHASE 7 — YouTube Agent

Status: **selesai diuji dengan mock Google/YouTube API**. Koneksi OAuth, upload, dan analitik
sungguhan ke Google belum diverifikasi karena tidak ada kredensial Google OAuth di lingkungan
pengembangan ini.

## 1. Ringkasan

PHASE 7 menambahkan modul YouTube Agent: menghubungkan channel YouTube lewat Google OAuth 2.0,
menyimpan token terenkripsi di backend, menyiapkan draft upload dari render job yang sudah selesai,
mengunggah langsung atau menjadwalkan publikasi lewat YouTube Data API v3, dan menyinkronkan
analitik harian resmi. Kredensial Google dan token tidak pernah dikirim ke frontend.

Tidak ada migrasi baru: tabel `youtube_channels`, `youtube_tokens`, `youtube_uploads`,
`youtube_analytics`, dan `schedules` sudah ada di migrasi awal.

## 2. Fitur backend

- **OAuth 2.0** (`/youtube/oauth/start`, `/youtube/oauth/callback`):
  - State OAuth ditandatangani HMAC-SHA256 dan kedaluwarsa 600 detik.
  - Scope: `youtube.upload`, `youtube.readonly`, `yt-analytics.readonly`, dengan
    `access_type=offline` dan `prompt=consent`.
  - Callback menukar kode menjadi token, mengambil identitas channel, lalu menyimpan channel dan
    token. Halaman callback berupa HTML sederhana yang meminta pengguna kembali ke aplikasi.
  - Access token dan refresh token dienkripsi Fernet; kunci diturunkan SHA-256 dari
    `YOUTUBE_TOKEN_KEY` atau, bila kosong, dari `GOOGLE_OAUTH_CLIENT_SECRET`.
- **Manajemen channel** (`/youtube/status`, `/youtube/channels`):
  - Status `oauthConfigured`, `redirectUri`, dan jumlah channel.
  - Multi-channel per workspace: daftar, sinkronkan metadata channel, putuskan channel (token ikut
    terhapus).
  - Refresh access token otomatis saat masa berlakunya habis.
- **Draft upload** (`/projects/{id}/youtube/uploads`):
  - Hanya menerima render job berstatus `completed` dengan file output yang ada.
  - Field: channel, render job, judul (1–100 karakter), deskripsi (maks. 5.000), tag (deduplikasi,
    tiap tag maks. 50 karakter, total maks. 500), kategori, privasi (`private`, `unlisted`,
    `public`), dan jadwal opsional.
  - Upload terjadwal wajib `private`; `publishAt` dikirim ke YouTube.
  - Status upload: `draft`, `scheduled`, `queued`, `uploading`, `uploaded`, `failed`.
  - Draft atau upload gagal dapat diedit; upload gagal dikembalikan ke `draft` dan pesan errornya
    dibersihkan.
- **Publikasi dan worker**:
  - `POST .../publish` langsung memasukkan upload ke antrean (`queued`), atau `scheduled` bila
    jadwal di masa depan.
  - `POST .../cancel` mengembalikan upload `scheduled`, `queued`, atau `failed` menjadi `draft`.
  - `DELETE .../uploads/{upload_id}` menolak upload yang sedang berjalan atau sudah `uploaded`.
  - Worker in-process (`youtube_queue.py`) memilih upload `queued` atau `scheduled` yang sudah
    jatuh tempo, memakai upload resumable YouTube (streaming file per 1 MiB), lalu menyimpan
    `youtubeVideoId`, `uploadedAt`, atau pesan error.
- Pemulihan crash dan timeout:
  - Saat worker dimulai, semua upload yang tertinggal `uploading` ditandai `failed`, karena
    sebagian video mungkin sudah terkirim ke YouTube.
  - Upload yang macet saat HTTP ke YouTube melewati batas baca (`YOUTUBE_UPLOAD_TIMEOUT_SECONDS`,
    default 300 detik) ditandai `failed` oleh worker yang sama.
  - Upload gagal dapat diedit dan dipublikasikan ulang.
- **Analitik**:
  - `POST /youtube/channels/{id}/analytics/sync` dengan `{"days": 1..365}` (default 7) mengambil
    data harian channel dan menyimpannya/upsert ke `youtube_analytics`.
  - Metrik yang tidak tersedia dari API disimpan `null` dan ditampilkan sebagai
    "Tidak tersedia" (misalnya impressions, CTR, estimasi pendapatan, RPM).

## 3. Fitur web

Halaman **YouTube Agent** di web shell:

- Banner status OAuth. Bila belum dikonfigurasi, halaman menampilkan instruksi variabel lingkungan
  dan redirect URI, tanpa tombol palsu.
- Kartu channel: tombol hubungkan channel (membuka tab OAuth Google), muat ulang, daftar channel,
  pilih channel untuk analitik, sinkronkan channel, dan putuskan channel.
- Panel analitik channel terpilih: sinkronkan 7 hari dan tampilkan metrik harian; nilai kosong
  ditulis "Tidak tersedia".
- Pemilihan proyek, formulir draft upload (channel, render job selesai, judul, deskripsi, tag,
  kategori, privasi, jadwal), serta daftar upload proyek dengan aksi edit, upload/jadwalkan,
  batalkan, hapus, dan tautan video YouTube setelah terunggah. Status aktif di-poll tiap 2 detik.
- Umpan balik status dan error ditampilkan di dekat aksi terkait.

## 4. Endpoint baru

Semua di bawah `/api/v1`:

| Metode | Path | Fungsi |
| --- | --- | --- |
| GET | `/youtube/status` | Status konfigurasi OAuth dan jumlah channel |
| POST | `/youtube/oauth/start` | Mulai OAuth; mengembalikan `authorizeUrl` |
| GET | `/youtube/oauth/callback` | Callback Google; menyimpan channel dan token terenkripsi |
| GET | `/youtube/channels` | Daftar channel terhubung |
| POST | `/youtube/channels/{channel_id}/sync` | Sinkronkan metadata channel |
| DELETE | `/youtube/channels/{channel_id}` | Putuskan channel dan hapus token |
| GET | `/youtube/channels/{channel_id}/analytics` | Daftar baris analitik tersimpan (`limit`) |
| POST | `/youtube/channels/{channel_id}/analytics/sync` | Sinkronkan analitik harian |
| GET/POST | `/projects/{project_id}/youtube/uploads` | Daftar dan buat draft upload |
| PATCH/DELETE | `/projects/{project_id}/youtube/uploads/{upload_id}` | Edit draft/gagal atau hapus upload |
| POST | `/projects/{project_id}/youtube/uploads/{upload_id}/publish` | Antrekan atau jadwalkan upload |
| POST | `/projects/{project_id}/youtube/uploads/{upload_id}/cancel` | Batalkan jadwal/antrean ke draft |

## 5. Konfigurasi

Variabel baru di `.env`:

| Variabel | Keterangan |
| --- | --- |
| `GOOGLE_OAUTH_CLIENT_ID` | Client ID OAuth 2.0 (Web application) dari Google Cloud Console |
| `GOOGLE_OAUTH_CLIENT_SECRET` | Client secret OAuth 2.0 |
| `GOOGLE_OAUTH_REDIRECT_URI` | Default `http://127.0.0.1:8000/api/v1/youtube/oauth/callback`; harus sama persis dengan Authorized redirect URI di Google Cloud |
| `YOUTUBE_TOKEN_KEY` | Kunci enkripsi token; kosong = turunkan dari client secret. Mengganti kunci membuat token lama tidak dapat didekripsi |
| `YOUTUBE_POLL_SECONDS` | Interval polling worker upload; default `5` |
| `YOUTUBE_UPLOAD_TIMEOUT_SECONDS` | Batas waktu upload yang macet di status `uploading` sebelum ditandai gagal oleh recovery berkala; default `300` |

Langkah menyiapkan Google Cloud:

1. Buat project di Google Cloud Console, aktifkan **YouTube Data API v3** dan **YouTube Analytics
   API**.
2. Atur OAuth consent screen; tambahkan akun penguji bila aplikasi masih berstatus testing.
3. Buat **OAuth 2.0 Client ID** tipe **Web application**, lalu tambahkan redirect URI di atas.
4. Isi `GOOGLE_OAUTH_CLIENT_ID` dan `GOOGLE_OAUTH_CLIENT_SECRET` di `.env`, restart backend.
5. Buka halaman YouTube Agent, klik **Hubungkan channel**, selesaikan izin Google, lalu klik
   **Muat ulang channel**.

## 6. Pengujian

Tes baru ada di `backend/tests/test_youtube_api.py` (8 tes):

- Tanda tangan, kedaluwarsa, dan penolakan state OAuth.
- Enkripsi/dekripsi token.
- Callback OAuth memakai mock `exchange_code`/`fetch_channel`; token tersimpan terenkripsi dan bukan
  plaintext; callback dengan state palsu ditolak.
- Validasi draft upload (judul kosong, jadwal non-private, total tag berlebih), edit, publish,
  worker upload sukses, dan penolakan hapus upload `uploaded`.
- Upload terjadwal tidak langsung diproses, pembatalan ke draft, kegagalan worker, dan edit ulang
  upload gagal.
- Sinkronisasi channel, refresh token otomatis, sinkronisasi analitik dengan metrik kosong
  (`null`), dan daftar analitik.
- `youtube_client.upload_video` memakai sesi resumable dan mengirim byte file yang benar melalui
  `httpx.MockTransport`.

Hasil: 66 tes backend lulus, 27 tes JavaScript lulus, Ruff bersih, typecheck dan build web lulus.

## 7. Batasan dan belum diverifikasi

- **Belum diverifikasi terhadap Google sungguhan**: tidak ada kredensial Google OAuth di lingkungan
  ini, jadi alur izin Google, upload nyata, dan penarikan analitik nyata belum dijalankan. Tes
  memakai mock pada batas client HTTP/service.
- Halaman YouTube Agent hanya dicek terhadap backend lokal tanpa kredensial Google; status belum
  dikonfigurasi dan tata letak diperiksa di browser, tetapi alur OAuth nyata tidak.
- Belum ada endpoint upload thumbnail atau playlist YouTube; modul ini juga belum menghapus video
  dari YouTube.
- Upload memakai worker in-process; jalankan satu proses backend. Jika proses mati saat upload
  `uploading`, recovery saat startup menandai upload tersebut `failed`. Timeout baca HTTP juga
  dapat menandai upload macet sebagai `failed`.
- Sinkronisasi analitik mengambil metrik level channel harian; analitik per video belum dibuat.
- Batas 500 karakter tag dihitung dari gabungan tag yang sudah dideduplikasi dan dipisahkan koma.
- Channel dapat dihubungkan ulang; token lama ditimpa untuk channel Google yang sama di workspace
  yang sama.
