# Development & Local macOS Packaging Guide

## 1. Prerequisites
- Apple Silicon Mac (M1–M5), **macOS 14.2+**
- Python **3.12** (`uv` recommended)
- Node.js **22+** (verified on v26.0.0 / npm 11+)
- Apple Command Line Tools (`swiftc`) for building `macos-audio-helper`

## 2. Environment Setup
```bash
cp .env.example .env
cp backend/.env.example backend/.env
# Add OPENAI_API_KEY=sk-... in backend/.env (or enter it in the Desktop Settings view)
```

## 3. Running in Development
One-command launch (starts FastAPI on `127.0.0.1:8765`, runs Alembic migrations, builds native helper if missing, and launches Vite + Electron):
```bash
./scripts/dev.sh
```

Or run separately:
```bash
./scripts/start-backend.sh
./scripts/start-desktop.sh
```

## 4. Testing, Linting & Type Checking
```bash
# Backend
cd backend
.venv/bin/ruff check app tests
.venv/bin/mypy app
.venv/bin/pytest -v

# Desktop
cd ../desktop
npm run typecheck
npm test
npm run build
npm run build:native
```

## 5. Local macOS Packaging (`.app` / `.dmg`)
```bash
# Build & launch local Interview Copilot.app + backend
./scripts/start-mac-app.sh

# Or build .app / .dmg directly
cd desktop
npm run package:mac:dir   # builds release/mac-arm64/Interview Copilot.app
npm run package:mac       # builds .app and .dmg
```
Output artifacts are placed in `desktop/release/`. Note: for notarized distribution outside local machine testing, configure Apple Developer signing certificates and hardened runtime entitlements (`com.apple.security.device.audio-input`, `com.apple.security.device.screen-capture`).
