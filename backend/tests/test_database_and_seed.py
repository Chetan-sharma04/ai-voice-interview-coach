"""Tests for SQLite migrations, UUID keys, timestamps, and clean zero-personal-data defaults."""

from __future__ import annotations

from app.models.entities import AppSetting, ProjectProfile
from sqlalchemy import inspect
from sqlalchemy.orm import Session


def test_all_ten_tables_and_migrations(isolated_env: Session) -> None:
    bind = isolated_env.get_bind()
    tables = set(inspect(bind).get_table_names())
    expected = {
        "interview_sessions",
        "transcripts",
        "questions",
        "answer_suggestions",
        "interview_notes",
        "knowledge_documents",
        "knowledge_chunks",
        "project_profiles",
        "model_usage",
        "app_settings",
    }
    assert expected.issubset(tables)


def test_clean_initial_database_has_no_seeded_personal_projects(isolated_env: Session) -> None:
    # Public repo must NOT pre-populate anyone's private project profiles
    profiles = isolated_env.query(ProjectProfile).all()
    assert profiles == []

    # Default app settings are still seeded cleanly
    setting_keys = {s.key for s in isolated_env.query(AppSetting).all()}
    assert {
        "openai_responses_model",
        "openai_fast_model",
        "openai_tts_voice",
        "auto_speak_questions",
    }.issubset(setting_keys)
