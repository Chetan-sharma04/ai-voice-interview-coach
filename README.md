# AI Voice Interview Coach (`ai-voice-interview-coach`)

> **Resume & Job Description Driven AI Voice Mock Interviewer, Grounded Technical Evaluator & Coaching Studio (macOS 14.2+ Apple Silicon)**

<p align="left">
  <img src="https://img.shields.io/badge/Platform-macOS%2014.2%2B%20(Apple%20Silicon)-0F172A?style=for-the-badge&logo=apple&logoColor=F8FAFC" alt="macOS Apple Silicon" />
  <img src="https://img.shields.io/badge/Desktop-Electron%2033%20%7C%20React%2018%20%7C%20TypeScript-0F172A?style=for-the-badge&logo=electron&logoColor=38BDF8" alt="Electron React TypeScript" />
  <img src="https://img.shields.io/badge/Backend-FastAPI%20%7C%20Python%203.12%20%7C%20LangGraph-0F172A?style=for-the-badge&logo=fastapi&logoColor=34D399" alt="FastAPI Python LangGraph" />
  <img src="https://img.shields.io/badge/AI%20Voice-OpenAI%20TTS%20%7C%20STT%20%7C%20Responses%20API-0F172A?style=for-the-badge&logo=openai&logoColor=818CF8" alt="OpenAI TTS STT Responses API" />
  <img src="https://img.shields.io/badge/Storage-SQLite%20(10%20Tables)%20%7C%20ChromaDB-0F172A?style=for-the-badge&logo=sqlite&logoColor=FBBF24" alt="SQLite and ChromaDB" />
</p>

**AI Voice Interview Coach** is an open-source, local-first macOS desktop application built by **[Chetan Prakash Sharma](https://chetan-sharma04.github.io/)**.

Unlike static flashcard apps, the AI reads your **uploaded Resume**, **Target Job Description (JD)**, and **Project Documents** in full, identifies the exact skills, claims, and JD gaps to probe, prepares a structured multi-round interview deck, **speaks every question aloud in a female AI interviewer voice** (**OpenAI TTS**: `coral`, `nova`, `shimmer`, `sage`), listens to your spoken response via a native Swift in-memory microphone buffer, and immediately scores your answer (`0–100%`) against both engineering rigor and your own verified CV/portfolio facts.

> **Portfolio Blueprint:** View interactive architecture diagrams and ADRs for this system alongside enterprise Azure, AWS, and OpenShift architectures at **[chetan-sharma04.github.io](https://chetan-sharma04.github.io/#architecture)**.

---

## How It Works (End-to-End Mock Interview Loop)

1. **Ingest Resume, Job Description & Project Docs:**
   - Upload `.pdf` (`PyMuPDF`), `.docx` (`python-docx`), `.md`, or `.txt` files under **Knowledge Base**—or upload/paste your **Target Job Description** directly on the Dashboard when starting a session.
   - All chunks and extracted skills (`skills_detected`) are stored in **SQLite + ChromaDB**. Whenever you upload a **Resume** (with OpenAI configured), the AI automatically identifies and populates structured entries under **Project Knowledge**—and you can add, edit, or delete custom projects anytime via **+ Add Project**.
2. **AI Reads Dossier & Prepares Personalized Question Plan (`/mock/prepare`):**
   - Instead of generic textbook questions, LangGraph samples evenly across your entire **Resume + Target JD + Project/Reference Docs**, highlights `candidate_skills` and `jd_focus_areas`, prepares a sequenced interview deck matching your requested **question count (`1–30`)** and **difficulty mode** (`Default`, `Easy`, `Medium`, or `Difficult` — labeling every question with a `Easy` / `Medium` / `Difficult` badge and exact **Source Basis** from your CV/JD), and **immediately speaks Question 1 aloud**.
3. **Speak Your Answer (`AVAudioEngine` RAM Buffer -> `gpt-4o-mini-transcribe`):**
   - Click **Speak Answer** to talk naturally via your microphone (16 kHz mono PCM16 strictly in memory—never saved to disk), then click **Stop & Edit** to refine code/text or **Stop & Grade Answer** for instant scoring.
4. **Real-Time `0–100%` Accuracy Scorecard & Follow-Up Probing:**
   - A LangGraph evaluation `StateGraph` grades your spoken transcript on:
     - **Overall Score (`0–100`)** + 4 rubric pillars (`/25` each): `Technical Accuracy`, `Resume & JD Grounding`, `Architecture & Trade-offs`, and `Communication Clarity`
     - **What You Nailed** vs. **Missed Concepts & Corrections** (catching vague claims, missing metrics, or mixed-up project stacks)
     - **Recommended Principal-Architect Answer** (including live **Mermaid** architecture diagrams for System Design & production Python/SQL code for Coding, plus **Hear Ideal Answer** playback)
     - **One-Click Follow-Up Probe** where the female AI interviewer speaks a sharper follow-up targeting what you missed.

---

## Full-Window Architecture & Security Principles

- **Standard Full Desktop Studio (Zero Overlay / Zero Stealth):** Launches as a normal opaque macOS desktop window (`transparent: false`, `win.setContentProtection(false)`), with zero screen-capture IPC and zero live call eavesdropping.
- **Zero Raw Audio Disk Persistence:** Both candidate microphone streams (`BoundedAudioBuffer`, 8s/channel cap) and synthesized OpenAI TTS MP3 audio (`audio_b64` + revocable `blob:` / `AudioContext` buffers) stay strictly in memory (`raw_audio_files_on_disk == 0`).
- **Backend-Only Secrets & Sandboxed Electron UI:** OpenAI keys live exclusively in Python (`backend/.env` or write-only `app_settings`; `GET /api/settings` returns masked previews only). Electron runs with `contextIsolation: true`, `nodeIntegration: false`, `sandbox: true`, and strict `127.0.0.1` CORS/CSP.
- **Honest External Processing Scope:** All sessions, transcripts, uploaded documents, ChromaDB embeddings, and analytics stay locally inside `local_data/`. Audio snippets for STT, text for TTS/embeddings, and prompts for grading are sent over TLS to OpenAI APIs when enabled.

```mermaid
flowchart TD
    subgraph Desktop["macOS Full Desktop Studio (Electron 33 + React 18 + Zustand 5)"]
        UI["AI Voice Interview Workspace<br/>(JD + Resume Intake · Question Deck · Voice Player · 0-100 Scorecard · Mermaid)"]
        Preload["Sandboxed Preload Bridge<br/>(contextIsolation=true, nodeIntegration=false)"]
        Main["Electron Main Process<br/>(Full-Window Manager, Shortcuts, AudioManager)"]
        Swift["Native Swift Helper (AVAudioEngine)<br/>(16 kHz Mono PCM16 Frames in RAM)"]
    end

    subgraph Backend["Localhost FastAPI Control Plane (127.0.0.1:8765)"]
        REST["Validated REST API (/mock/prepare · /next-question · /evaluate · /speak)"]
        WS["Typed WebSocket Bus (/ws/sessions/{id})"]
        AudioPipe["In-Memory Audio Pipeline<br/>(Normalizer, Bounded Ring Buffer, RMS VAD)"]
        STT["OpenAI STT (Ephemeral BytesIO WAV)"]
        TTS["OpenAI Female TTS (In-Memory MP3: coral / nova / shimmer)"]
        Graph["LangGraph StateGraphs<br/>(Dossier Planner + Grounded Evaluator)"]
        RAG["Hybrid RAG Engine<br/>(PyMuPDF, python-docx, Semantic + Lexical)"]
        Analytics["Analytics & Token Cost Ledger"]
        DB[("SQLite + Alembic<br/>(10 UUID Tables)")]
        Chroma[("ChromaDB Persistent Vectors")]
    end

    OpenAI["OpenAI Cloud API<br/>(Responses API, gpt-4o-mini-tts, gpt-4o-mini-transcribe, Embeddings)"]

    Swift -->|"16 kHz PCM16 JSON-lines (RAM)"| Main
    Main -->|"IPC"| Preload --> UI
    UI <-->|"REST + 13 Typed WS Events"| REST
    UI <--> WS
    WS --> AudioPipe --> STT --> Graph
    REST -->|"Prepare Plan / Next Q / Evaluate"| Graph
    REST --> TTS
    Graph <--> RAG
    RAG <--> Chroma
    REST <--> DB
    Graph <--> DB
    Analytics <--> DB
    STT -->|"Transient WAV"| OpenAI
    TTS -->|"In-Memory MP3"| OpenAI
    Graph -->|"Responses API Stream / JSON"| OpenAI
    RAG -->|"Embeddings API"| OpenAI
```

```mermaid
sequenceDiagram
    participant U as Candidate
    participant APP as Full-Window Desktop UI
    participant API as FastAPI + LangGraph (127.0.0.1:8765)
    participant KB as Resume + JD + Profiles (ChromaDB/SQLite)
    participant OA as OpenAI API (Responses / TTS / STT)

    U->>APP: Upload Resume PDF + Paste/Upload JD -> Set Count & Difficulty -> Click "Start Session"
    APP->>API: POST /api/sessions/{id}/mock/prepare
    API->>KB: Sample Resume, JD, Uploaded Docs & Project Profiles
    API->>OA: Generate requested count & difficulty questions + prep brief (Responses API)
    API->>OA: Synthesize Question 1 MP3 (gpt-4o-mini-tts, coral)
    API-->>APP: Prepared Question Deck + audio_b64 (in RAM)
    APP-->>U: Displays Dossier Plan + Speaks Question 1 aloud

    U->>APP: Clicks "Speak Answer" -> answers -> Clicks "Stop & Grade Answer"
    APP->>API: audio.chunk (16 kHz PCM16) + audio.control (evaluate_question_id)
    API->>OA: Ephemeral BytesIO WAV -> gpt-4o-mini-transcribe
    API->>KB: Dual-query evidence retrieval (Question + Candidate claims)
    API->>OA: Stream Responses API Rubric Evaluation
    loop Streaming Feedback
        OA-->>API: response.output_text.delta
        API-->>APP: answer.delta -> Renders Score (/100), Gaps & Ideal Answer
    end
    API-->>APP: answer.completed + model_usage persisted
```

---

## Plug-and-Play Guide (Clone, Customize & Publish)

### 1. Prerequisites
- Apple Silicon Mac (M1–M5), **macOS 14.2+**
- **Python 3.12** ([`uv`](https://docs.astral.sh/uv/) recommended)
- **Node.js 22+** and `npm`
- Xcode Command Line Tools (`swiftc`) for building the native Swift microphone helper
- An **OpenAI API key**

### 2. Configure Secrets & Knowledge Data
```bash
# Configure OpenAI API key locally in backend/.env (never committed to git)
cp backend/.env.example backend/.env
# Set OPENAI_API_KEY=sk-... in backend/.env (or add it via Settings inside the app)
```
To plug in your own background:
1. Upload your **Resume** and **Job Descriptions** in the **Knowledge Base** tab (`.pdf`, `.docx`, `.md`, `.txt`) or paste a JD directly on the **Dashboard**—uploaded resumes automatically extract your projects into **Project Knowledge**.
2. Click **Knowledge Base → + Add Project** to add or refine additional projects manually as grounded RAG knowledge sources.

### 3. Run in Development or Package as a macOS `.app`
```bash
# Option A: Packaged macOS Studio app (builds release/mac-arm64/AI Voice Interview Coach.app)
./scripts/start-mac-app.sh

# Option B: Hot-reload development mode (Backend 127.0.0.1:8765 + Vite + Electron)
./scripts/dev.sh
```

### 4. Renaming Your GitHub Repository & Publishing Cleanly
If you originally created the repository as `interview-copilot` and want to publish it under **`ai-voice-interview-coach`**:
1. On GitHub: **Repository → Settings → General → Repository name** → rename to `ai-voice-interview-coach`.
2. Locally update your git remote (after closing active IDE windows if you also rename your local folder):
   ```bash
   git remote set-url origin https://github.com/Chetan-sharma04/ai-voice-interview-coach.git
   ```
3. Before switching visibility to **Public**, ensure no personal database or uploaded PDF files are tracked in git (e.g., check `git ls-files backend/local_data local_data` and untrack any personal uploads before committing & pushing).

---

## Testing & Verification

```bash
# Backend lint, static types, and Pytest suite (temp SQLite/ChromaDB & mocked OpenAI)
cd backend
.venv/bin/ruff check app tests
.venv/bin/mypy app
.venv/bin/pytest -v

# Desktop TypeScript checks, Vitest UI tests, and macOS bundle
cd ../desktop
npm run typecheck
npm test
npm run package:mac:dir
```

---

## Additional Documentation
- [Architecture Overview](docs/architecture.md)
- [REST & WebSocket API Contracts](docs/api-contracts.md)
- [macOS Audio Pipeline Architecture](docs/audio-pipeline.md)
- [Privacy & Permitted-Use Policy](docs/privacy.md)
- [Development & Local Packaging Guide](docs/development.md)

## Author
**Chetan Prakash Sharma** — Principal AI Architect & Consultant | Sr. Agentic AI Engineer  
- Portfolio: **[chetan-sharma04.github.io](https://chetan-sharma04.github.io/)**
- GitHub: **[github.com/Chetan-sharma04](https://github.com/Chetan-sharma04)**
- LinkedIn: **[linkedin.com/in/chetan-prakash-sharma](https://www.linkedin.com/in/chetan-prakash-sharma/)**
