# API & WebSocket Contracts

Base URL (localhost only): `http://127.0.0.1:8765`  
WebSocket URL: `ws://127.0.0.1:8765/ws/sessions/{session_id}`

## 1. REST Endpoints

### Health
- `GET /api/health` -> `{ status, database, chroma, openai_configured, raw_audio_persistence, bind_host, bind_port }`

### Sessions, Transcripts, Questions, Notes & Analytics
- `POST /api/sessions` — Create and start a new interview session.
- `GET /api/sessions` — List session history.
- `GET /api/sessions/{session_id}` — Fetch full session detail (transcripts, questions, answers, notes, analytics).
- `PATCH /api/sessions/{session_id}` — Update title, devices, or `audio_consent_granted`.
- `POST /api/sessions/{session_id}/pause` — Pause active session (emits `session.paused`).
- `POST /api/sessions/{session_id}/resume` — Resume paused session (emits `session.resumed`).
- `POST /api/sessions/{session_id}/stop` — Stop session, flush/clear audio buffers, cancel active stream (emits `session.stopped`).
- `DELETE /api/sessions/{session_id}` — Permanently delete session and cascaded children.
- `POST /api/sessions/{session_id}/answers/cancel` — Cancel active OpenAI Responses API stream or mock evaluation.
- `POST /api/sessions/{session_id}/mock/prepare` — Ingest optional inline JD text, analyze full Resume + JD + Portfolio dossier, prepare sequenced interview questions matching requested `count` (`1–30`) and `difficulty` (`default`, `easy`, `medium`, `difficult`), and synthesize spoken Q1 MP3 (`audio_b64`).
- `POST /api/sessions/{session_id}/mock/next-question` — Advance next prepared dossier question matching requested `focus` and `difficulty` (or generate a fresh Resume/JD/Portfolio adaptive question/follow-up) + in-memory female OpenAI TTS MP3 (`audio_b64`).
- `POST /api/sessions/{session_id}/mock/evaluate` — Evaluate candidate's spoken or typed answer against technical rigor and uploaded KB (`engine="mock_eval"`).
- `POST /api/sessions/{session_id}/speak` — Synthesize question or ideal answer coaching speech in memory (`audio_b64`).
- `POST /api/sessions/{session_id}/ask` — Practice an explicit custom question (`category_override`, `parent_question_id`, `coding_language`).
- `POST /api/sessions/{session_id}/notes`, `PUT /api/sessions/{session_id}/notes/{note_id}`, `DELETE /api/sessions/{session_id}/notes/{note_id}`.
- `POST /api/sessions/{session_id}/analyze`, `GET /api/sessions/{session_id}/analytics`.

### Knowledge Base & Project Profiles
- `POST /api/knowledge/upload` — Multipart upload (`.pdf`, `.docx`, `.md`, `.txt`) with `doc_category` (`resume`, `job_description`, `project`, `general`). Automatically extracts Project Knowledge profiles via OpenAI when `doc_category` is `resume` or `project` (skipped gracefully if key unset).
- `POST /api/knowledge/documents/{document_id}/extract-projects` — Extract and index grounded Project Knowledge profiles on demand from an uploaded resume or project document.
- `GET /api/knowledge/documents` — List uploaded documents & extracted metadata.
- `POST /api/knowledge/documents/{document_id}/reindex` — Re-extract, re-chunk, and re-embed document.
- `DELETE /api/knowledge/documents/{document_id}` — Delete document, chunks, Chroma vectors, and local uploaded copy.
- `POST /api/knowledge/reindex-all` — Re-index all uploaded documents and project profiles.
- `POST /api/knowledge/search` — Semantic + lexical hybrid retrieval test.
- `GET /api/knowledge/profiles`, `POST /api/knowledge/profiles`, `PUT /api/knowledge/profiles/{profile_id}`, `DELETE /api/knowledge/profiles/{profile_id}`.

### Settings, Usage & Privacy
- `GET /api/settings` — Returns config with masked API key preview (`sk-ab...1234`), never plain key.
- `PUT /api/settings` — Updates OpenAI key (write-only), models, audio device preferences, opacity, shortcuts, consent rules.
- `GET /api/settings/usage` — Aggregated OpenAI token, audio second, and estimated USD cost usage.
- `GET /api/settings/database/stats` — Row counts across tables + `raw_audio_files_on_disk` verification.
- `POST /api/settings/database/migrate` — Run/verify Alembic migrations and seed profiles.
- `DELETE /api/privacy/purge` — Delete all local sessions, documents, vectors, and usage logs (`include_profiles=false|true`, `include_settings=false|true`).

## 2. Typed WebSocket Events

Every server event uses envelope `{ "type": "<event>", "session_id": "<uuid>", "timestamp": "<iso8601>", "payload": { ... } }`:

| Event Type | Payload Highlights |
|---|---|
| `audio.status` | `source`, `active`, `device_name`, `rms_db`, `peak_db`, `clipping`, `buffer_fill_pct`, `echo_suppressed_frames`, `health` |
| `audio.error` | `source`, `code`, `message`, `recoverable` |
| `transcript.partial` | `transcript_id`, `source`, `speaker_label`, `text`, `is_final: false`, `start_ms`, `end_ms` |
| `transcript.final` | `transcript_id`, `source`, `speaker_label`, `text`, `is_final: true`, `start_ms`, `end_ms`, `provider`, `model` |
| `question.detected` | `question_id`, `transcript_id`, `question_text`, `is_follow_up`, `parent_question_id`, `context_summary` |
| `question.classified` | `question_id`, `category`, `subcategory`, `difficulty`, `engine`, `confidence`, `is_follow_up` |
| `answer.started` | `answer_id`, `question_id`, `engine`, `model` |
| `answer.delta` | `answer_id`, `question_id`, `delta`, `accumulated_text` |
| `answer.completed` | `answer_id`, `question_id`, `engine`, `model`, `direct_answer`, `full_markdown`, `structured_json`, `evidence_refs`, `confidence`, `confidence_score`, `latency_ms`, `usage` |
| `answer.error` | `answer_id`, `question_id`, `code`, `message` |
| `session.paused` | `status: "paused"`, `total_active_seconds` |
| `session.resumed` | `status: "active"`, `total_active_seconds` |
| `session.stopped` | `status: "stopped"`, `total_active_seconds` |

### Client-to-Server WebSocket Messages
- `audio.chunk`: `{ source, pcm_b64, timestamp_ms, sample_rate, channels, sample_format, device_name }`
- `audio.control`: `{ action: "stop" | "error", source, code?, message? }`
- `transcript.submit`: `{ source, speaker_label, text, is_final, auto_generate_answer }`
- `question.trigger`: `{ question_id, coding_language? }`
- `answer.cancel`: `{}`
- `session.ping`: `{}`
