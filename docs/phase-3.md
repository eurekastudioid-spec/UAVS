# PHASE 3 — Playlist Manager dan Timeline Planner

Status: selesai.

## Yang ditambahkan
- Backend: CRUD playlist, track playlist, visual assignment, dan Timeline Planner L1-L4.
- Endpoint baru di bawah `/api/v1/projects/{project_id}`: `playlists`, `playlists/{id}/tracks`, `visual-assignments`, dan `timeline`.
- Frontend: halaman Playlist Manager aktif dengan pemilihan proyek, pembuatan playlist, penambahan track, dan pembuatan timeline.
- `RELEASE_STAGE` diperbarui ke `PHASE 3`.

## Mode
- L1: satu visual berulang untuk seluruh audio.
- L2: visual acak per track.
- L3: visual berurutan sinkron.
- L4: audio diacak dan visual acak.

## Verifikasi
- Ruff: bersih.
- Pytest: 39 passed.
- Typecheck web + desktop: lulus.
- Build web: lulus.
PY