"""Programmatic migration runner so app startup and tests stay schema-synchronized."""

from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect
from sqlalchemy.engine import Engine

from app.database.session import Base
from app.database.session import engine as default_engine
from app.models import entities  # noqa: F401


def run_migrations(target_engine: Engine | None = None, database_url: str | None = None) -> None:
    """Apply Alembic migrations when pointing at default DB, or create schema cleanly for custom engines."""
    backend_dir = Path(__file__).resolve().parents[2]
    alembic_ini = backend_dir / "alembic.ini"
    if database_url or (target_engine is None and alembic_ini.exists()):
        cfg = Config(str(alembic_ini))
        cfg.set_main_option("script_location", str(backend_dir / "alembic"))
        if database_url:
            cfg.set_main_option("sqlalchemy.url", database_url)
        command.upgrade(cfg, "head")
        return

    eng = target_engine or default_engine
    inspector = inspect(eng)
    if not inspector.get_table_names():
        Base.metadata.create_all(bind=eng)
    else:
        Base.metadata.create_all(bind=eng)
