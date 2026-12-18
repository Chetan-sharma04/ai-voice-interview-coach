#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR/backend"

if [ ! -d ".venv" ]; then
  echo "[backend] Creating Python 3.12 virtualenv via uv..."
  uv venv --python 3.12
  uv sync --dev
fi

echo "[backend] Running Alembic database migrations..."
.venv/bin/alembic upgrade head

echo "[backend] Starting FastAPI on http://127.0.0.1:8765 ..."
exec .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8765
