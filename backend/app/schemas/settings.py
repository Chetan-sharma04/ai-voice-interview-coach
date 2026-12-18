"""Pydantic schemas for settings, privacy, usage metrics, and analytics."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class SettingsOut(BaseModel):
    openai_configured: bool
    openai_api_key_masked: str | None = None
    openai_responses_model: str
    openai_fast_model: str
    openai_transcription_provider: str
    openai_transcription_model: str
    openai_tts_model: str = "gpt-4o-mini-tts"
    openai_tts_voice: str = "coral"
    openai_embedding_model: str
    auto_generate_answers: bool = True
    auto_speak_questions: bool = True
    auto_speak_feedback: bool = False
    require_explicit_audio_consent: bool = True
    mic_device_id: str | None = None
    system_audio_device_id: str | None = None
    window_opacity: float = 1.0
    always_on_top: bool = False
    compact_mode: bool = False
    shortcuts: dict[str, str] = Field(default_factory=dict)


class SettingsUpdateRequest(BaseModel):
    openai_api_key: str | None = Field(default=None, description="Write-only; stored in backend only")
    openai_responses_model: str | None = None
    openai_fast_model: str | None = None
    openai_transcription_provider: str | None = None
    openai_transcription_model: str | None = None
    openai_tts_model: str | None = None
    openai_tts_voice: str | None = None
    openai_embedding_model: str | None = None
    auto_generate_answers: bool | None = None
    auto_speak_questions: bool | None = None
    auto_speak_feedback: bool | None = None
    require_explicit_audio_consent: bool | None = None
    mic_device_id: str | None = None
    system_audio_device_id: str | None = None
    window_opacity: float | None = Field(default=None, ge=0.35, le=1.0)
    always_on_top: bool | None = None
    compact_mode: bool | None = None
    shortcuts: dict[str, str] | None = None


class UsageSummaryOut(BaseModel):
    total_calls: int
    total_input_tokens: int
    total_output_tokens: int
    total_tokens: int
    total_audio_seconds: float
    total_estimated_cost_usd: float
    by_model: list[dict[str, Any]] = Field(default_factory=list)


class AnalyticsReportOut(BaseModel):
    session_id: str
    completeness_score: float
    question_count: int
    answered_count: int
    missing_concepts: list[str]
    communication_feedback: list[str]
    technical_gaps: list[str]
    interview_summary: str
    improvement_plan: list[dict[str, Any]]
    per_question_scores: list[dict[str, Any]] = Field(default_factory=list)
    generated_at: datetime


class HealthResponse(BaseModel):
    status: str
    database: bool
    chroma: bool
    openai_configured: bool
    raw_audio_persistence: bool = False
    bind_host: str
    bind_port: int


class DatabaseStatsOut(BaseModel):
    sessions: int
    transcripts: int
    questions: int
    answers: int
    notes: int
    documents: int
    chunks: int
    project_profiles: int
    usage_records: int
    raw_audio_files_on_disk: int
