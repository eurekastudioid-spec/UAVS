# apps/admin — Admin Dashboard (PHASE 9)

Aplikasi web terpisah untuk **superadmin**: ringkasan data, daftar organisasi, penerbitan dan
pengelolaan kunci lisensi, status pengguna, perangkat, dan audit log.

## Menjalankan

1. Buat superadmin (dari folder `backend`, venv aktif):

   ```bash
   python -m app.cli create-admin --email admin@example.com --password "kata-sandi-kuat" --name Admin
   ```

2. Jalankan backend di `http://127.0.0.1:8000`.
3. Isi `AUTH_SECRET` khusus Admin Dashboard di `apps/admin/.env` (atau environment shell).
   Nilainya wajib beda dari `AUTH_SECRET` backend. Server admin menolak start bila kosong.

   ```bash
   # apps/admin/.env
   AUTH_SECRET=<nilai acak>
   ```

4. Jalankan admin: `npm run dev:admin` (port 3001, proxy `/api` ke backend) atau build dengan
   `npm run build:admin`.

Login memakai email dan kata sandi superadmin. Token disimpan di `localStorage` browser. Ganti
`VITE_ADMIN_API_BASE_URL` untuk backend terpisah; default `/api/v1` lewat proxy Vite.

Semua data diambil dari endpoint nyata `/api/v1/admin/*`. Tidak ada master license key atau data
palsu di aplikasi ini. Kunci lisensi baru hanya ditampilkan sekali saat diterbitkan; database hanya
menyimpan hash HMAC-nya.
