# Privacy, Security & Permitted Use Policy

## 1. Localhost-Only Execution & Storage
- FastAPI binds strictly to `127.0.0.1:8765`. There is no cloud server, remote telemetry, or multi-tenant sync.
- Transcripts, detected questions, generated answers, notes, session analytics, and uploaded knowledge documents are stored locally inside `local_data/`.
- CORS is restricted strictly to local development and Electron origins (`127.0.0.1:5173`, `localhost:5173`, `app://interview-copilot`).

## 2. Explicit OpenAI Data Processing Disclosure
**Important:** Interview Copilot is **not** fully offline and is **not** zero-data-sharing when AI features are active.
- Audio segments sent for transcription (OpenAI STT), text chunks sent for embeddings, and questions/context sent to the **OpenAI Responses API** are transmitted over TLS to OpenAI's API endpoints and processed by OpenAI according to your OpenAI account terms.
- Your OpenAI API key is stored **only in the Python backend** (`backend/.env` or SQLite `app_settings`) and is **never** passed to or exposed in the Electron renderer (`GET /api/settings` returns a masked preview only).

## 3. Zero Raw Audio Retention
- Raw audio frames are processed strictly inside bounded RAM buffers and explicitly zeroed/discarded immediately after transcription dispatch.
- Zero raw audio files are written to disk (`GET /api/settings/database/stats` monitors `raw_audio_files_on_disk == 0`).

## 4. Electron Hardening & Ethical Mock-Practice Boundaries
- `contextIsolation: true`, `nodeIntegration: false`, `sandbox: true`.
- Strict `Content-Security-Policy` limiting connections to `127.0.0.1:8765` and local Vite dev origin (`media-src 'self' data: blob:` enabled solely for in-memory AI voice playback).
- **Full Desktop Studio / Zero Stealth:** Launches as a standard opaque desktop window with `win.setContentProtection(false)`, zero screen-capture IPC, zero external call eavesdropping, visible mic recording indicators, and explicit user audio consent (`audio_consent_granted`).

## 5. User-Controlled Data Deletion
- Individual sessions and uploaded knowledge documents can be deleted at any time via UI or REST (`DELETE /api/sessions/{id}`, `DELETE /api/knowledge/documents/{id}`).
- Full local purge is available via **Settings -> Delete All Local Records** (`DELETE /api/privacy/purge`).
