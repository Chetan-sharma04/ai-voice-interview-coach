"""End-to-end integration tests: REST, WebSocket 13 events, streaming Responses API, errors & privacy."""

from __future__ import annotations

import base64
import math

import numpy as np
from app.llm.openai_client import OpenAINotConfiguredError, StreamChunk
from app.sessions.manager import services
from fastapi.testclient import TestClient


def test_end_to_end_session_ws_streaming_and_analytics(client: TestClient, monkeypatch) -> None:
    # Configure masked API key via settings endpoint
    put_set = client.put("/api/settings", json={"openai_api_key": "sk-test-1234567890abcd"})
    assert put_set.status_code == 200
    assert put_set.json()["openai_configured"] is True
    assert "1234567890" not in (put_set.json()["openai_api_key_masked"] or "")
    assert put_set.json()["openai_api_key_masked"].endswith("abcd")

    # Mock OpenAI Responses API streaming
    async def _fake_stream(**_kwargs):
        yield StreamChunk(delta="## Direct Answer\n", done=False)
        yield StreamChunk(delta="We used Azure AI Search and FastAPI in Sherlook AI.", done=False)
        yield StreamChunk(
            delta="",
            done=True,
            full_text=(
                "## Direct Answer\nWe used Azure AI Search and FastAPI in Sherlook AI.\n\n"
                "## Explanation\nHybrid retrieval combines lexical and semantic ranking cleanly.\n\n"
                "## Project Example\nIn Sherlook AI 2.0 on Azure App Service, Azure OpenAI and Azure AI Search support supplier benchmarking.\n\n"
                "## Implemented vs Proposed\nImplemented: Azure PostgreSQL, Azure Functions. Proposed: Service Bus and Redis."
            ),
            input_tokens=180,
            output_tokens=65,
            total_tokens=245,
            latency_ms=120,
        )

    async def _fake_create_resp(**_kwargs):
        return (
            '{"completeness_score": 88.0, "missing_concepts": ["Rate limiting details"], '
            '"communication_feedback": ["Clear concise sentences."], '
            '"technical_gaps": ["Mention indexing SLA"], '
            '"interview_summary": "Strong Azure RAG explanation grounded in Sherlook AI.", '
            '"improvement_plan": [{"topic": "RAG Latency", "priority": "medium", "action": "Practice hybrid search tradeoffs"}]}',
            {"model": "gpt-4o-mini", "input_tokens": 120, "output_tokens": 60, "total_tokens": 180, "latency_ms": 95},
        )

    monkeypatch.setattr(services.orchestrator.openai_client, "stream_response", _fake_stream)
    monkeypatch.setattr(services.analytics.openai_client, "create_response", _fake_create_resp)

    # 1. Start session with explicit audio consent
    sess_res = client.post(
        "/api/sessions",
        json={
            "title": "Azure Principal AI Architect Mock",
            "role_title": "Principal AI Architect",
            "session_type": "technical",
            "audio_consent_granted": True,
        },
    )
    assert sess_res.status_code == 201
    sid = sess_res.json()["id"]

    # 2. Connect WebSocket, submit transcript -> detect -> classify -> stream answer
    with client.websocket_connect(f"/ws/sessions/{sid}") as ws:
        # Initial 2 audio.status events
        ev1 = ws.receive_json()
        ev2 = ws.receive_json()
        assert ev1["type"] == "audio.status"
        assert ev2["type"] == "audio.status"

        # Verify audio consent error path when consent revoked
        client.patch(f"/api/sessions/{sid}", json={"audio_consent_granted": False})
        pcm = (0.1 * np.sin(np.arange(1600, dtype=np.float32) * 2 * math.pi * 440 / 16000) * 32767).astype("<i2").tobytes()
        ws.send_json(
            {
                "type": "audio.chunk",
                "payload": {
                    "source": "system_audio",
                    "pcm_b64": base64.b64encode(pcm).decode("ascii"),
                    "timestamp_ms": 1000,
                },
            }
        )
        consent_err = ws.receive_json()
        assert consent_err["type"] == "audio.error"
        assert consent_err["payload"]["code"] == "CONSENT_REQUIRED"

        # Re-grant consent & verify audio.status works
        client.patch(f"/api/sessions/{sid}", json={"audio_consent_granted": True})
        ws.send_json(
            {
                "type": "audio.chunk",
                "payload": {
                    "source": "system_audio",
                    "pcm_b64": base64.b64encode(pcm).decode("ascii"),
                    "timestamp_ms": 1200,
                    "device_name": "macOS Process Tap",
                },
            }
        )
        audio_stat = ws.receive_json()
        assert audio_stat["type"] == "audio.status"
        assert audio_stat["payload"]["active"] is True

        # Submit finalized interviewer question
        ws.send_json(
            {
                "type": "transcript.submit",
                "payload": {
                    "source": "system_audio",
                    "speaker_label": "interviewer",
                    "text": "How did you architect RAG retrieval in Sherlook AI?",
                    "is_final": True,
                },
            }
        )
        received_types = []
        for _ in range(10):
            ev = ws.receive_json()
            received_types.append(ev["type"])
            if ev["type"] == "answer.completed":
                completed_ev = ev
                break
        assert "transcript.final" in received_types
        assert "question.detected" in received_types
        assert "question.classified" in received_types
        assert "answer.started" in received_types
        assert "answer.delta" in received_types
        assert "answer.completed" in received_types
        assert "Sherlook AI" in completed_ev["payload"]["full_markdown"]
        assert completed_ev["payload"]["usage"]["total_tokens"] == 245

        # Pause, Resume, Stop lifecycle events
        assert client.post(f"/api/sessions/{sid}/pause").status_code == 200
        assert ws.receive_json()["type"] == "session.paused"

        assert client.post(f"/api/sessions/{sid}/resume").status_code == 200
        assert ws.receive_json()["type"] == "session.resumed"

        assert client.post(f"/api/sessions/{sid}/stop").status_code == 200
        assert ws.receive_json()["type"] == "session.stopped"

    # 3. Add note, reopen session, verify persistence
    note_res = client.post(
        f"/api/sessions/{sid}/notes",
        json={"content": "Remember to emphasize Service Bus is proposed.", "tag": "architecture"},
    )
    assert note_res.status_code == 201

    detail = client.get(f"/api/sessions/{sid}").json()
    assert detail["status"] == "stopped"
    assert len(detail["transcripts"]) == 1
    assert len(detail["questions"]) == 1
    assert len(detail["answers"]) == 1
    assert len(detail["notes"]) == 1

    # 4. Generate analytics & check usage
    analytics = client.post(f"/api/sessions/{sid}/analyze").json()
    assert analytics["completeness_score"] == 88.0
    assert "Sherlook AI" in analytics["interview_summary"]

    usage = client.get("/api/settings/usage").json()
    assert usage["total_tokens"] >= 245

    stats = client.get("/api/settings/database/stats").json()
    assert stats["raw_audio_files_on_disk"] == 0

    # 5. Purge local data
    purge = client.delete("/api/privacy/purge").json()
    assert purge["purged"] is True
    assert client.get("/api/sessions").json() == []


def test_missing_openai_key_returns_clear_error_event(client: TestClient, monkeypatch) -> None:
    async def _fail_not_configured(**_kwargs):
        if False:
            yield StreamChunk()
        raise OpenAINotConfiguredError("OpenAI API key is not configured.")

    monkeypatch.setattr(services.orchestrator.openai_client, "stream_response", _fail_not_configured)

    sid = client.post(
        "/api/sessions",
        json={"title": "Missing Key Test", "audio_consent_granted": False},
    ).json()["id"]

    with client.websocket_connect(f"/ws/sessions/{sid}") as ws:
        ws.receive_json()
        ws.receive_json()
        ws.send_json(
            {
                "type": "transcript.submit",
                "payload": {
                    "source": "manual",
                    "speaker_label": "interviewer",
                    "text": "Explain LangGraph state checkpointing?",
                    "is_final": True,
                },
            }
        )
        events = [ws.receive_json() for _ in range(5)]
        err = next(e for e in events if e["type"] == "answer.error")
        assert err["payload"]["code"] == "OPENAI_NOT_CONFIGURED"


def test_cors_blocks_non_local_origin(client: TestClient) -> None:
    res = client.options(
        "/api/health",
        headers={
            "Origin": "https://evil.example.com",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert "access-control-allow-origin" not in res.headers


def test_vision_screen_capture_question_streams_answer(client: TestClient, monkeypatch) -> None:
    async def _fake_vision_stream(**kwargs):
        # Verify multimodal list payload with input_image
        inp = kwargs.get("input_text")
        assert isinstance(inp, list)
        assert inp[0]["content"][1]["type"] == "input_image"
        yield StreamChunk(delta="```python\ndef two_sum(nums, target):\n    pass\n```", done=False)
        yield StreamChunk(
            delta="",
            done=True,
            full_text="Use a hash map in O(n) time.\n\n```python\ndef two_sum(nums, target):\n    pass\n```",
            input_tokens=220,
            output_tokens=30,
            total_tokens=250,
            latency_ms=85,
        )

    monkeypatch.setattr(services.orchestrator.openai_client, "stream_response", _fake_vision_stream)
    sid = client.post("/api/sessions", json={"title": "Vision Coding Test"}).json()["id"]
    with client.websocket_connect(f"/ws/sessions/{sid}") as ws:
        ws.receive_json()
        ws.receive_json()
        res = client.post(
            f"/api/sessions/{sid}/ask-vision",
            json={"image_b64": base64.b64encode(b"fake_png_bytes_123456").decode("ascii")},
        )
        assert res.status_code == 200
        seen = []
        for _ in range(8):
            ev = ws.receive_json()
            seen.append(ev["type"])
            if ev["type"] == "answer.completed":
                assert "two_sum" in ev["payload"]["full_markdown"]
                break
        assert "answer.completed" in seen


def test_mock_interview_question_tts_and_answer_evaluation(client: TestClient, monkeypatch) -> None:
    put_set = client.put(
        "/api/settings",
        json={"openai_api_key": "sk-test-1234567890abcd", "openai_tts_voice": "nova"},
    )
    assert put_set.status_code == 200
    assert put_set.json()["openai_tts_voice"] == "nova"

    async def _fake_mock_q(**_kwargs):
        return (
            '{"question_text": "Why does Sherlook AI separate Azure PostgreSQL from Azure AI Search?", '
            '"category": "technical", "subcategory": "architecture_tradeoffs", '
            '"expected_concepts": ["ACID case state", "hybrid search scaling"], '
            '"interviewer_note": "Probes data boundary decisions."}',
            {"model": "gpt-4o-mini", "input_tokens": 110, "output_tokens": 45, "total_tokens": 155, "latency_ms": 60},
        )

    async def _fake_tts(**kwargs):
        return (
            b"ID3fakemp3bytes",
            {
                "model": "gpt-4o-mini-tts",
                "voice": kwargs.get("voice") or "nova",
                "char_count": len(kwargs.get("text", "")),
                "estimated_cost_usd": 0.0012,
                "latency_ms": 40,
            },
        )

    eval_md = (
        "## Score: 86/100\n"
        "- **Technical Accuracy:** 22/25\n"
        "- **Resume & JD Grounding:** 22/25\n"
        "- **Architecture & Trade-offs:** 21/25\n"
        "- **Communication Clarity:** 21/25\n"
        "- **Verdict:** Strong separation of transactional state and vector retrieval.\n\n"
        "## What You Nailed\n"
        "- Accurately cited Azure PostgreSQL for ACID case state.\n\n"
        "## Missed Concepts & Improvements\n"
        "- Note explicitly that Service Bus and Redis are proposed extensions.\n\n"
        "## Recommended Principal-Architect Answer\n"
        "In Sherlook AI on Azure App Service, we keep procurement audit records in Azure PostgreSQL while Azure AI Search handles hybrid RFP indexing.\n\n"
        "## Suggested Follow-up Question\n"
        "How do you handle indexing eventual consistency between Event Grid and PostgreSQL?"
    )

    async def _fake_eval_stream(**_kwargs):
        yield StreamChunk(delta="## Score: 86/100\n", done=False)
        yield StreamChunk(
            delta="",
            done=True,
            full_text=eval_md,
            input_tokens=200,
            output_tokens=90,
            total_tokens=290,
            latency_ms=110,
        )

    monkeypatch.setattr(services.orchestrator.openai_client, "create_response", _fake_mock_q)
    monkeypatch.setattr(services.orchestrator.openai_client, "synthesize_speech", _fake_tts)
    monkeypatch.setattr(services.orchestrator.openai_client, "stream_response", _fake_eval_stream)

    sid = client.post(
        "/api/sessions",
        json={"title": "Voice Mock Interview Test", "role_title": "Principal AI Architect", "audio_consent_granted": True},
    ).json()["id"]

    with client.websocket_connect(f"/ws/sessions/{sid}") as ws:
        ws.receive_json()
        ws.receive_json()

        q_res = client.post(
            f"/api/sessions/{sid}/mock/next-question",
            json={"focus": "technical", "speak": True, "voice": "nova"},
        )
        assert q_res.status_code == 200
        q_body = q_res.json()
        qid = q_body["question"]["id"]
        assert "Sherlook AI" in q_body["question"]["question_text"]
        assert q_body["voice"] == "nova"
        assert base64.b64decode(q_body["audio_b64"]) == b"ID3fakemp3bytes"

        # Consume question.detected + question.classified WS events
        ev_det = ws.receive_json()
        ev_cls = ws.receive_json()
        assert ev_det["type"] == "question.detected"
        assert ev_cls["type"] == "question.classified"

        # Evaluate candidate spoken/typed answer
        eval_res = client.post(
            f"/api/sessions/{sid}/mock/evaluate",
            json={
                "question_id": qid,
                "answer_text": "We keep procurement case state in Azure PostgreSQL for ACID integrity and run Azure AI Search for hybrid RAG.",
                "source": "manual",
            },
        )
        assert eval_res.status_code == 200

        seen = []
        completed_payload = None
        for _ in range(10):
            ev = ws.receive_json()
            seen.append(ev["type"])
            if ev["type"] == "answer.completed":
                completed_payload = ev["payload"]
                break

        assert "transcript.final" in seen
        assert "answer.started" in seen
        assert "answer.completed" in seen
        assert completed_payload is not None
        assert completed_payload["engine"] == "mock_eval"
        assert completed_payload["structured_json"]["overall_score"] == 86.0
        assert completed_payload["structured_json"]["rubric"]["technical_accuracy"] == 22
        assert "Event Grid" in completed_payload["structured_json"]["follow_up_question"]

    # Speak endpoint works in RAM & keeps zero raw audio files on disk
    spk = client.post(f"/api/sessions/{sid}/speak", json={"text": "Nice summary.", "voice": "coral"})
    assert spk.status_code == 200
    assert spk.json()["voice"] == "coral"
    assert client.get("/api/settings/database/stats").json()["raw_audio_files_on_disk"] == 0


def test_prepare_interview_plan_reads_resume_jd_and_queues_questions(client: TestClient, monkeypatch) -> None:
    client.put("/api/settings", json={"openai_api_key": "sk-test-1234567890abcd"})
    seen_prompts: list[str] = []

    async def _fake_plan_resp(**kwargs):
        seen_prompts.append(str(kwargs.get("input_text", "")))
        return (
            '{"candidate_skills": ["LangGraph", "Azure AI Search", "FastAPI"], '
            '"jd_focus_areas": ["Kafka event pipelines", "Hybrid RAG"], '
            '"prep_summary": "Candidate aligns strongly on RAG and FastAPI; probing Kafka event ingestion depth.", '
            '"questions": ['
            '{"question_text": "In Sherlook AI on Azure App Service, why keep procurement state in PostgreSQL alongside Azure AI Search?", '
            '"category": "technical", "subcategory": "rag_boundaries", '
            '"source_basis": "Resume: Sherlook AI + JD: Hybrid RAG", "expected_concepts": ["ACID transactions", "vector index"]},'
            '{"question_text": "Walk through how BeetleBot uses Kafka and Argo Workflows for asynchronous ingestion.", '
            '"category": "system_design", "subcategory": "event_driven_rag", '
            '"source_basis": "JD: Kafka pipelines + Portfolio: BeetleBot", "expected_concepts": ["backpressure", "idempotency"]}'
            ']}',
            {"model": "gpt-4o", "input_tokens": 350, "output_tokens": 180, "total_tokens": 530, "latency_ms": 95},
        )

    async def _fake_tts(**kwargs):
        return (
            b"ID3planmp3",
            {"model": "gpt-4o-mini-tts", "voice": "coral", "char_count": 40, "estimated_cost_usd": 0.001, "latency_ms": 25},
        )

    async def _fake_embed(texts, **_kwargs):
        return [[0.1] * 8 for _ in texts], {"model": "text-embedding-3-small", "input_tokens": 10, "total_tokens": 10, "latency_ms": 5}

    monkeypatch.setattr(services.rag_store.openai_client, "create_embeddings", _fake_embed)
    monkeypatch.setattr(services.orchestrator.openai_client, "create_response", _fake_plan_resp)
    monkeypatch.setattr(services.orchestrator.openai_client, "synthesize_speech", _fake_tts)

    # Add a user project profile first to verify prompt grounding reads dynamic user projects
    client.post(
        "/api/knowledge/profiles",
        json={
            "name": "Sherlook AI",
            "domain": "Procurement Intelligence",
            "cloud_platform": "Azure",
            "business_problem": "Supplier comparison and rate benchmarking.",
            "implemented_architecture_json": ["FastAPI", "Azure AI Search", "Azure PostgreSQL"],
        },
    )

    sid = client.post(
        "/api/sessions",
        json={"title": "Dossier Plan Test", "role_title": "Principal AI Architect", "audio_consent_granted": True},
    ).json()["id"]

    prep = client.post(
        f"/api/sessions/{sid}/mock/prepare",
        json={
            "count": 2,
            "job_description_text": "Looking for Principal AI Architect experienced in Kafka event pipelines and Azure AI Search RAG.",
            "speak_first": True,
            "voice": "coral",
        },
    )
    assert prep.status_code == 200
    body = prep.json()
    assert len(body["questions"]) == 2
    assert body["questions"][0]["status"] == "classified"
    assert body["questions"][1]["status"] == "prepared"
    assert body["prep_brief"]["candidate_skills"] == ["LangGraph", "Azure AI Search", "FastAPI"]
    assert base64.b64decode(body["audio_b64"]) == b"ID3planmp3"
    assert any("Kafka event pipelines" in p for p in seen_prompts)
    assert any("Sherlook AI" in p for p in seen_prompts)

    # Next Mock Question pops queued Q2 cleanly without calling create_response again
    called_before = len(seen_prompts)
    nxt = client.post(
        f"/api/sessions/{sid}/mock/next-question",
        json={"focus": "auto", "speak": True},
    )
    assert nxt.status_code == 200
    assert len(seen_prompts) == called_before
    assert "BeetleBot" in nxt.json()["question"]["question_text"]
    assert nxt.json()["question"]["status"] == "classified"


def test_custom_question_count_and_difficulty_filtering(client: TestClient, monkeypatch) -> None:
    client.put("/api/settings", json={"openai_api_key": "sk-test-1234567890abcd"})
    plan_calls = 0

    async def _fake_resp(**kwargs):
        nonlocal plan_calls
        instructions = str(kwargs.get("instructions", ""))
        if "preparing a personalized" in instructions:
            plan_calls += 1
            if plan_calls == 1:
                items = [
                    {
                        "question_text": "Walk through Sherlook AI Azure App Service flow.",
                        "category": "technical",
                        "difficulty": "easy",
                        "source_basis": "Resume: Sherlook AI",
                    },
                    {
                        "question_text": "Explain distributed locking failure modes in FleetPulse Nexus?",
                        "category": "system_design",
                        "difficulty": "difficult",
                        "source_basis": "Resume: FleetPulse Nexus",
                    },
                    *[
                        {
                            "question_text": f"Moderate architecture question {i} on BeetleBot.",
                            "category": "technical",
                            "difficulty": "moderate",
                            "source_basis": "Resume: BeetleBot",
                        }
                        for i in range(1, 5)
                    ],
                ]
            else:
                items = [
                    {
                        "question_text": f"Topup moderate question {i} on AVA Chatbot.",
                        "category": "technical",
                        "difficulty": "medium",
                        "source_basis": "Portfolio: AVA Chatbot",
                    }
                    for i in range(1, 5)
                ]
            import json as _json

            return (
                _json.dumps(
                    {
                        "candidate_skills": ["LangGraph"],
                        "jd_focus_areas": ["Distributed RAG"],
                        "prep_summary": "Top-up plan generated cleanly.",
                        "questions": items,
                    }
                ),
                {"model": "gpt-4o", "input_tokens": 200, "output_tokens": 120, "total_tokens": 320, "latency_ms": 50},
            )

        return (
            '{"question_text": "What core tables back Lastenheft Assistant workflows?", '
            '"category": "technical", "subcategory": "foundations", "difficulty": "easy", '
            '"source_basis": "Portfolio: Lastenheft Assistant", "expected_concepts": ["Docx extraction"], '
            '"interviewer_note": "Easy check."}',
            {"model": "gpt-4o", "input_tokens": 100, "output_tokens": 60, "total_tokens": 160, "latency_ms": 40},
        )

    async def _fake_tts(**_kwargs):
        return (
            b"ID3diff",
            {"model": "gpt-4o-mini-tts", "voice": "coral", "char_count": 20, "estimated_cost_usd": 0.001, "latency_ms": 15},
        )

    async def _fake_embed(texts, **_kwargs):
        return [[0.1] * 8 for _ in texts], {"model": "text-embedding-3-small", "input_tokens": 10, "total_tokens": 10, "latency_ms": 5}

    monkeypatch.setattr(services.rag_store.openai_client, "create_embeddings", _fake_embed)
    monkeypatch.setattr(services.orchestrator.openai_client, "create_response", _fake_resp)
    monkeypatch.setattr(services.orchestrator.openai_client, "synthesize_speech", _fake_tts)

    sid = client.post(
        "/api/sessions",
        json={"title": "Count & Difficulty Test", "audio_consent_granted": True},
    ).json()["id"]

    prep = client.post(
        f"/api/sessions/{sid}/mock/prepare",
        json={"count": 10, "difficulty": "default", "speak_first": True},
    )
    assert prep.status_code == 200
    questions = prep.json()["questions"]
    assert len(questions) == 10
    assert questions[0]["difficulty"] == "easy"
    assert questions[1]["difficulty"] == "difficult"
    assert questions[2]["difficulty"] == "medium"

    # Requesting 'difficult' pulls the queued difficult question directly without calling OpenAI
    calls_before = plan_calls
    diff_res = client.post(
        f"/api/sessions/{sid}/mock/next-question",
        json={"focus": "auto", "difficulty": "difficult", "speak": True},
    )
    assert diff_res.status_code == 200
    assert diff_res.json()["question"]["difficulty"] == "difficult"
    assert "FleetPulse Nexus" in diff_res.json()["question"]["question_text"]
    assert plan_calls == calls_before

    # No easy questions remain in queue, so requesting 'easy' synthesizes a fresh easy question
    easy_res = client.post(
        f"/api/sessions/{sid}/mock/next-question",
        json={"focus": "auto", "difficulty": "easy", "speak": True},
    )
    assert easy_res.status_code == 200
    assert easy_res.json()["question"]["difficulty"] == "easy"
    assert "Lastenheft" in easy_res.json()["question"]["question_text"]

