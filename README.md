# Interview Copilot — Local-First macOS AI Interview Preparation & Permitted Assistance App

Interview Copilot is an integrated, local-first macOS desktop application built for Apple Silicon (M1–M5, macOS 14.2+) combining **Electron + React + TypeScript + Zustand** with a localhost **Python 3.12 + FastAPI + LangGraph + OpenAI Responses API + SQLite + ChromaDB** backend.

> **Permitted Assistance & Privacy Notice:**  
> Interview Copilot does **not** use screen-capture exclusion, stealth modes, or proctoring bypasses (`setContentProtection(false)`), displays visible recording indicators, and enforces explicit audio consent. Raw audio is processed strictly in memory and discarded immediately after transcription. Note that audio and text submitted for speech-to-text, embeddings, and answer generation are processed by **OpenAI API** (this is not a fully offline or zero-data-sharing tool when AI features are enabled).

## Core Capabilities

- **macOS Desktop HUD & Workspace:** Translucent dark macOS UI (`vibrancy: under-window`), adjustable opacity, draggable titlebar, always-on-top pin, Compact HUD vs. Expanded 3-pane workspace, resizable window, configurable global shortcuts, Dashboard, Interview Workspace, Knowledge Base, History, Analytics, and Settings.
- **Native macOS 14.2+ Dual-Channel Audio:** Independent Microphone (`AVAudioEngine`) and System Audio (`CoreAudio` Process Tap via compiled Swift helper), bounded in-memory buffers, 16 kHz mono normalization, acoustic echo & duplicate suppression, live health meters, and zero raw audio retention on disk.
- **Live Transcription & Question Intelligence:** Streaming STT integration (`gpt-4o-mini-transcribe` / configurable), partial & final transcripts with speaker labels, automatic question boundary detection, classification (`hr`, `technical`, `coding`, `system_design`), follow-up linking, and duplicate suppression.
- **OpenAI Responses API + LangGraph Engines:**
  - **Answer Engine:** Direct answer first, natural Indian professional English, short conversational sentences, grounded project example, explicit **Implemented vs. Proposed** separation, evidence citations, and retrieval-based confidence.
  - **Coding Engine:** Python, SQL, Algorithms, Debugging, complexity analysis, and edge cases.
  - **System Design Engine:** Requirements, components, data flow, APIs, scalability, security, reliability, trade-offs, and live rendered **Mermaid** diagrams.
  - **HR Engine:** Behavioral STAR responses grounded strictly in verified profile facts plus communication coaching.
- **Knowledge Base & RAG:** PyMuPDF (`.pdf`), `python-docx` (`.docx`), `.md`, and `.txt` ingestion with resume/JD metadata extraction, chunking, OpenAI embeddings, ChromaDB retrieval, document re-indexing/deletion, plus **6 seeded editable project knowledge profiles** (`Sherlook AI`, `BeetleBot`, `Lastenheft Assistant`, `FleetPulse Nexus`, `AVA Chatbot`, `Vehicle Health Maintenance`).
- **Session Management & Analytics:** Start/pause/resume/stop, local transcript/question/answer/note persistence, session history & export, completeness score, missing concepts, communication feedback, technical gaps, improvement plan, token/cost tracking, and one-click local purge.

## Quick Start

1. **Configure Environment:**
   ```bash
   cp .env.example .env
   cp backend/.env.example backend/.env
   # Optional: set OPENAI_API_KEY in backend/.env (or enter it later inside Desktop Settings)
   ```

2. **Install & Run Everything (Dev Mode):**
   ```bash
   ./scripts/dev.sh
   ```
   Backend listens strictly on `http://127.0.0.1:8765`; Electron launches automatically and connects over REST + WebSocket (`ws://127.0.0.1:8765/ws/sessions/{id}`).

3. **Run as a Real Packaged macOS `.app` Bundle (Recommended for macOS Audio Permissions):**
   ```bash
   ./scripts/start-mac-app.sh
   ```
   Builds `desktop/release/mac-arm64/Interview Copilot.app` (with `NSAudioCaptureUsageDescription`, `NSMicrophoneUsageDescription`, and `NSScreenCaptureUsageDescription`) so macOS System Settings tracks permissions directly under **Interview Copilot** instead of your terminal/IDE.

## Default Global Keyboard Shortcuts
- `Cmd+Shift+Space`: Toggle Compact HUD / Expanded Workspace
- `Cmd+Shift+A`: Toggle Always on Top
- `Cmd+Shift+R`: Pause / Resume active session
- `Cmd+Shift+H`: Show / Hide assistant window

## Documentation
- [Architecture Overview](docs/architecture.md)
- [REST & WebSocket API Contracts](docs/api-contracts.md)
- [Audio Pipeline & macOS 14.2+ Capture](docs/audio-pipeline.md)
- [Privacy & Security](docs/privacy.md)
- [Development & Packaging](docs/development.md)
- [Implementation Status](docs/implementation-status.md)
