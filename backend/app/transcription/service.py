"""Streaming Speech-to-Text integration using OpenAI audio transcription API."""

from __future__ import annotations

import io
import time
import wave
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.config import settings
from app.llm.openai_client import (
    OpenAINotConfiguredError,
    OpenAIResponsesClient,
    get_setting_str,
    record_model_usage,
)
from app.llm.pricing import estimate_audio_cost_usd


@dataclass
class TranscriptionResult:
    text: str
    provider: str
    model: str
    audio_seconds: float
    confidence: float | None = None


def pcm16_to_wav_bytes_in_memory(pcm16_bytes: bytes, sample_rate: int = 16000) -> io.BytesIO:
    """Wrap ephemeral PCM16 audio in an in-memory WAV container (never written to disk)."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm16_bytes)
    buf.seek(0)
    buf.name = "ephemeral_utterance.wav"
    return buf


class TranscriptionService:
    """Configurable speech-to-text service operating strictly on transient memory buffers."""

    def __init__(self, openai_client: OpenAIResponsesClient | None = None) -> None:
        self.openai_client = openai_client or OpenAIResponsesClient()

    async def transcribe_pcm16(
        self,
        *,
        pcm16_bytes: bytes,
        sample_rate: int = 16000,
        db: Session | None = None,
        session_id: str | None = None,
        is_final: bool = True,
        language: str = "en",
    ) -> TranscriptionResult:
        if not pcm16_bytes:
            return TranscriptionResult(
                text="",
                provider=settings.openai_transcription_provider,
                model=settings.openai_transcription_model,
                audio_seconds=0.0,
            )

        provider = get_setting_str(
            db, "openai_transcription_provider", settings.openai_transcription_provider
        )
        model = get_setting_str(
            db, "openai_transcription_model", settings.openai_transcription_model
        )
        audio_seconds = round(len(pcm16_bytes) / (sample_rate * 2), 3)

        if provider != "openai":
            raise ValueError(
                f"Unsupported transcription provider '{provider}'. Configure 'openai' in Settings."
            )

        client = self.openai_client.build_client(db)
        wav_io = pcm16_to_wav_bytes_in_memory(pcm16_bytes, sample_rate=sample_rate)
        t0 = time.monotonic()
        try:
            resp = await client.audio.transcriptions.create(
                model=model,
                file=wav_io,
                language=language,
            )
            text = (getattr(resp, "text", "") or "").strip()
            # Guard against known silence hallucinations on quiet/short clips
            if text.lower() in {"you", "you.", "thank you.", "thank you", "thanks for watching.", "bye.", "..."}:
                text = ""
            latency_ms = int((time.monotonic() - t0) * 1000)
            if db is not None and is_final:
                record_model_usage(
                    db,
                    operation="transcription",
                    provider=provider,
                    model=model,
                    session_id=session_id,
                    audio_seconds=audio_seconds,
                    estimated_cost_usd=estimate_audio_cost_usd(model, audio_seconds),
                    latency_ms=latency_ms,
                    status="ok",
                )
            return TranscriptionResult(
                text=text,
                provider=provider,
                model=model,
                audio_seconds=audio_seconds,
                confidence=0.92 if text else None,
            )
        except OpenAINotConfiguredError:
            raise
        finally:
            # Immediately zero & close ephemeral memory buffer
            wav_io.seek(0)
            wav_io.truncate(0)
            wav_io.close()
