# Interview Copilot — Local-First macOS AI Interview Preparation & Permitted Assistance Platform

<p align="left">
  <img src="https://img.shields.io/badge/Platform-macOS%2014.2%2B%20(Apple%20Silicon)-0F172A?style=for-the-badge&logo=apple&logoColor=F8FAFC" alt="macOS Apple Silicon" />
  <img src="https://img.shields.io/badge/Desktop-Electron%2033%20%7C%20React%2018%20%7C%20TypeScript-0F172A?style=for-the-badge&logo=electron&logoColor=38BDF8" alt="Electron React TypeScript" />
  <img src="https://img.shields.io/badge/Backend-FastAPI%20%7C%20Python%203.12%20%7C%20LangGraph-0F172A?style=for-the-badge&logo=fastapi&logoColor=34D399" alt="FastAPI Python LangGraph" />
  <img src="https://img.shields.io/badge/AI-OpenAI%20Responses%20API%20%7C%20Vision%20%7C%20STT-0F172A?style=for-the-badge&logo=openai&logoColor=818CF8" alt="OpenAI Responses API" />
  <img src="https://img.shields.io/badge/Storage-SQLite%20(10%20Tables)%20%7C%20ChromaDB-0F172A?style=for-the-badge&logo=sqlite&logoColor=FBBF24" alt="SQLite and ChromaDB" />
</p>

**Interview Copilot** is a local-first macOS desktop AI interview preparation, technical coaching, and permitted live-assistance platform built by **[Chetan Prakash Sharma](https://chetan-sharma04.github.io/)**.

It pairs a **dark translucent Electron + React + Zustand desktop client** and a **compiled native Swift audio helper** (`AVFoundation` + macOS 14.2+ `CoreAudio` Process Tap + `ScreenCaptureKit`) with a strict localhost **FastAPI + LangGraph + OpenAI Responses API + SQLite + ChromaDB** control plane running on `127.0.0.1:8765`.

> **Portfolio Showcase:** Explore the interactive architecture blueprints and ADRs for this system and my enterprise cloud architectures on **[chetan-sharma04.github.io](https://chetan-sharma04.github.io/#architecture)**.

---

## Permitted Use, Privacy & Security Model

Interview Copilot is engineered strictly as a **transparent preparation and permitted assistance tool**:

- **No Stealth / No Screen-Capture Exclusion:** `win.setContentProtection(false)` is explicitly maintained in [`window-manager.ts`](desktop/electron/main/window-manager.ts). The window displays active `Recording` and `127.0.0.1:8765` indicators, never hides from proctoring/screen-sharing tools, and enforces explicit per-session audio consent (`audio_consent_granted`).
- **Zero Raw Audio Persistence on Disk:** Audio frames captured by the Swift helper live strictly inside bounded RAM buffers (`BoundedAudioBuffer`, max 8 seconds/channel), are wrapped in an ephemeral `io.BytesIO` WAV payload only for speech-to-text, and are zeroed immediately afterward. Zero `.wav` or `.pcm` files are written to disk (`raw_audio_persistence == false`).
- **Backend-Only Secrets & Electron Hardening:** OpenAI API keys stay strictly inside the Python backend (`backend/.env` or write-only `app_settings` via `GET /api/settings` returning masked previews only). Electron runs with `contextIsolation: true`, `nodeIntegration: false`, `sandbox: true`, and strict `127.0.0.1` CORS/CSP rules.
- **Honest External Processing Boundary:** While sessions, notes, documents, embeddings, and analytics persist locally under `local_data/`, **audio segments for transcription, text chunks for embeddings, screenshots for Vision capture, and prompts/context for generation are sent over TLS to OpenAI API endpoints**. It is local-first—not offline or zero-data-sharing when AI features run.

---

## System Architecture

```mermaid
flowchart TD
    subgraph Desktop["macOS Electron Desktop Shell (arm64)"]
        UI["React 18 + TypeScript + Zustand 5 UI<br/>(ChatGPT-Style Dual-Pane Workspace + Mermaid)"]
        Preload["Preload IPC Bridge<br/>(contextIsolation=true, sandbox=true)"]
        Main["Electron Main Process<br/>(WindowManager, ShortcutManager, AudioManager)"]
        Swift["Native Swift Helper (InterviewCopilotAudioHelper.app)<br/>(AVAudioEngine Mic + CoreAudio Process Tap / ScreenCaptureKit)"]
    end

    subgraph Backend["Localhost FastAPI Backend (127.0.0.1:8765)"]
        REST["Validated REST API (/api/*)"]
        WS["Typed WebSocket Bus (/ws/sessions/{id})"]
        AudioPipe["In-Memory Audio Pipeline<br/>(16 kHz Normalizer, Ring Buffer, RMS VAD, Echo Suppressor)"]
        STT["OpenAI Transcription Service<br/>(Ephemeral BytesIO WAV -> Transcripts)"]
        Intel["Question Intelligence<br/>(Boundary, Category, Follow-up, Jaccard Dedup)"]
        Graph["LangGraph Orchestrator (StateGraph)<br/>(Answer, Coding, System Design, HR + Vision)"]
        RAG["Hybrid RAG Service<br/>(PyMuPDF, python-docx, Semantic + Lexical)"]
        Analytics["Analytics & Cost Ledger Service"]
        DB[("SQLite + Alembic<br/>(10 UUID Tables)")]
        Chroma[("ChromaDB Vector Index<br/>(Local Persistent Store)")]
    end

    OpenAI["OpenAI Cloud API<br/>(Responses API Stream, Vision, STT, Embeddings)"]

    Swift -->|"16 kHz PCM16 JSON-lines (stdout RAM)"| Main
    Main -->|"IPC"| Preload --> UI
    UI <-->|"REST + Typed WS (13 Events)"| REST
    UI <--> WS
    WS --> AudioPipe --> STT --> Intel --> Graph
    REST -->|"Ask / Vision Screenshot"| Graph
    Graph <--> RAG
    RAG <--> Chroma
    REST <--> DB
    Graph <--> DB
    Analytics <--> DB
    STT -->|"Transient Audio"| OpenAI
    Graph -->|"Responses API Stream / Multimodal"| OpenAI
    RAG -->|"Embeddings API"| OpenAI
```

---

## How We Built It — Engineering Deep Dive

Interview Copilot was designed from the ground up in modular layers rather than wrapping a single chat prompt around an API key:

### 1. Native macOS 14.2+ Dual-Channel Audio Capture (`Swift` + `Electron IPC`)
Most Electron interview tools struggle with macOS system audio because browser APIs do not reliably expose loopback audio without third-party virtual audio drivers (like BlackHole).
- **Solution:** A compiled Swift helper (`desktop/electron/native/macos-audio-helper.swift`) packaged inside `InterviewCopilotAudioHelper.app` with explicit `Info.plist` usage descriptions (`NSMicrophoneUsageDescription`, `NSAudioCaptureUsageDescription`, `NSScreenCaptureUsageDescription`).
- **Dual Independent Channels:**
  - **Microphone (`candidate`):** Captures via `AVAudioEngine`, supporting a ChatGPT-like Push-to-Talk flow (`Mic` -> speak -> `Stop & Send` or stop to review draft text).
  - **System Audio (`interviewer`):** Uses macOS 14.2+ native **CoreAudio Process Tap** (`CATapDescription` + `AudioHardwareCreateProcessTap` + private aggregate device + `AudioDeviceCreateIOProcIDWithBlock`), with an optional **ScreenCaptureKit** audio-only fallback (`macos-screencapture-audio`).
- **Zero-Disk IPC Streaming:** Audio is downsampled/converted in memory to **16 kHz mono signed 16-bit PCM (`pcm_s16le`)** and emitted as base64 JSON-line frames over `stdout` to Electron `AudioManager`, which enforces a bounded backlog (`maxQueuedFrames = 64`).

### 2. In-Memory Audio Pipeline & Acoustic Echo Suppression (`FastAPI`)
When listening to system audio over speakers while a microphone is active, naive pipelines transcribe the interviewer twice or waste STT calls on silence:
- **`BoundedAudioBuffer` & `AudioNormalizer`:** Caps each channel in memory (`AUDIO_MAX_BUFFER_SECONDS = 8` / ~128,000 float32 samples).
- **`EchoDuplicateDetector`:** Retains a rolling 1.0-second `system_audio` memory window and runs:
  1. `blake2b` frame digest deduplication for identical frames, and
  2. `0–250 ms` normalized cross-correlation lag matching (`AUDIO_ECHO_SIMILARITY_THRESHOLD = 0.72`) to suppress acoustic speaker-to-mic bleed.
- **VAD & Health Telemetry:** Continuous RMS voice activity detection (`-42.0 dBFS` speech gate) and real-time `audio.status` WebSocket telemetry (`rms_db`, `peak_db`, `clipping`, `buffer_fill_pct`, `echo_suppressed_frames`, `health`).

### 3. Live Transcription & Question Intelligence (`detector.py`)
Finalized speech turns from STT (`gpt-4o-mini-transcribe` by default, configurable) are saved in `transcripts` and evaluated by `QuestionIntelligenceService`:
- **Question Boundary Detection:** Identifies interrogative prefixes, multi-sentence prompts, and question boundaries from natural speech.
- **Intent Routing:** Classifies each question into `technical`, `coding` (`python`, `sql`, `algorithms`, `debugging`), `system_design` (`distributed_architecture`, `ai_system_design`, `data_streaming_design`), or `hr` (`leadership`, `conflict_resolution`, `ownership`).
- **Follow-Up Linking & Deduplication:** Links follow-up questions (`parent_question_id` + recent conversation context summary) and suppresses duplicates via normalized SHA-256 hashing and Jaccard token similarity (`>= 0.85`).

### 4. LangGraph Orchestration, OpenAI Responses API & Vision Solving (`graph.py`)
Answer generation runs through a compiled **LangGraph `StateGraph`** (`InterviewAgentState`):

```mermaid
sequenceDiagram
    participant U as User / Interviewer
    participant EL as Electron + Swift Helper
    participant WS as FastAPI WebSocket
    participant LG as LangGraph StateGraph
    participant RAG as ChromaDB + SQLite RAG
    participant OA as OpenAI Responses API

    alt Voice / System Audio Turn
        U->>EL: Speaks (System Audio Tap or Mic PTT)
        EL->>WS: audio.chunk (16 kHz PCM16 in RAM)
        WS->>OA: Ephemeral BytesIO WAV -> gpt-4o-mini-transcribe
        OA-->>WS: transcript text (WAV buffer zeroed)
        WS->>LG: question.detected + question.classified
    else Screen Capture Turn
        U->>EL: Clicks "Capture Screen"
        EL->>WS: POST /api/sessions/{id}/ask-vision (PNG base64)
    end

    LG->>RAG: prepare_route -> retrieve_evidence (Vectors + Lexical)
    RAG-->>LG: Evidence hits + Retrieval Confidence Score
    LG->>OA: compose_prompt -> stream client.responses.create(...)
    loop Token Streaming
        OA-->>WS: response.output_text.delta
        WS-->>EL: answer.delta -> UI renders Markdown / Mermaid
    end
    OA-->>WS: response.completed + token usage
    WS->>EL: answer.completed + model_usage persisted
```

- **Four Specialized Engines (`prompts.py`):**
  - **Answer Engine (`answer`):** Direct architectural thesis first, deep under-the-hood explanation, grounded project example distinguishing **Implemented vs. Proposed** components, and sharp engineering trade-offs.
  - **Coding Engine (`coding`):** Optimal approach, typed Python/SQL code, time/space complexity, and 3 concrete edge cases.
  - **System Design Engine (`system_design`):** Functional/non-functional constraints, end-to-end data flow, reliability/governance, trade-offs, and a live rendered **Mermaid `flowchart TD`** diagram.
  - **HR Engine (`hr`):** Executive pitch & STAR behavioral narratives grounded strictly in verified CV/portfolio facts.
- **Multimodal Screen Capture Solving:** Clicking **Capture Screen** in the workspace briefly hides the Copilot window (`win.hide()` -> `desktopCapturer.getSources` -> `win.showInactive()`) so it captures the shared coding/SQL problem behind it rather than itself, then streams a complete solution via OpenAI Responses API `input_image` (`launch_vision_answer`).
- **Stream Cancellation & Cost Tracking:** Starting a new turn cancels any in-flight OpenAI stream via `asyncio.Event`, parses structured markdown sections (`parser.py`), and writes exact token/latency/USD estimates to `model_usage`.

### 5. Hybrid Knowledge Base, Grounded Profiles & Guardrails (`knowledge/` & `rag/`)
- **Multi-Format Ingestion:** Parses `.pdf` (`PyMuPDF`), `.docx` (`python-docx`), `.md`, and `.txt`, extracts resume/JD metadata, chunks text (`chunker.py`), generates OpenAI embeddings (`text-embedding-3-small`), and indexes into ChromaDB + SQLite (`knowledge_documents`, `knowledge_chunks`).
- **Hybrid Scoring & Honest Confidence:** Combines ChromaDB cosine distance with SQLite lexical + profile matching and computes retrieval-backed confidence (`high`, `medium`, `low`) strictly from evidence similarity rather than model guesswork.
- **Seeded Verified Project Knowledge Profiles (`database/seed.py`):** Idempotently seeds 6 editable project profiles (`Sherlook AI`, `BeetleBot`, `Lastenheft Assistant`, `FleetPulse Nexus`, `AVA Chatbot`, `Vehicle Health Maintenance`) preserving strict accuracy notes separating confirmed implementations from proposed architectures.

### 6. Desktop Experience & Session Analytics (`desktop/src/`)
- **Workspace Modes:** Translucent dark macOS UI (`vibrancy: under-window`, adjustable opacity `0.35–1.0`), Always-on-Top pin, Compact HUD (`470×690`) vs. Expanded layout (`1280×840`), global keyboard shortcuts, and 6 navigation views (`Dashboard`, `Interview`, `Knowledge Base`, `History`, `Analytics`, `Settings`).
- **Streamlined ChatGPT-Style Interview Workspace:** Clean dual-pane UI featuring continuous `Listen Interviewer` toggle, Push-to-Talk `Mic` + text composer, `Capture Screen`, `Auto-Answer` toggle, switchable recent question tabs, streamed Markdown/code/Mermaid answer pane, collapsible evidence citations, and quick session notes.
- **Analytics Engine (`analytics/service.py`):** Evaluates per-question completeness, communication pacing, missing concepts, technical gaps, and a structured improvement plan.

---

## Architecture Decision Records (ADRs)

| ID | Decision | Rationale | Trade-off |
| :--- | :--- | :--- | :--- |
| **ADR-01** | **Native Swift Helper (`CoreAudio` Process Tap + `AVAudioEngine`)** over virtual audio cables (`BlackHole`) or browser capture | Zero external audio driver setup for users on macOS 14.2+; enforces OS-level TCC prompts cleanly under the `.app` bundle and converts frames in RAM to `16 kHz` mono PCM before IPC. | Requires macOS 14.2+ for CoreAudio Process Tap (`ScreenCaptureKit` audio option retained as fallback) and code signing for stable TCC CDHash grants. |
| **ADR-02** | **Localhost FastAPI + Python 3.12 Backend (`127.0.0.1:8765`)** over putting OpenAI SDK inside Electron | Keeps OpenAI API keys completely out of Chromium renderer/IPC contexts, unlocks Python's native AI ecosystem (`LangGraph`, `PyMuPDF`, `ChromaDB`, `NumPy`), and decouples UI from orchestration. | Requires managing local Python virtualenv + backend sidecar process lifecycle (`scripts/dev.sh` / `scripts/start-mac-app.sh`). |
| **ADR-03** | **Bounded In-Memory Audio Buffers + Ephemeral `BytesIO` WAV** over temp audio files on disk | Eliminates raw audio retention on disk (`0 bytes` stored), prevents unbounded RAM growth during long interviews, and allows fast cross-correlation echo suppression before STT. | Speech segments cannot be replayed from disk later if a user disables live transcription before sending. |
| **ADR-04** | **OpenAI Responses API + LangGraph `StateGraph`** over deprecated Assistants API | Native streaming tokens (`response.output_text.delta`), unified multimodal vision input, deterministic local state transitions, and local ChromaDB/SQLite retrieval control without opaque cloud threads. | Retrieval, chunking, and prompt composition must be maintained locally in `graph.py` rather than offloaded to managed assistant threads. |

---

## Data Model, REST API & Typed WebSockets

<details>
<summary><strong>10 UUID-Keyed SQLite Tables (Managed via Alembic)</strong></summary>

Implemented in [`backend/alembic/versions/0001_initial_schema.py`](backend/alembic/versions/0001_initial_schema.py) and [`backend/app/models/entities.py`](backend/app/models/entities.py):

1. `interview_sessions` — Session metadata, role/company, status (`active`/`paused`/`stopped`), `audio_consent_granted`, active timer
2. `transcripts` — Partial/final transcripts, speaker labels (`interviewer`/`candidate`), source, provider/model
3. `questions` — Detected questions, normalized SHA-256 hash, category/subcategory, follow-up `parent_question_id`
4. `answer_suggestions` — Generated markdown, structured sections JSON, `evidence_refs_json`, confidence score, latency
5. `interview_notes` — Timestamped session & question notes
6. `knowledge_documents` — Uploaded PDF/DOCX/MD/TXT metadata and category (`resume`, `job_description`, `project`, `general`)
7. `knowledge_chunks` — Chunk text, section titles, Chroma vector IDs, metadata
8. `project_profiles` — Seeded & editable project architecture profiles (`implemented_architecture_json`, `proposed_architecture_json`, `source_accuracy_notes`)
9. `model_usage` — Per-call operation, model, input/output tokens, audio seconds, latency, estimated USD cost
10. `app_settings` — Runtime configuration & encrypted/masked secret flags

</details>

<details>
<summary><strong>13 Typed WebSocket Events & Key REST Endpoints</strong></summary>

- **WebSocket (`ws://127.0.0.1:8765/ws/sessions/{session_id}`):**
  - **Server -> Client (13 events):** `audio.status`, `audio.error`, `transcript.partial`, `transcript.final`, `question.detected`, `question.classified`, `answer.started`, `answer.delta`, `answer.completed`, `answer.error`, `session.paused`, `session.resumed`, `session.stopped`
  - **Client -> Server:** `audio.chunk`, `audio.control`, `transcript.submit`, `question.trigger`, `answer.cancel`, `session.ping`
- **REST (`http://127.0.0.1:8765/api/*`):**
  - Health: `GET /api/health`
  - Sessions & AI: `POST/GET/PATCH/DELETE /api/sessions`, `/pause`, `/resume`, `/stop`, `/ask`, `/ask-vision`, `/transcripts/ingest`, `/answers/cancel`, `/notes`, `/analyze`, `/analytics`
  - Knowledge Base: `POST /api/knowledge/upload`, `GET /api/knowledge/documents`, `/reindex`, `/reindex-all`, `/search`, `/profiles`
  - Settings & Privacy: `GET/PUT /api/settings`, `GET /api/settings/usage`, `GET /api/settings/database/stats`, `DELETE /api/privacy/purge`

Full contracts are documented in [`docs/api-contracts.md`](docs/api-contracts.md).

</details>

---

## Repository Structure

```text
interview-copilot/
├── desktop/
│   ├── electron/
│   │   ├── main/                 # WindowManager, AudioManager, ShortcutManager, app bootstrap
│   │   ├── preload/              # Restricted contextBridge preload API
│   │   ├── ipc/                  # Validated IPC handlers (window, audio, screen capture, dialogs)
│   │   └── native/               # Swift macOS audio helper (AVAudioEngine + CoreAudio Tap + ScreenCaptureKit)
│   ├── src/
│   │   ├── app/                  # Root translucent shell & titlebar controls
│   │   ├── components/           # ConsentModal, AudioStatusBar, MarkdownRenderer, CodeBlock, MermaidDiagram
│   │   ├── features/             # dashboard, interview, transcription, answers, coding, system-design, knowledge-base, history, analytics, settings
│   │   ├── hooks/                # WebSocket + audio IPC runtime binding
│   │   ├── services/             # Typed REST & WebSocket clients
│   │   └── stores/               # Zustand global application store
│   └── package.json
├── backend/
│   ├── app/
│   │   ├── api/                  # FastAPI REST routers + WebSocket hub
│   │   ├── audio/                # BoundedAudioBuffer, normalizer, EchoDuplicateDetector, VAD, HealthMonitor
│   │   ├── transcription/        # OpenAI STT integration with transient in-memory WAV buffers
│   │   ├── intelligence/         # Question detection, classification, follow-up linking & dedup
│   │   ├── agents/               # LangGraph StateGraph orchestrator, Architect prompts, section parser
│   │   ├── llm/                  # OpenAI Responses API streaming client, retries, pricing ledger
│   │   ├── knowledge/            # PyMuPDF / python-docx extractors & smart chunking
│   │   ├── rag/                  # ChromaDB + SQLite hybrid vector/lexical retriever
│   │   ├── sessions/             # Session lifecycle & runtime services container
│   │   ├── analytics/            # Session completeness & gap evaluation engine
│   │   └── database/             # SQLAlchemy engine, Alembic runner, 6 seeded project profiles
│   ├── alembic/                  # Initial UUID schema migration
│   └── tests/                    # Pytest integration & unit suites
├── knowledge/
│   ├── projects/                 # Editable grounded project knowledge markdown profiles
│   ├── resume/                   # Local resume markdown folder (gitignored except .gitkeep)
│   └── job_descriptions/         # Local JD markdown folder (gitignored except .gitkeep)
├── docs/                         # Architecture, API contracts, Audio pipeline, Privacy, Development guides
└── scripts/                      # dev.sh, start-backend.sh, start-desktop.sh, start-mac-app.sh
```

---

## Quick Start (macOS 14.2+ Apple Silicon)

### Prerequisites
- Apple Silicon Mac (M1–M5), **macOS 14.2+**
- **Python 3.12** (with [`uv`](https://docs.astral.sh/uv/) recommended)
- **Node.js 22+** and `npm`
- Xcode Command Line Tools (`swiftc`) for compiling the native Swift audio helper
- An **OpenAI API key**

### 1. Configure Environment
```bash
cp .env.example .env
cp backend/.env.example backend/.env
# Add OPENAI_API_KEY=sk-... in backend/.env (or enter it later inside Desktop Settings)
```

### 2. Run in Development Mode
Starts FastAPI (`127.0.0.1:8765`), runs Alembic migrations, builds the Swift helper if missing, and opens Electron + Vite:
```bash
./scripts/dev.sh
```

### 3. Build & Run as a Packaged macOS `.app` Bundle (Recommended for TCC Permissions)
Packages `desktop/release/mac-arm64/Interview Copilot.app` with proper macOS usage descriptions so permissions track directly under **Interview Copilot** in System Settings:
```bash
./scripts/start-mac-app.sh
```

> **macOS Permissions Note for Local Ad-Hoc Builds:**  
> Rebuilding `Interview Copilot.app` locally re-signs it ad-hoc (`codesign --sign -`), changing its CDHash. If macOS rejects **Screen & System Audio Recording** (`PERMISSION_DENIED` / `Failed to get sources`) after a rebuild, open **System Settings → Privacy & Security → Screen & System Audio Recording**, click **`-`** to remove the older `Interview Copilot` entry, click **`+`** to re-add `desktop/release/mac-arm64/Interview Copilot.app`, toggle it ON, and relaunch.

### Default Global Keyboard Shortcuts
- `Cmd+Shift+Space` — Toggle Compact HUD / Expanded Workspace
- `Cmd+Shift+A` — Toggle Always on Top
- `Cmd+Shift+R` — Pause / Resume active session
- `Cmd+Shift+H` — Show / Hide window

---

## Testing & Verification

```bash
# Backend lint, static types, and Pytest suite (uses temp SQLite/ChromaDB & mocked OpenAI)
cd backend
.venv/bin/ruff check app tests
.venv/bin/mypy app
.venv/bin/pytest -v

# Desktop TypeScript checks, Vitest UI tests, and macOS build
cd ../desktop
npm run typecheck
npm test
npm run package:mac:dir
```

Verified checks across the repository:
- Backend: `ruff check app tests` passing, `mypy app` passing across `49` source files, `pytest -v` (`21 passed` with mocked OpenAI API calls & isolated temp storage).
- Desktop: `npm run typecheck` passing (0 errors), Vitest `npm test` (`4 passed`, with `mermaid` mocked in `jsdom`), and native Swift helper + `.app` packaging verified on Apple Silicon macOS.

---

## Additional Documentation

- [Architecture Overview](docs/architecture.md)
- [REST & WebSocket API Contracts](docs/api-contracts.md)
- [macOS Audio Pipeline Architecture](docs/audio-pipeline.md)
- [Privacy & Permitted-Use Policy](docs/privacy.md)
- [Development & Local Packaging Guide](docs/development.md)
- [Implementation Status Tracker](docs/implementation-status.md)

---

## Author

**Chetan Prakash Sharma** — Principal AI Architect & Consultant | Sr. Agentic AI Engineer  
- Portfolio: **[chetan-sharma04.github.io](https://chetan-sharma04.github.io/)**
- GitHub: **[github.com/Chetan-sharma04](https://github.com/Chetan-sharma04)**
- LinkedIn: **[linkedin.com/in/chetan-prakash-sharma](https://www.linkedin.com/in/chetan-prakash-sharma/)**
