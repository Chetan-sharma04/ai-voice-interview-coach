"""Seed default app settings cleanly without pre-populating personal project profiles."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models.entities import AppSetting

# Public releases start with an empty Project Knowledge list; users populate
# projects automatically by uploading a Resume/CV or adding them manually.
SEEDED_PROJECT_PROFILES: list[dict] = []


DEFAULT_APP_SETTINGS: dict[str, tuple[object, bool]] = {
    "openai_responses_model": (settings.openai_responses_model, False),
    "openai_fast_model": (settings.openai_fast_model, False),
    "openai_transcription_provider": (settings.openai_transcription_provider, False),
    "openai_transcription_model": (settings.openai_transcription_model, False),
    "openai_tts_model": (settings.openai_tts_model, False),
    "openai_tts_voice": (settings.openai_tts_voice, False),
    "openai_embedding_model": (settings.openai_embedding_model, False),
    "auto_generate_answers": (True, False),
    "auto_speak_questions": (True, False),
    "auto_speak_feedback": (False, False),
    "require_explicit_audio_consent": (True, False),
    "mic_device_id": (None, False),
    "system_audio_device_id": (None, False),
    "window_opacity": (1.0, False),
    "always_on_top": (False, False),
    "compact_mode": (False, False),
    "shortcuts": (
        {
            "toggle_compact": "CommandOrControl+Shift+Space",
            "toggle_always_on_top": "CommandOrControl+Shift+A",
            "toggle_pause_resume": "CommandOrControl+Shift+R",
            "toggle_visibility": "CommandOrControl+Shift+H",
        },
        False,
    ),
}


def seed_initial_data(db: Session) -> None:
    """Idempotently seed default application settings."""
    for key, (value, is_secret) in DEFAULT_APP_SETTINGS.items():
        existing_setting = db.scalar(select(AppSetting).where(AppSetting.key == key))
        if existing_setting is None:
            db.add(AppSetting(key=key, value_json=value, is_secret=is_secret))

    db.commit()
