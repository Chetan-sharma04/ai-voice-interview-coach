"""Tests for SQLite migrations, UUID keys, timestamps, and 6 seeded project profiles."""

from __future__ import annotations

import uuid

from app.models.entities import ProjectProfile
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


def test_seeded_six_project_profiles_grounded_and_separated(isolated_env: Session) -> None:
    profiles = isolated_env.query(ProjectProfile).all()
    names = {p.name for p in profiles}
    assert names == {
        "Sherlook AI",
        "BeetleBot",
        "Lastenheft Assistant",
        "FleetPulse Nexus",
        "AVA Chatbot",
        "Vehicle Health Maintenance",
    }
    for prof in profiles:
        # UUID validation
        parsed_uuid = uuid.UUID(prof.id)
        assert str(parsed_uuid) == prof.id
        assert prof.created_at is not None
        assert len(prof.implemented_architecture_json) > 0
        assert len(prof.proposed_architecture_json) > 0
        assert prof.source_accuracy_notes
