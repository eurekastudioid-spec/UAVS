#!/usr/bin/env bash
# Menyiapkan lingkungan pengembangan dari nol (Linux/macOS).
set -euo pipefail

cd "$(dirname "$0")/.."

if ! command -v python3 >/dev/null 2>&1; then
  echo "python3 tidak ditemukan. Pasang Python 3.12 terlebih dahulu." >&2
  exit 1
fi

if ! command -v npm >/dev/null 2>&1; then
  echo "npm tidak ditemukan. Pasang Node.js 22 atau lebih baru." >&2
  exit 1
fi

if [ ! -d .venv ]; then
  python3 -m venv .venv
fi

.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r backend/requirements-dev.txt

if [ ! -f .env ]; then
  cp .env.example .env
  echo "File .env dibuat dari .env.example."
fi

mkdir -p data
npm install

.venv/bin/python -m alembic -c backend/alembic.ini upgrade head

echo
echo "Selesai. Untuk menjalankan backend dan web:"
echo "  source .venv/bin/activate"
echo "  npm run dev"
