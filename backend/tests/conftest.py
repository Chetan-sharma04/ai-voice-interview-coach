"""Shared pytest fixtures for isolated SQLite DB, ChromaDB, and FastAPI test client."""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

import pytest
from app.config import settings
from app.database.migrations import run_migrations
from app.database.seed import seed_initial_data
from app.database.session import create_app_engine, get_db
from app.main import app
from app.rag.chroma_store import ChromaKnowledgeStore
from app.sessions.manager import services
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker


@pytest.fixture()
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Generator[Session, None, None]:
    db_file = tmp_path / "test_copilot.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    local_dir = tmp_path / "local_data"
    chroma_dir = local_dir / "chroma"
    knowledge_dir = tmp_path / "knowledge"

    import app.config as config_mod
    import app.llm.openai_client as llm_mod

    monkeypatch.setattr(config_mod, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(config_mod, "BACKEND_DIR", tmp_path / "backend")
    monkeypatch.setattr(llm_mod, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(llm_mod, "BACKEND_DIR", tmp_path / "backend")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(settings, "database_url", db_url)
    monkeypatch.setattr(settings, "local_data_dir", local_dir)
    monkeypatch.setattr(settings, "chroma_persist_dir", chroma_dir)
    monkeypatch.setattr(settings, "knowledge_dir", knowledge_dir)
    monkeypatch.setattr(settings, "openai_api_key", "")
    settings.ensure_directories()

    test_engine = create_app_engine(db_url)
    run_migrations(database_url=db_url)
    TestingSession = sessionmaker(bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False)

    # Point global SessionLocal used inside WS & background tasks to test DB
    import app.api.ws as ws_mod
    import app.database.session as db_session_mod
    import app.main as main_mod
    import app.sessions.manager as mgr_mod

    monkeypatch.setattr(db_session_mod, "engine", test_engine)
    monkeypatch.setattr(db_session_mod, "SessionLocal", TestingSession)
    monkeypatch.setattr(ws_mod, "SessionLocal", TestingSession)
    monkeypatch.setattr(main_mod, "SessionLocal", TestingSession)

    # Isolated Chroma store
    test_chroma = ChromaKnowledgeStore(persist_dir=chroma_dir)
    monkeypatch.setattr(services, "rag_store", test_chroma)
    monkeypatch.setattr(services.knowledge, "store", test_chroma)
    monkeypatch.setattr(services.orchestrator, "rag_store", test_chroma)
    monkeypatch.setattr(mgr_mod, "services", services)

    db = TestingSession()
    seed_initial_data(db)

    def _override_db() -> Generator[Session, None, None]:
        s = TestingSession()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = _override_db
    try:
        yield db
    finally:
        db.close()
        app.dependency_overrides.clear()
        for sid in list(services.audio_pipelines.keys()):
            services.close_audio_pipeline(sid)
        test_engine.dispose()


@pytest.fixture()
def client(isolated_env: Session) -> Generator[TestClient, None, None]:
    with TestClient(app) as tc:
        yield tc
