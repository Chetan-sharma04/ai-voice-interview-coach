"""Application configuration loaded from environment and local settings."""

from __future__ import annotations

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Runtime settings for the local-first Interview Copilot backend."""

    model_config = SettingsConfigDict(
        env_file=(str(REPO_ROOT / ".env"), str(BACKEND_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    backend_host: str = Field(default="127.0.0.1")
    backend_port: int = Field(default=8765)

    # OpenAI Configuration (backend only; never exposed to renderer)
    openai_api_key: str = Field(default="")
    openai_responses_model: str = Field(default="gpt-4o")
    openai_fast_model: str = Field(default="gpt-4o-mini")
    openai_transcription_provider: str = Field(default="openai")
    openai_transcription_model: str = Field(default="gpt-4o-mini-transcribe")
    openai_tts_model: str = Field(default="gpt-4o-mini-tts")
    openai_tts_voice: str = Field(default="coral")
    openai_embedding_model: str = Field(default="text-embedding-3-small")
    openai_timeout_seconds: float = Field(default=45.0)
    openai_max_retries: int = Field(default=2)

    # Storage Paths
    local_data_dir: Path = Field(default=REPO_ROOT / "local_data")
    knowledge_dir: Path = Field(default=REPO_ROOT / "knowledge")
    chroma_persist_dir: Path = Field(default=REPO_ROOT / "local_data" / "chroma")
    database_url: str = Field(
        default=f"sqlite:///{(REPO_ROOT / 'local_data' / 'interview_copilot.db').as_posix()}"
    )

    # Audio processing limits (strict in-memory; zero raw audio persistence)
    audio_sample_rate: int = Field(default=16000)
    audio_channels: int = Field(default=1)
    audio_max_buffer_seconds: int = Field(default=8)
    audio_echo_similarity_threshold: float = Field(default=0.72)

    # Security & Privacy
    allowed_origins: str = Field(
        default="http://localhost:5173,http://127.0.0.1:5173,app://interview-copilot,null"
    )
    require_explicit_audio_consent: bool = Field(default=True)

    def ensure_directories(self) -> None:
        """Create required local non-audio storage directories."""
        self.local_data_dir.mkdir(parents=True, exist_ok=True)
        self.chroma_persist_dir.mkdir(parents=True, exist_ok=True)
        (self.local_data_dir / "knowledge_uploads").mkdir(parents=True, exist_ok=True)
        self.knowledge_dir.mkdir(parents=True, exist_ok=True)
        for sub in ("resume", "projects", "job_descriptions"):
            (self.knowledge_dir / sub).mkdir(parents=True, exist_ok=True)

    @property
    def cors_origins(self) -> list[str]:
        """Parse comma-separated local CORS origins."""
        origins = [item.strip() for item in self.allowed_origins.split(",") if item.strip()]
        # Enforce strict local-only origins
        safe: list[str] = []
        for origin in origins:
            if (
                origin.startswith("http://127.0.0.1")
                or origin.startswith("http://localhost")
                or origin.startswith("app://")
                or origin == "null"
            ):
                safe.append(origin)
        return safe


settings = Settings()
settings.ensure_directories()
