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

