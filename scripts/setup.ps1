# Menyiapkan lingkungan pengembangan dari nol (Windows PowerShell).
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

$venvPython = Join-Path (Get-Location) ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPython)) {
    Write-Host "Membuat virtual environment Python..."
    if (Get-Command py -ErrorAction SilentlyContinue) {
        py -3.12 -m venv .venv
    } else {
        python -m venv .venv
    }
}

& $venvPython -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw "Gagal memperbarui pip." }

& $venvPython -m pip install -r backend\requirements-dev.txt
if ($LASTEXITCODE -ne 0) { throw "Gagal memasang dependensi Python." }

if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host "File .env dibuat dari .env.example."
}

New-Item -ItemType Directory -Force -Path "data" | Out-Null

npm install
if ($LASTEXITCODE -ne 0) { throw "Gagal memasang dependensi JavaScript." }

& $venvPython -m alembic -c backend\alembic.ini upgrade head
if ($LASTEXITCODE -ne 0) { throw "Gagal menjalankan migrasi database." }

Write-Host ""
Write-Host "Selesai. Untuk menjalankan backend dan web:"
Write-Host "  .\.venv\Scripts\Activate.ps1"
Write-Host "  npm run dev"
Write-Host ""
Write-Host "Desktop (butuh Rust + Visual Studio Build Tools):"
Write-Host "  npm run dev:desktop"
