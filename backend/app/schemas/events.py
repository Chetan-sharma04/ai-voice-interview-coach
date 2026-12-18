"""Typed WebSocket event contracts (all 13 server events + inbound frames)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


class WSEventBase(BaseModel):
    """Base envelope for every typed WebSocket event."""

    type: str
    session_id: str
    timestamp: str = Field(default_factory=_now_iso)
    payload: dict[str, Any] = Field(default_factory=dict)


class AudioStatusPayload(BaseModel):
    source: Literal["microphone", "system_audio"]
    active: bool
    device_name: str | None = None
    rms_db: float = -96.0
    peak_db: float = -96.0
    clipping: bool = False
    buffer_fill_pct: float = 0.0
    echo_suppressed_frames: int = 0
    sample_rate: int = 16000
    health: Literal["healthy", "quiet", "clipping", "echo_suppressed", "inactive"] = "inactive"


class AudioErrorPayload(BaseModel):
    source: Literal["microphone", "system_audio", "pipeline"]
    code: str
    message: str
    recoverable: bool = True


class TranscriptEventPayload(BaseModel):
    transcript_id: str
    source: Literal["microphone", "system_audio", "manual"]
    speaker_label: str
    text: str
    is_final: bool
    start_ms: int = 0
    end_ms: int = 0
    confidence: float | None = None
    provider: str = "openai"
    model: str = "gpt-4o-mini-transcribe"


class QuestionDetectedPayload(BaseModel):
    question_id: str
    transcript_id: str | None = None
    question_text: str
    is_follow_up: bool = False
    parent_question_id: str | None = None
    context_summary: str | None = None


class QuestionClassifiedPayload(BaseModel):
    question_id: str
    question_text: str
    category: Literal["hr", "technical", "coding", "system_design"]
    subcategory: str | None = None
    difficulty: Literal["easy", "medium", "difficult"] = "medium"
    engine: Literal["answer", "coding", "system_design", "hr"]
    confidence: float = 0.85
    is_follow_up: bool = False


class AnswerStartedPayload(BaseModel):
    answer_id: str
    question_id: str
    engine: Literal["answer", "coding", "system_design", "hr", "mock_eval"]
    model: str


class AnswerDeltaPayload(BaseModel):
    answer_id: str
    question_id: str
    delta: str
    accumulated_text: str | None = None


class AnswerCompletedPayload(BaseModel):
    answer_id: str
    question_id: str
    engine: Literal["answer", "coding", "system_design", "hr", "mock_eval"]
    model: str
    direct_answer: str
    full_markdown: str
    structured_json: dict[str, Any] = Field(default_factory=dict)
    evidence_refs: list[dict[str, Any]] = Field(default_factory=list)
    confidence: Literal["high", "medium", "low"] = "medium"
    confidence_score: float = 0.5
    latency_ms: int = 0
    usage: dict[str, Any] = Field(default_factory=dict)


class AnswerErrorPayload(BaseModel):
    answer_id: str | None = None
    question_id: str
    code: str
    message: str


class SessionStatePayload(BaseModel):
    status: Literal["active", "paused", "stopped"]
    total_active_seconds: int = 0


SERVER_EVENT_TYPES = (
    "audio.status",
    "audio.error",
    "transcript.partial",
    "transcript.final",
    "question.detected",
    "question.classified",
    "answer.started",
    "answer.delta",
    "answer.completed",
    "answer.error",
    "session.paused",
    "session.resumed",
    "session.stopped",
)


def build_ws_event(event_type: str, session_id: str, payload: BaseModel | dict[str, Any]) -> dict[str, Any]:
    """Serialize a typed WebSocket event dict."""
    if event_type not in SERVER_EVENT_TYPES:
        raise ValueError(f"Unsupported WS event type: {event_type}")
    payload_dict = payload.model_dump() if isinstance(payload, BaseModel) else payload
    return WSEventBase(type=event_type, session_id=session_id, payload=payload_dict).model_dump()
