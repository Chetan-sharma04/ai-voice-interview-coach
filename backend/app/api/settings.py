"""REST API routes for settings, usage analytics, database maintenance, and privacy deletion."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.core.security import mask_api_key
from app.database.migrations import run_migrations
from app.database.seed import DEFAULT_APP_SETTINGS, seed_initial_data
from app.database.session import get_db
from app.llm.openai_client import get_runtime_openai_api_key
from app.models.entities import (
    AnswerSuggestion,
    AppSetting,
    InterviewNote,
    InterviewSession,
    KnowledgeChunk,
    KnowledgeDocument,
    ModelUsage,
    ProjectProfile,
    Question,
    Transcript,
)
from app.schemas.settings import (
    DatabaseStatsOut,
    SettingsOut,
    SettingsUpdateRequest,
    UsageSummaryOut,
)
from app.sessions.manager import services

router = APIRouter(prefix="/api", tags=["settings-privacy"])


def _read_setting(db: Session, key: str, default: Any) -> Any:
    row = db.scalar(select(AppSetting).where(AppSetting.key == key))
    if row is None or row.value_json is None:
        return default
    return row.value_json


def _upsert_setting(db: Session, key: str, value: Any, is_secret: bool = False) -> None:
    row = db.scalar(select(AppSetting).where(AppSetting.key == key))
    if row is None:
        db.add(AppSetting(key=key, value_json=value, is_secret=is_secret))
    else:
        row.value_json = value
        row.is_secret = is_secret


def _count_raw_audio_files() -> int:
    audio_exts = {".wav", ".pcm", ".mp3", ".m4a", ".aac", ".ogg", ".flac", ".webm"}
    if not settings.local_data_dir.exists():
        return 0
    return sum(
        1
        for p in settings.local_data_dir.rglob("*")
        if p.is_file() and p.suffix.lower() in audio_exts
    )


@router.get("/settings", response_model=SettingsOut)
def get_settings(db: Session = Depends(get_db)) -> SettingsOut:
    raw_key = get_runtime_openai_api_key(db)
    return SettingsOut(
        openai_configured=bool(raw_key),
        openai_api_key_masked=mask_api_key(raw_key),
        openai_responses_model=_read_setting(
            db, "openai_responses_model", settings.openai_responses_model
        ),
        openai_fast_model=_read_setting(db, "openai_fast_model", settings.openai_fast_model),
        openai_transcription_provider=_read_setting(
            db, "openai_transcription_provider", settings.openai_transcription_provider
        ),
        openai_transcription_model=_read_setting(
            db, "openai_transcription_model", settings.openai_transcription_model
        ),
        openai_tts_model=_read_setting(db, "openai_tts_model", settings.openai_tts_model),
        openai_tts_voice=_read_setting(db, "openai_tts_voice", settings.openai_tts_voice),
        openai_embedding_model=_read_setting(
            db, "openai_embedding_model", settings.openai_embedding_model
        ),
        auto_generate_answers=bool(_read_setting(db, "auto_generate_answers", True)),
        auto_speak_questions=bool(_read_setting(db, "auto_speak_questions", True)),
        auto_speak_feedback=bool(_read_setting(db, "auto_speak_feedback", False)),
        require_explicit_audio_consent=bool(
            _read_setting(db, "require_explicit_audio_consent", True)
        ),
        mic_device_id=_read_setting(db, "mic_device_id", None),
        system_audio_device_id=_read_setting(db, "system_audio_device_id", None),
        window_opacity=float(_read_setting(db, "window_opacity", 1.0)),
        always_on_top=bool(_read_setting(db, "always_on_top", False)),
        compact_mode=bool(_read_setting(db, "compact_mode", False)),
        shortcuts=dict(_read_setting(db, "shortcuts", DEFAULT_APP_SETTINGS["shortcuts"][0])),
    )


@router.put("/settings", response_model=SettingsOut)
def update_settings(
    payload: SettingsUpdateRequest, db: Session = Depends(get_db)
) -> SettingsOut:
    if payload.openai_api_key is not None:
        _upsert_setting(db, "openai_api_key", payload.openai_api_key.strip(), is_secret=True)

    fields = (
        "openai_responses_model",
        "openai_fast_model",
        "openai_transcription_provider",
        "openai_transcription_model",
        "openai_tts_model",
        "openai_tts_voice",
        "openai_embedding_model",
        "auto_generate_answers",
        "auto_speak_questions",
        "auto_speak_feedback",
        "require_explicit_audio_consent",
        "mic_device_id",
        "system_audio_device_id",
        "window_opacity",
        "always_on_top",
        "compact_mode",
        "shortcuts",
    )
    for field in fields:
        val = getattr(payload, field)
        if val is not None:
            _upsert_setting(db, field, val, is_secret=False)

    db.commit()
    return get_settings(db)


@router.get("/settings/usage", response_model=UsageSummaryOut)
def get_usage_summary(db: Session = Depends(get_db)) -> UsageSummaryOut:
    rows = db.scalars(select(ModelUsage)).all()
    grouped: dict[str, dict[str, Any]] = defaultdict(
        lambda: {
            "model": "",
            "calls": 0,
            "input_tokens": 0,
            "output_tokens": 0,
            "total_tokens": 0,
            "audio_seconds": 0.0,
            "estimated_cost_usd": 0.0,
        }
    )
    tot_in = tot_out = tot_all = 0
    tot_audio = tot_cost = 0.0

    for row in rows:
        tot_in += row.input_tokens
        tot_out += row.output_tokens
        tot_all += row.total_tokens
        tot_audio += row.audio_seconds
        tot_cost += row.estimated_cost_usd
        g = grouped[row.model]
        g["model"] = row.model
        g["calls"] += 1
        g["input_tokens"] += row.input_tokens
        g["output_tokens"] += row.output_tokens
        g["total_tokens"] += row.total_tokens
        g["audio_seconds"] = round(g["audio_seconds"] + row.audio_seconds, 2)
        g["estimated_cost_usd"] = round(g["estimated_cost_usd"] + row.estimated_cost_usd, 6)

    return UsageSummaryOut(
        total_calls=len(rows),
        total_input_tokens=tot_in,
        total_output_tokens=tot_out,
        total_tokens=tot_all,
        total_audio_seconds=round(tot_audio, 2),
        total_estimated_cost_usd=round(tot_cost, 6),
        by_model=list(grouped.values()),
    )


@router.get("/settings/database/stats", response_model=DatabaseStatsOut)
def get_database_stats(db: Session = Depends(get_db)) -> DatabaseStatsOut:
    return DatabaseStatsOut(
        sessions=db.scalar(select(func.count()).select_from(InterviewSession)) or 0,
        transcripts=db.scalar(select(func.count()).select_from(Transcript)) or 0,
        questions=db.scalar(select(func.count()).select_from(Question)) or 0,
        answers=db.scalar(select(func.count()).select_from(AnswerSuggestion)) or 0,
        notes=db.scalar(select(func.count()).select_from(InterviewNote)) or 0,
        documents=db.scalar(select(func.count()).select_from(KnowledgeDocument)) or 0,
        chunks=db.scalar(select(func.count()).select_from(KnowledgeChunk)) or 0,
        project_profiles=db.scalar(select(func.count()).select_from(ProjectProfile)) or 0,
        usage_records=db.scalar(select(func.count()).select_from(ModelUsage)) or 0,
        raw_audio_files_on_disk=_count_raw_audio_files(),
    )


@router.post("/settings/database/migrate")
def run_database_migrations(db: Session = Depends(get_db)) -> dict[str, str]:
    run_migrations()
    seed_initial_data(db)
    return {"status": "ok"}


@router.delete("/privacy/purge")
def purge_local_data(
    include_profiles: bool = Query(default=False),
    include_settings: bool = Query(default=False),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """User-controlled deletion of local sessions, transcripts, documents, vectors, and usage."""
    for sid in list(services.audio_pipelines.keys()):
        services.orchestrator.cancel_session_generation(sid)
        services.close_audio_pipeline(sid)

    deleted_sessions = db.query(InterviewSession).delete()
    deleted_docs = db.query(KnowledgeDocument).delete()
    deleted_usage = db.query(ModelUsage).delete()
    deleted_profiles = 0
    if include_profiles:
        deleted_profiles = db.query(ProjectProfile).delete()
    if include_settings:
        db.query(AppSetting).delete()

    db.commit()
    services.rag_store.reset_collection()

    upload_dir = settings.local_data_dir / "knowledge_uploads"
    if upload_dir.exists():
        for file_path in upload_dir.iterdir():
            if file_path.is_file():
                file_path.unlink(missing_ok=True)

    if not include_profiles:
        seed_initial_data(db)

    return {
        "purged": True,
        "deleted_sessions": deleted_sessions,
        "deleted_documents": deleted_docs,
        "deleted_usage_records": deleted_usage,
        "deleted_profiles": deleted_profiles,
        "raw_audio_files_on_disk": _count_raw_audio_files(),
    }
