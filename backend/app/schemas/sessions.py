"""Pydantic schemas for sessions, transcripts, questions, answers, and notes."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class SessionCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    role_title: str | None = Field(default=None, max_length=255)
    company: str | None = Field(default=None, max_length=255)
    session_type: Literal["mixed", "technical", "coding", "system_design", "hr"] = "mixed"
    audio_consent_granted: bool = False
    mic_device: str | None = Field(default=None, max_length=255)
    system_audio_device: str | None = Field(default=None, max_length=255)


class SessionUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    role_title: str | None = None
    company: str | None = None
    audio_consent_granted: bool | None = None
    mic_device: str | None = None
    system_audio_device: str | None = None


class TranscriptOut(BaseModel):
    id: str
    session_id: str
    source: str
    speaker_label: str
    text: str
    is_final: bool
    start_ms: int
    end_ms: int
    confidence: float | None = None
    provider: str
    model: str
    is_echo_suppressed: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class TranscriptIngestRequest(BaseModel):
    source: Literal["microphone", "system_audio", "manual"] = "system_audio"
    speaker_label: Literal["interviewer", "candidate", "unknown"] = "interviewer"
    text: str = Field(min_length=1, max_length=8000)
    is_final: bool = True
    start_ms: int = 0
    end_ms: int = 0
    auto_generate_answer: bool = True


class QuestionOut(BaseModel):
    id: str
    session_id: str
    transcript_id: str | None = None
    question_text: str
    category: str
    subcategory: str | None = None
    is_follow_up: bool
    parent_question_id: str | None = None
    context_summary: str | None = None
    difficulty: str = "medium"
    confidence: float
    status: str
    created_at: datetime

    model_config = {"from_attributes": True}


class AnswerOut(BaseModel):
    id: str
    session_id: str
    question_id: str
    engine: str
    model: str
    direct_answer: str | None = None
    full_markdown: str
    structured_json: dict[str, Any] | None = None
    evidence_refs_json: list[dict[str, Any]] | None = None
    confidence: str
    confidence_score: float
    status: str
    latency_ms: int
    error_message: str | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class NoteCreateRequest(BaseModel):
    content: str = Field(min_length=1, max_length=10000)
    question_id: str | None = None
    tag: str | None = Field(default=None, max_length=64)


class NoteUpdateRequest(BaseModel):
    content: str = Field(min_length=1, max_length=10000)
    tag: str | None = Field(default=None, max_length=64)


class NoteOut(BaseModel):
    id: str
    session_id: str
    question_id: str | None = None
    content: str
    tag: str | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class AskQuestionRequest(BaseModel):
    question_text: str = Field(min_length=2, max_length=4000)
    category_override: Literal["hr", "technical", "coding", "system_design"] | None = None
    parent_question_id: str | None = None
    coding_language: Literal["python", "sql", "algorithms", "debugging"] | None = None


class AskVisionRequest(BaseModel):
    image_b64: str = Field(min_length=16, max_length=12_000_000)
    prompt_hint: str | None = Field(default=None, max_length=2000)


class MockQuestionRequest(BaseModel):
    focus: Literal["auto", "technical", "coding", "system_design", "hr"] = "auto"
    difficulty: Literal["default", "easy", "medium", "difficult"] = "default"
    parent_question_id: str | None = None
    question_id: str | None = None
    regenerate: bool = False
    speak: bool = True
    voice: str | None = None


class MockPrepareRequest(BaseModel):
    count: int = Field(default=6, ge=1, le=30)
    difficulty: Literal["default", "easy", "medium", "difficult"] = "default"
    job_description_text: str | None = Field(default=None, max_length=25000)
    speak_first: bool = True
    voice: str | None = None


class MockPrepareResponse(BaseModel):
    questions: list[QuestionOut]
    prep_brief: dict[str, Any] = Field(default_factory=dict)
    active_question: QuestionOut | None = None
    audio_b64: str | None = None
    mime_type: str = "audio/mpeg"
    voice: str | None = None
    tts_error: str | None = None


class MockQuestionResponse(BaseModel):
    question: QuestionOut
    interviewer_note: str = ""
    audio_b64: str | None = None
    mime_type: str = "audio/mpeg"
    voice: str | None = None
    tts_error: str | None = None


class MockEvaluateRequest(BaseModel):
    question_id: str
    answer_text: str = Field(min_length=1, max_length=12000)
    source: Literal["microphone", "manual"] = "manual"
    record_transcript: bool = True


class SpeakRequest(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    voice: str | None = None


class SpeakResponse(BaseModel):
    audio_b64: str
    mime_type: str = "audio/mpeg"
    voice: str
    model: str
    latency_ms: int = 0


class SessionSummaryOut(BaseModel):
    id: str
    title: str
    role_title: str | None = None
    company: str | None = None
    session_type: str
    status: str
    audio_consent_granted: bool
    mic_device: str | None = None
    system_audio_device: str | None = None
    started_at: datetime
    paused_at: datetime | None = None
    ended_at: datetime | None = None
    total_active_seconds: int
    summary: str | None = None
    completeness_score: float | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class SessionDetailOut(SessionSummaryOut):
    analytics_json: dict[str, Any] | None = None
    transcripts: list[TranscriptOut] = Field(default_factory=list)
    questions: list[QuestionOut] = Field(default_factory=list)
    answers: list[AnswerOut] = Field(default_factory=list)
    notes: list[NoteOut] = Field(default_factory=list)
