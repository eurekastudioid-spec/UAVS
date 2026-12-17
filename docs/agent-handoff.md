# Agent Handoff — ULTIMATE AUTO VIDEO STUDIO

Status: PHASE 0, PHASE 1, and PHASE 2 are complete. Continue with PHASE 3 (Playlist Manager / Timeline Planner). Do not rebuild earlier phases unless needed.

## Project
- Name: ULTIMATE AUTO VIDEO STUDIO
- Stack: React + TypeScript + Vite + Tailwind + shadcn/ui + Zustand + TanStack Query; Tauri 2/Rust; FastAPI + SQLAlchemy + Alembic + SQLite/PostgreSQL; FFmpeg.
- Branch: `freebuff/ac3f4f712a07712b3559c6ed` (local only, no remote).

## Read first
- `README.md`
- `docs/phase-1.md`
- `docs/architecture.md`

## Run commands
- Setup once: `bash scripts/setup.sh` (Windows: `.\scripts\setup.ps1`)
- Dev (web + API): `npm run dev`
- Web only: `npm run dev:web`
- Desktop: `npm run dev:desktop` (needs Rust)
- Backend tests: `.venv/bin/python -m pytest backend/tests -q`
- Python lint: `.venv/bin/python -m ruff check backend engine`
- JS tests: `npm run test:js`
- Typecheck: `npm run typecheck`
- Build: `npm run build`

## PHASE 1 summary
- Project Manager: create, edit, duplicate, export, import, delete.
- Config Manager: versioned config, auto-save, history, restore.
- Asset Scanner: validates real media files, reads metadata, creates thumbnails.
- Presets: 3 built-in + user presets.
- Local workspace is created on first use with 3 built-in presets.

## Known limits
- Desktop native build not tested (Rust not available in original VM).
- Docker and PostgreSQL live not tested.
- Scanner runs in backend and reads backend filesystem.
- No FFprobe; metadata comes from `ffmpeg -i`.
- No authentication; `X-Organization-Id` only separates data.
- Auto-save does not handle two tabs editing the same project.
- Export does not include media files.
- Render and playlist settings are saved but not executed yet.

## Next step
Start PHASE 3: Playlist Manager and Timeline Planner. Keep earlier phases and tests passing.
