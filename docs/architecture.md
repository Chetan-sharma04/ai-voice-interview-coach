# Interview Copilot Architecture

## 1. Overview

Interview Copilot is a local-first macOS desktop application (Apple Silicon M1–M5, macOS 14.2+) built with **Electron + React + TypeScript + Zustand** on the desktop and **Python 3.12 + FastAPI + LangGraph + OpenAI Responses API + SQLite + ChromaDB** on the local backend (`127.0.0.1:8765`).

```mermaid
flowchart TD
    subgraph Desktop["Electron Desktop App (macOS 14.2+)"]
        UI["React + TypeScript + Zustand UI"]
        Preload["Preload Bridge (contextIsolation=true)"]
        Main["Electron Main (WindowManager, Shortcuts, AudioManager)"]
        Native["Swift macOS Audio Helper (AVFoundation + CoreAudio Tap)"]
    end

    subgraph Backend["FastAPI Local Backend (127.0.0.1:8765)"]
        REST["REST API (/api/*)"]
        WS["Typed WebSocket (/ws/sessions/{id})"]
        Audio["In-Memory Audio Pipeline (Buffer, Normalizer, EchoDetector, Health)"]
        STT["OpenAI Transcription Service"]
        Intel["Question Intelligence (Boundary, Classify, Follow-up, Dedup)"]
        Graph["LangGraph Orchestrator (Answer, Coding, System Design, HR)"]
        RAG["Knowledge Base (PyMuPDF, python-docx, ChromaDB)"]
        DB[("SQLite + Alembic (10 Tables)")]
        Chroma[("ChromaDB Persistent Vectors")]
    end

    OpenAI["OpenAI API (Responses, STT, Embeddings)"]

    Native -->|"PCM16 frames in memory"| Main
    Main -->|"IPC"| Preload --> UI
    UI <-->|"REST + Typed WS"| REST
    UI <--> WS
    WS --> Audio --> STT --> Intel --> Graph
    Graph <--> RAG
    RAG <--> Chroma
    REST <--> DB
    Graph <--> DB
    STT -->|"Transient WAV buffer"| OpenAI
    Graph -->|"Responses API stream"| OpenAI
    RAG -->|"Embeddings API"| OpenAI
```

## 2. Database Schema (10 Core Tables)

All tables use UUID4 string primary keys and UTC timestamps (`created_at`, `updated_at`), managed by Alembic (`backend/alembic/versions/0001_initial_schema.py`):
1. `interview_sessions`
2. `transcripts`
3. `questions`
4. `answer_suggestions`
5. `interview_notes`
6. `knowledge_documents`
7. `knowledge_chunks`
8. `project_profiles`
9. `model_usage`
10. `app_settings`

## 3. LangGraph Agent Orchestration

`backend/app/agents/graph.py` compiles a typed `StateGraph` (`InterviewAgentState`):
1. `prepare_route`: maps detected question category (`technical`, `coding`, `system_design`, `hr`) to the specialized engine (`answer`, `coding`, `system_design`, `hr`).
2. `retrieve_evidence`: queries `ChromaKnowledgeStore` (OpenAI vector embeddings + SQLite lexical/profile scoring) and computes confidence (`high`, `medium`, `low`) strictly from retrieval similarity scores.
3. `compose_prompt`: injects engine-specific instructions (`prompts.py`) enforcing natural Indian professional English, direct-answer-first formatting, strict grounding, and explicit separation of implemented vs. proposed architecture.
4. `generate_answer_stream`: streams tokens from OpenAI Responses API (`client.responses.create(..., stream=True)`), emits `answer.started`, `answer.delta`, `answer.completed`, parses structured sections (`parser.py`), and logs token/cost usage in `model_usage`.
