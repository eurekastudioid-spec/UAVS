# PHASE 9 — Sistem Lisensi, Autentikasi, Admin, Deployment

Status: autentikasi pengguna, lisensi komersial, batas pakai, validasi lisensi perangkat, API admin,
dan Admin Dashboard sudah diimplementasikan dan diuji di backend/UI build. Desktop native dan
Docker Compose belum dijalankan di lingkungan ini.

## Yang ditambahkan

### Autentikasi dan organisasi
- Endpoint `/api/v1/auth`:
  - `POST /auth/register` — membuat pengguna, organisasi (slug unik), membership `owner`, trial
    14 hari (paket Pro), dan preset bawaan.
  - `POST /auth/login` — email dan kata sandi; mengembalikan token Bearer, organisasi, dan ringkasan
    lisensi.
  - `GET /auth/me` — pengguna, organisasi aktif, daftar organisasi, dan lisensi.
  - `POST /auth/logout` — mencabut semua token pengguna (HTTP 204).
- Kata sandi di-hash dengan PBKDF2-HMAC-SHA256 (390.000 iterasi, salt acak 16 byte), bukan plaintext.
- Token akses ditandatangani HMAC-SHA256 (`AUTH_SECRET`), berlaku `AUTH_TOKEN_TTL_HOURS` (default
  24 jam). Token berisi `sub`, `iat`, `exp`, dan `ver` (versi token pengguna). Saat logout,
  `users.token_version` dinaikkan sehingga semua token versi lama langsung ditolak HTTP 401,
  termasuk token dari sesi lain. Tidak ada secret di frontend.
- `Authorization: Bearer <token>` memisahkan data antarorganisasi. `X-Organization-Id` hanya boleh
  menunjuk organisasi tempat pengguna menjadi anggota (selain itu HTTP 403).
- Autentikasi selalu diwajibkan di luar `APP_ENV=development` dan `APP_ENV=test`. Pada
  `production`, `staging`, atau nilai lain, request tanpa Bearer token ditolak HTTP 401 walaupun
  `AUTH_REQUIRED=false`. `AUTH_REQUIRED=false` hanya mempertahankan workspace lokal dan header
  `X-Organization-Id` untuk pengembangan serta tes. Deployment publik tetap wajib memakai
  `AUTH_SECRET` acak.

### Paket dan lisensi
| Paket | Perangkat | Proyek | Render/bulan | Fitur |
| --- | --- | --- | --- | --- |
| Free | 1 | 3 | 10 | hybrid worker |
| Personal | 1 | 10 | 100 | + YouTube agent |
| Pro | 3 | 50 | 500 | + priority render |
| Agency | 10 | 200 | 2000 | + priority render |
| Enterprise | 100 | tanpa batas | tanpa batas | + priority render |

- Tabel `licenses` yang sudah ada dipakai tanpa migrasi baru: `plan`, `status` (`pending`,
  `active`, `trialing`, `superseded`, `suspended`, `revoked`), `expires_at`, `trial_ends_at`,
  `max_devices`, `offline_grace_hours`, `features`.
- Kunci lisensi berbentuk `SATSET-XXXX-XXXX-XXXX-XXXX` (alfabet tanpa karakter ambigu). Database
  hanya menyimpan hash HMAC-SHA256 dengan `LICENSE_SECRET` atau `AUTH_SECRET`. Kunci asli hanya
  ditampilkan sekali saat admin menerbitkannya.
- Endpoint `/api/v1/licenses`: `GET /plans`, `GET /current`, `POST /activate`.
- Satu organisasi memakai satu lisensi aktif; lisensi lama yang masih hidup ditandai `superseded`
  saat lisensi baru diaktifkan.
- Batas pakai diterapkan untuk request terautentikasi: pembuatan/impor/duplikasi proyek, pembuatan
  render job, dan registrasi perangkat. Pelanggaran dibalas HTTP 403 dengan pesan jelas.
- Evaluasi lisensi memakai status efektif: `trialing` yang lewat `trial_ends_at` atau lisensi yang
  lewat `expires_at` menjadi `expired`; `suspended`/`revoked` memblokir aksi.
- Perangkat memvalidasi lisensi lewat `POST /api/v1/devices/{id}/license/validate` dengan header
  `X-Device-Token`. Respons berisi `valid`, `plan`, `status`, `expiresAt`, `offlineGraceHours`
  (72 jam), dan `offlineValidUntil`.

### Desktop agent
- `apps/desktop/src/deviceAgent.ts` memanggil validasi lisensi saat mulai dan setiap heartbeat.
- Respons valid disimpan di `localStorage` sebagai masa tenggang offline. Bila server tidak dapat
  dihubungi dan masa tenggang belum lewat, agent tetap boleh merender. Bila lisensi tidak valid
  atau masa tenggang habis, perintah render dilaporkan gagal dengan pesan lisensi.
- Jendela desktop menampilkan status lisensi nyata, bukan indikator palsu.

### Admin API dan CLI
- Semua endpoint `/api/v1/admin/*` butuh pengguna `is_superadmin` (HTTP 403 untuk pengguna biasa):
  - `GET /admin/overview`
  - `GET /admin/organizations`
  - `GET /admin/users`, `PATCH /admin/users/{id}` (`isActive`)
  - `GET /admin/licenses`, `POST /admin/licenses`, `PATCH /admin/licenses/{id}`
  - `GET /admin/devices`
  - `GET /admin/audit-logs`
- `POST /admin/licenses` menerbitkan kunci untuk organisasi tertentu (`organizationId`, `plan`,
  opsional `expiresInDays`, `maxDevices`, `features`). Organisasi mengaktifkan kunci lewat web.
- `PATCH /admin/licenses/{id}` dapat mengubah status (`active`, `suspended`, `revoked`), masa
  berlaku, batas perangkat, dan fitur. Mengaktifkan lisensi juga memperbarui paket organisasi.
- CLI superadmin (dari folder `backend`):
  `python -m app.cli create-admin --email admin@example.com --password "rahasia123" --name Admin`.
  Perintah ini juga membuat organisasi `Administrasi` dengan lisensi Enterprise sehingga akun bisa
  login dan memakai web. Email yang sudah ada akan dipromosikan menjadi superadmin.
- Audit log mencatat `auth.registered`, `auth.login`, `auth.logout`, `license.created`, `license.activated`,
  `admin.license.updated`, `admin.user.updated`, `device.registered`.

### Web dan Admin Dashboard
- Web: panel **Akun dan lisensi** di halaman Settings (`apps/web/src/components/AuthPanel.tsx`) —
  daftar, masuk, keluar, melihat paket/status/pemakaian, dan mengaktifkan kunci lisensi. Token
  disimpan di penyimpanan browser dan dikirim sebagai Bearer ke semua panggilan API lewat
  `@satset/api-client`.
- Admin: aplikasi terpisah di `apps/admin` (React + Vite, port 3001) dengan tab Ringkasan,
  Organisasi, Lisensi, Pengguna, Perangkat, dan Audit log. Semua aksi memanggil endpoint nyata.
  Admin Dashboard wajib memiliki `AUTH_SECRET` sendiri di `apps/admin/.env` atau environment
  (berbeda dari backend); server dev/preview menolak start bila kosong. Jalankan
  `npm run dev:admin`; build `npm run build:admin`.

### Deployment dan installer
- Variabel lingkungan baru di `.env.example`: `AUTH_SECRET`, `AUTH_REQUIRED`,
  `AUTH_TOKEN_TTL_HOURS`, `LICENSE_SECRET`, `LICENSE_TRIAL_DAYS`, dan `AUTH_SECRET` terpisah untuk
  `apps/admin/.env`.
- `infrastructure/docker-compose.yml` meneruskan variabel di atas ke container backend.
- Untuk server publik: set `APP_ENV=production` (autentikasi otomatis diwajibkan), isi
  `AUTH_SECRET` acak, pasang HTTPS di reverse proxy, jangan buka port selain lewat proxy, dan
  jalankan satu proses backend (worker in-process).
- Installer desktop tetap dibuat dengan `npm run build:desktop` (target NSIS di
  `apps/desktop/src-tauri/target/release/bundle/nsis/`). Build installer native belum dijalankan di
  lingkungan ini karena tidak ada Rust/GTK/Windows.

## Pengujian
- `backend/tests/test_auth_license_api.py`: registrasi + trial, login (email case-insensitive,
  password salah ditolak, email ganda 409), `auth_required` menolak tanpa token, isolasi
  antarorganisasi, akses silang 403, logout mencabut semua token lama dan token baru tetap jalan,
  penerbitan kunci oleh admin, aktivasi, pencabutan, batas perangkat/proyek, lisensi kedaluwarsa,
  validasi lisensi perangkat + masa tenggang, pengguna nonaktif, overview, dan audit log.
- Migrasi `20261218_b2c3d4e5f6a7` menambah kolom `users.token_version` (default 0).
- `npm run test:js` mencakup tes klien API untuk header Bearer dan parsing login/lisensi.
- Typecheck dan build: web, desktop UI, api-client, dan admin.

## Batasan
- Belum ada refresh token, lupa kata sandi, verifikasi email, atau 2FA. Logout mencabut semua
  token pengguna di server lewat kenaikan `token_version`; token lama langsung ditolak.
- Belum ada rate limit login dan belum ada integrasi pembayaran/langganan otomatis; penerbitan
  lisensi dilakukan manual oleh superadmin. Struktur tabel siap untuk langganan.
- Masa tenggang offline memakai cache waktu dari respons server, bukan token kriptografis; klien
  desktop adalah aplikasi yang dikendalikan pengguna sendiri.
- Batas pakai hanya ditegakkan untuk request terautentikasi (Bearer). Mode workspace lokal/header
  lama tetap tanpa lisensi untuk pengembangan.
- Admin Dashboard belum dimasukkan ke Docker Compose (jalankan sebagai app Vite terpisah atau
  deploy statis sendiri); `VITE_ADMIN_API_BASE_URL` dapat diisi URL backend lengkap.
- Docker Compose, PostgreSQL live, dan aplikasi desktop native (Tauri) belum diuji di lingkungan
  Linux ini.
