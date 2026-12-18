"""Tests for OpenAI STT, retry/cancellation, unavailable devices, and error resilience."""

from __future__ import annotations

import asyncio
import base64
import math
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import numpy as np
import pytest
from app.llm.openai_client import OpenAIResponsesClient, StreamChunk
from app.sessions.manager import services
from fastapi.testclient import TestClient
from openai import APITimeoutError


def test_audio_chunk_triggers_stt_and_emits_final_transcript(client: TestClient, monkeypatch) -> None:
    client.put("/api/settings", json={"openai_api_key": "sk-test-1234567890abcd"})

    async def _fake_transcribe(**_kwargs):
        return SimpleNamespace(text="Walk me through FleetPulse Nexus.")

    fake_client = SimpleNamespace(
        audio=SimpleNamespace(
            transcriptions=SimpleNamespace(create=AsyncMock(side_effect=_fake_transcribe))
        )
    )
    monkeypatch.setattr(services.transcription.openai_client, "build_client", lambda _db=None: fake_client)

    async def _fake_stream(**_kwargs):
        yield StreamChunk(delta="## Direct Answer\nFleetPulse uses AWS IoT Core and LangGraph.", done=False)
        yield StreamChunk(
            delta="",
            done=True,
            full_text="## Direct Answer\nFleetPulse uses AWS IoT Core and LangGraph.",
            input_tokens=80,
            output_tokens=20,
            total_tokens=100,
            latency_ms=45,
        )

    monkeypatch.setattr(services.orchestrator.openai_client, "stream_response", _fake_stream)

    sid = client.post(
        "/api/sessions",
        json={"title": "STT Integration Test", "audio_consent_granted": True},
    ).json()["id"]

    # Create 500ms speech followed by 800ms silence to trigger VAD endpointing
    sr = 16000
    t_speech = np.arange(int(sr * 0.5), dtype=np.float32) / sr
    speech_pcm = (0.35 * np.sin(2 * math.pi * 440 * t_speech) * 32767).astype("<i2").tobytes()
    silence_pcm = np.zeros(int(sr * 0.8), dtype="<i2").tobytes()

    with client.websocket_connect(f"/ws/sessions/{sid}") as ws:
        ws.receive_json()
        ws.receive_json()
        ws.send_json(
            {
                "type": "audio.chunk",
                "payload": {
                    "source": "system_audio",
                    "pcm_b64": base64.b64encode(speech_pcm).decode("ascii"),
                    "timestamp_ms": 1000,
                },
            }
        )
        ws.send_json(
            {
                "type": "audio.chunk",
                "payload": {
                    "source": "system_audio",
                    "pcm_b64": base64.b64encode(silence_pcm).decode("ascii"),
                    "timestamp_ms": 1500,
                },
            }
        )
        seen = []
        for _ in range(12):
            ev = ws.receive_json()
            seen.append(ev["type"])
            if ev["type"] == "answer.completed":
                break
        assert "transcript.final" in seen
        assert "question.detected" in seen
        assert "answer.completed" in seen


def test_audio_error_relay_for_permission_or_device_failure(client: TestClient) -> None:
    sid = client.post(
        "/api/sessions",
        json={"title": "Audio Permission Error Test", "audio_consent_granted": True},
    ).json()["id"]

    with client.websocket_connect(f"/ws/sessions/{sid}") as ws:
        ws.receive_json()
        ws.receive_json()
        ws.send_json(
            {
                "type": "audio.control",
                "payload": {
                    "action": "error",
                    "source": "system_audio",
                    "code": "PERMISSION_DENIED",
                    "message": "System audio permission denied by macOS.",
                },
            }
        )
        err = ws.receive_json()
        assert err["type"] == "audio.error"
        assert err["payload"]["code"] == "PERMISSION_DENIED"


def test_interrupted_stream_cancellation(client: TestClient, monkeypatch) -> None:
    async def _slow_stream(*, cancel_event=None, **_kwargs):
        yield StreamChunk(delta="## Direct Answer\nStarting...", done=False)
        for _ in range(20):
            if cancel_event and cancel_event.is_set():
                from app.llm.openai_client import GenerationCancelledError

                raise GenerationCancelledError("Cancelled mid-stream")
            await asyncio.sleep(0.02)
        yield StreamChunk(delta="", done=True, full_text="done")

    monkeypatch.setattr(services.orchestrator.openai_client, "stream_response", _slow_stream)

    sid = client.post("/api/sessions", json={"title": "Cancel Stream Test"}).json()["id"]
    with client.websocket_connect(f"/ws/sessions/{sid}") as ws:
        ws.receive_json()
        ws.receive_json()
        ws.send_json(
            {
                "type": "transcript.submit",
                "payload": {
                    "source": "manual",
                    "speaker_label": "interviewer",
                    "text": "How do you design a distributed rate limiter?",
                    "is_final": True,
                },
            }
        )
        for _ in range(10):
            ev = ws.receive_json()
            if ev["type"] == "answer.delta":
                ws.send_json({"type": "answer.cancel", "payload": {}})
            if ev["type"] == "answer.error":
                assert ev["payload"]["code"] == "CANCELLED"
                break
        else:
            raise AssertionError("Expected answer.error CANCELLED event")


@pytest.mark.asyncio
async def test_openai_client_retries_on_transient_timeout(monkeypatch) -> None:
    attempts = {"n": 0}

    class _FakeRespAPI:
        async def create(self, **_kwargs):
            attempts["n"] += 1
            if attempts["n"] == 1:
                req = httpx.Request("POST", "https://api.openai.com/v1/responses")
                raise APITimeoutError(request=req)
            return SimpleNamespace(
                output_text="Recovered response",
                usage=SimpleNamespace(input_tokens=10, output_tokens=5, total_tokens=15),
            )

    client = OpenAIResponsesClient(api_key="sk-test-retry")
    monkeypatch.setattr(client, "build_client", lambda _db=None: SimpleNamespace(responses=_FakeRespAPI()))
    text, meta = await client.create_response(db=None, instructions="sys", input_text="hi")
    assert text == "Recovered response"
    assert attempts["n"] == 2
    assert meta["total_tokens"] == 15


def test_session_not_found_and_invalid_upload_errors(client: TestClient) -> None:
    assert client.get("/api/sessions/nonexistent-uuid").status_code == 404
    res = client.post(
        "/api/knowledge/upload",
        files={"file": ("malware.exe", b"MZ", "application/octet-stream")},
        data={"doc_category": "general"},
    )
    assert res.status_code == 400


def test_env_path_resolution_and_backend_dotenv_fallback(tmp_path, monkeypatch) -> None:
    from pathlib import Path

    import app.config as config_mod
    import app.llm.openai_client as llm_mod
    from app.llm.openai_client import get_runtime_openai_api_key

    # Verify default repo/backend directory resolution in source module
    cfg_file = Path(config_mod.__file__).resolve()
    assert cfg_file.parents[1].name == "backend"
    assert cfg_file.parents[2].name == "interview-copilot"

    # Verify backend/.env overrides blank root .env dynamically
    (tmp_path / ".env").write_text("OPENAI_API_KEY=\n", encoding="utf-8")
    (tmp_path / "backend").mkdir(exist_ok=True)
    (tmp_path / "backend" / ".env").write_text("OPENAI_API_KEY=sk-test-from-backend-dotenv\n", encoding="utf-8")

    monkeypatch.setattr(config_mod.settings, "openai_api_key", "")
    monkeypatch.setattr(llm_mod, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(llm_mod, "BACKEND_DIR", tmp_path / "backend")
    assert get_runtime_openai_api_key(None) == "sk-test-from-backend-dotenv"


def test_two_consecutive_push_to_talk_mic_turns_generate_answers(
    client: TestClient, monkeypatch
) -> None:
    client.put("/api/settings", json={"openai_api_key": "sk-test-1234567890abcd"})
    turns = iter(["What is Sherlook AI?", "How does FleetPulse Nexus work?"])

    async def _fake_transcribe(**_kwargs):
        return SimpleNamespace(text=next(turns))

    fake_client = SimpleNamespace(
        audio=SimpleNamespace(
            transcriptions=SimpleNamespace(create=AsyncMock(side_effect=_fake_transcribe))
        )
    )
    monkeypatch.setattr(
        services.transcription.openai_client, "build_client", lambda _db=None: fake_client
    )

    async def _fake_stream(**kwargs):
        inp = str(kwargs.get("input_text", ""))
        reply = f"Answer for: {inp[:40]}"
        yield StreamChunk(delta=reply, done=False)
        yield StreamChunk(
            delta="",
            done=True,
            full_text=reply,
            input_tokens=40,
            output_tokens=15,
            total_tokens=55,
            latency_ms=30,
        )

    monkeypatch.setattr(services.orchestrator.openai_client, "stream_response", _fake_stream)

    sid = client.post(
        "/api/sessions",
        json={"title": "Mic 2-Turn Test", "audio_consent_granted": True},
    ).json()["id"]

    sr = 16000
    t = np.arange(int(sr * 0.4), dtype=np.float32) / sr
    speech_1 = (0.25 * np.sin(2 * math.pi * 440 * t) * 32767).astype("<i2").tobytes()
    speech_2 = (0.25 * np.sin(2 * math.pi * 554 * t) * 32767).astype("<i2").tobytes()

    with client.websocket_connect(f"/ws/sessions/{sid}") as ws:
        ws.receive_json()
        ws.receive_json()

        for speech in (speech_1, speech_2):
            ws.send_json(
                {
                    "type": "audio.chunk",
                    "payload": {
                        "source": "microphone",
                        "pcm_b64": base64.b64encode(speech).decode("ascii"),
                        "timestamp_ms": 1000,
                    },
                }
            )
            ws.send_json(
                {
                    "type": "audio.control",
                    "payload": {
                        "action": "stop",
                        "source": "microphone",
                        "auto_generate_answer": True,
                    },
                }
            )
            completed = False
            for _ in range(12):
                ev = ws.receive_json()
                if ev["type"] == "answer.completed":
                    completed = True
                    break
            assert completed is True

    detail = client.get(f"/api/sessions/{sid}").json()
    assert len(detail["questions"]) == 2
    assert len(detail["answers"]) == 2

