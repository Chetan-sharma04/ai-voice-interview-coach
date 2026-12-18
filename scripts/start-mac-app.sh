#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

# 1. Restart local backend cleanly so latest code and seeded knowledge load
EXISTING_PIDS="$(pgrep -f "uvicorn app.main:app.*8765" || true)"
if [ -n "$EXISTING_PIDS" ]; then
  echo "[mac-app] Stopping previous backend instance..."
  kill $EXISTING_PIDS 2>/dev/null || true
  sleep 0.6
fi

"$ROOT_DIR/scripts/start-backend.sh" >/tmp/interview-copilot-backend.log 2>&1 &
for _ in $(seq 1 30); do
  if curl -fsS "http://127.0.0.1:8765/api/health" >/dev/null 2>&1; then
    break
  fi
  sleep 0.5
done

# 2. Quit any already-open Interview Copilot instance and rebuild if needed
osascript -e 'tell application "Interview Copilot" to quit' 2>/dev/null || true
sleep 0.4

APP_PATH="$ROOT_DIR/desktop/release/mac-arm64/Interview Copilot.app"
if [ ! -d "$APP_PATH" ]; then
  echo "[mac-app] Building Interview Copilot.app bundle..."
  (cd "$ROOT_DIR/desktop" && npm run package:mac:dir)
fi

echo "[mac-app] Launching Interview Copilot.app..."
open "$APP_PATH"
