#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR/desktop"

if [ ! -d "node_modules" ]; then
  echo "[desktop] Installing npm dependencies..."
  npm install
fi

if [ ! -d "electron/native/InterviewCopilotAudioHelper.app" ]; then
  echo "[desktop] Building native macOS 14.2+ Swift audio helper..."
  npm run build:native
fi

echo "[desktop] Starting Vite + Electron desktop app..."
exec npm run dev
