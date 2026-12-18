"""FastAPI entrypoint for local-first Interview Copilot backend (127.0.0.1:8765 only)."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select

from app.api.knowledge import router as knowledge_router
from app.api.sessions import router as sessions_router
from app.api.settings import router as settings_router
from app.api.ws import router as ws_router
from app.config import settings
from app.core.logging import configure_logging
from app.database.migrations import run_migrations
from app.database.seed import seed_initial_data
from app.database.session import SessionLocal, check_database_health
from app.llm.openai_client import get_runtime_openai_api_key
from app.models.entities import KnowledgeDocument
from app.schemas.settings import HealthResponse
from app.sessions.manager import services

logger = configure_logging()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings.ensure_directories()
    run_migrations()
    db = SessionLocal()
    try:
        seed_initial_data(db)
        # Seed verified resume profile from knowledge/resume/*.md if no resume doc exists yet
        has_resume = db.scalar(
            select(KnowledgeDocument.id).where(KnowledgeDocument.doc_category == "resume").limit(1)
        )
        if not has_resume:
            resume_dir = settings.knowledge_dir / "resume"
            for md_file in sorted(resume_dir.glob("*.md")):
                await services.knowledge.ingest_local_path(
                    db=db,
                    file_path=md_file,
                    doc_category="resume",
                    title="Candidate Verified Profile",
                )
    finally:
        db.close()
    logger.info("Interview Copilot backend ready on http://%s:%s", settings.backend_host, settings.backend_port)
    yield
    for sid in list(services.audio_pipelines.keys()):
        services.close_audio_pipeline(sid)


app = FastAPI(
    title="Interview Copilot Local Backend",
    version="0.1.0",
    description="Local-first macOS desktop AI interview copilot backend on 127.0.0.1:8765.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "Accept"],
)

app.include_router(sessions_router)
app.include_router(knowledge_router)
app.include_router(settings_router)
app.include_router(ws_router)


@app.get("/api/health", response_model=HealthResponse, tags=["health"])
def health_check() -> HealthResponse:
    db = SessionLocal()
    try:
        db_ok = check_database_health(db)
        openai_ok = bool(get_runtime_openai_api_key(db))
    finally:
        db.close()

    return HealthResponse(
        status="ok" if db_ok else "degraded",
        database=db_ok,
        chroma=services.rag_store.health_check(),
        openai_configured=openai_ok,
        raw_audio_persistence=False,
        bind_host=settings.backend_host,
        bind_port=settings.backend_port,
    )
