"""OpenAI Responses API and Embeddings client (backend only, never Assistants API)."""

from __future__ import annotations

import asyncio
import logging
import os
import time
from collections.abc import AsyncGenerator
from dataclasses import dataclass
from typing import Any, cast

from dotenv import dotenv_values
from openai import APIConnectionError, APIStatusError, APITimeoutError, AsyncOpenAI, RateLimitError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import BACKEND_DIR, REPO_ROOT, settings
from app.llm.pricing import estimate_text_cost_usd, estimate_tts_cost_usd
from app.models.entities import AppSetting, ModelUsage

logger = logging.getLogger("interview_copilot.llm")


class OpenAINotConfiguredError(RuntimeError):
    """Raised when an OpenAI API key is not configured in backend settings."""


class GenerationCancelledError(asyncio.CancelledError):
    """Raised when an in-flight OpenAI stream is explicitly cancelled."""


@dataclass
class StreamChunk:
    delta: str = ""
    done: bool = False
    full_text: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    latency_ms: int = 0


def get_runtime_openai_api_key(db: Session | None = None) -> str:
    """Resolve OpenAI API key strictly on the backend (DB -> settings -> .env files -> env)."""
    if db is not None:
        row = db.scalar(select(AppSetting).where(AppSetting.key == "openai_api_key"))
        if row and isinstance(row.value_json, str) and row.value_json.strip():
            return row.value_json.strip()

    if settings.openai_api_key.strip():
        return settings.openai_api_key.strip()

    for env_path in (BACKEND_DIR / ".env", REPO_ROOT / ".env"):
        if env_path.exists():
            val = dotenv_values(env_path).get("OPENAI_API_KEY")
            if isinstance(val, str) and val.strip():
                return val.strip()

    return os.environ.get("OPENAI_API_KEY", "").strip()


def get_setting_str(db: Session | None, key: str, default: str) -> str:
    if db is not None:
        row = db.scalar(select(AppSetting).where(AppSetting.key == key))
        if row and isinstance(row.value_json, str) and row.value_json.strip():
            return row.value_json.strip()
    return default


def record_model_usage(
    db: Session,
    *,
    operation: str,
    model: str,
    provider: str = "openai",
    session_id: str | None = None,
    question_id: str | None = None,
    input_tokens: int = 0,
    output_tokens: int = 0,
    total_tokens: int = 0,
    audio_seconds: float = 0.0,
    estimated_cost_usd: float | None = None,
    latency_ms: int = 0,
    status: str = "ok",
) -> ModelUsage:
    cost = (
        estimated_cost_usd
        if estimated_cost_usd is not None
        else estimate_text_cost_usd(model, input_tokens, output_tokens)
    )
    usage = ModelUsage(
        session_id=session_id,
        question_id=question_id,
        operation=operation,
        provider=provider,
        model=model,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        total_tokens=total_tokens or (input_tokens + output_tokens),
        audio_seconds=audio_seconds,
        estimated_cost_usd=cost,
        latency_ms=latency_ms,
        status=status,
    )
    db.add(usage)
    db.commit()
    return usage


class OpenAIResponsesClient:
    """Wrapper around OpenAI Responses API & Embeddings API with retries, timeouts, and cancellation."""

    def __init__(self, api_key: str | None = None) -> None:
        self._explicit_key = api_key

    def build_client(self, db: Session | None = None) -> AsyncOpenAI:
        key = (self._explicit_key or get_runtime_openai_api_key(db)).strip()
        if not key:
            raise OpenAINotConfiguredError(
                "OpenAI API key is not configured. Add it in Settings or backend/.env."
            )
        return AsyncOpenAI(
            api_key=key,
            timeout=settings.openai_timeout_seconds,
            max_retries=0,  # handled explicitly with jittered backoff below
        )

    async def stream_response(
        self,
        *,
        db: Session | None,
        instructions: str,
        input_text: str | list[dict[str, Any]],
        model: str | None = None,
        temperature: float = 0.3,
        max_output_tokens: int = 1600,
        cancel_event: asyncio.Event | None = None,
    ) -> AsyncGenerator[StreamChunk, None]:
        """Stream tokens from OpenAI Responses API with retry and cancellation support."""
        client = self.build_client(db)
        resolved_model = model or get_setting_str(
            db, "openai_responses_model", settings.openai_responses_model
        )
        t0 = time.monotonic()
        attempts = max(1, settings.openai_max_retries + 1)

        last_err: Exception | None = None
        for attempt in range(attempts):
            if cancel_event and cancel_event.is_set():
                raise GenerationCancelledError("Answer generation cancelled by user")

            accumulated: list[str] = []
            input_tokens = 0
            output_tokens = 0
            total_tokens = 0

            try:
                payload_input: Any = cast(Any, input_text)
                stream: Any = await client.responses.create(
                    model=resolved_model,
                    instructions=instructions,
                    input=payload_input,
                    stream=True,
                    temperature=temperature,
                    max_output_tokens=max_output_tokens,
                    store=False,
                )
                async for event in stream:
                    if cancel_event and cancel_event.is_set():
                        await stream.close()
                        raise GenerationCancelledError("Answer generation cancelled by user")

                    ev_type = getattr(event, "type", "")
                    if ev_type == "response.output_text.delta":
                        delta = getattr(event, "delta", "")
                        if delta:
                            accumulated.append(delta)
                            yield StreamChunk(delta=delta, done=False)
                    elif ev_type == "response.completed":
                        resp = getattr(event, "response", None)
                        usage = getattr(resp, "usage", None) if resp else None
                        if usage:
                            input_tokens = int(getattr(usage, "input_tokens", 0) or 0)
                            output_tokens = int(getattr(usage, "output_tokens", 0) or 0)
                            total_tokens = int(
                                getattr(usage, "total_tokens", input_tokens + output_tokens) or 0
                            )
                latency_ms = int((time.monotonic() - t0) * 1000)
                yield StreamChunk(
                    delta="",
                    done=True,
                    full_text="".join(accumulated),
                    input_tokens=input_tokens,
                    output_tokens=output_tokens,
                    total_tokens=total_tokens or (input_tokens + output_tokens),
                    latency_ms=latency_ms,
                )
                return
            except GenerationCancelledError:
                raise
            except (RateLimitError, APITimeoutError, APIConnectionError) as exc:
                last_err = exc
                if attempt + 1 < attempts and not accumulated:
                    await asyncio.sleep(0.8 * (2**attempt))
                    continue
                raise
            except APIStatusError as exc:
                last_err = exc
                if exc.status_code >= 500 and attempt + 1 < attempts and not accumulated:
                    await asyncio.sleep(0.8 * (2**attempt))
                    continue
                raise

        if last_err:
            raise last_err

    async def create_response(
        self,
        *,
        db: Session | None,
        instructions: str,
        input_text: str,
        model: str | None = None,
        temperature: float = 0.2,
        max_output_tokens: int = 1200,
    ) -> tuple[str, dict[str, Any]]:
        """Non-streaming OpenAI Responses API call with retry and usage metadata."""
        client = self.build_client(db)
        resolved_model = model or get_setting_str(
            db, "openai_fast_model", settings.openai_fast_model
        )
        t0 = time.monotonic()
        attempts = max(1, settings.openai_max_retries + 1)
        for attempt in range(attempts):
            try:
                resp = await client.responses.create(
                    model=resolved_model,
                    instructions=instructions,
                    input=input_text,
                    stream=False,
                    temperature=temperature,
                    max_output_tokens=max_output_tokens,
                    store=False,
                )
                text = getattr(resp, "output_text", "") or ""
                usage = getattr(resp, "usage", None)
                in_tok = int(getattr(usage, "input_tokens", 0) or 0) if usage else 0
                out_tok = int(getattr(usage, "output_tokens", 0) or 0) if usage else 0
                tot_tok = int(getattr(usage, "total_tokens", in_tok + out_tok) or 0) if usage else 0
                latency_ms = int((time.monotonic() - t0) * 1000)
                return text, {
                    "model": resolved_model,
                    "input_tokens": in_tok,
                    "output_tokens": out_tok,
                    "total_tokens": tot_tok,
                    "latency_ms": latency_ms,
                }
            except (RateLimitError, APITimeoutError, APIConnectionError):
                if attempt + 1 < attempts:
                    await asyncio.sleep(0.7 * (2**attempt))
                    continue
                raise
            except APIStatusError as exc:
                if exc.status_code >= 500 and attempt + 1 < attempts:
                    await asyncio.sleep(0.7 * (2**attempt))
                    continue
                raise
        raise RuntimeError("Unreachable OpenAI response retry state")

    async def create_embeddings(
        self,
        texts: list[str],
        *,
        db: Session | None = None,
        model: str | None = None,
    ) -> tuple[list[list[float]], dict[str, Any]]:
        """Generate OpenAI embeddings for chunks or search queries."""
        if not texts:
            return [], {"model": model or settings.openai_embedding_model, "total_tokens": 0}
        client = self.build_client(db)
        resolved_model = model or get_setting_str(
            db, "openai_embedding_model", settings.openai_embedding_model
        )
        t0 = time.monotonic()
        attempts = max(1, settings.openai_max_retries + 1)
        for attempt in range(attempts):
            try:
                resp = await client.embeddings.create(model=resolved_model, input=texts)
                vectors = [item.embedding for item in resp.data]
                usage = getattr(resp, "usage", None)
                total_tokens = int(getattr(usage, "total_tokens", 0) or 0) if usage else 0
                prompt_tokens = int(getattr(usage, "prompt_tokens", total_tokens) or 0) if usage else 0
                return vectors, {
                    "model": resolved_model,
                    "input_tokens": prompt_tokens,
                    "total_tokens": total_tokens,
                    "latency_ms": int((time.monotonic() - t0) * 1000),
                }
            except (RateLimitError, APITimeoutError, APIConnectionError):
                if attempt + 1 < attempts:
                    await asyncio.sleep(0.7 * (2**attempt))
                    continue
                raise
        raise RuntimeError("Unreachable embedding retry state")

    async def synthesize_speech(
        self,
        *,
        text: str,
        db: Session | None = None,
        model: str | None = None,
        voice: str | None = None,
        instructions: str | None = None,
    ) -> tuple[bytes, dict[str, Any]]:
        """Synthesize natural AI interviewer speech purely in memory (MP3 bytes; zero disk write)."""
        clean_text = text.strip()[:4000]
        if not clean_text:
            raise ValueError("Cannot synthesize empty text.")
        client = self.build_client(db)
        resolved_model = model or get_setting_str(
            db, "openai_tts_model", settings.openai_tts_model
        )
        resolved_voice = voice or get_setting_str(
            db, "openai_tts_voice", settings.openai_tts_voice
        )
        voice_instructions = instructions or (
            "Speak like a warm, articulate, confident Principal AI Architect technical interviewer. "
            "Keep natural conversational pacing with brief pauses between clauses."
        )

        t0 = time.monotonic()
        attempts = max(1, settings.openai_max_retries + 1)
        for attempt in range(attempts):
            try:
                req_kwargs: dict[str, Any] = {
                    "model": resolved_model,
                    "voice": resolved_voice,
                    "input": clean_text,
                    "response_format": "mp3",
                }
                if resolved_model.startswith("gpt-4o"):
                    req_kwargs["instructions"] = voice_instructions
                resp = await client.audio.speech.create(**req_kwargs)
                raw = getattr(resp, "content", None)
                if raw is None and hasattr(resp, "aread"):
                    raw = await resp.aread()
                elif raw is None and hasattr(resp, "read"):
                    raw = resp.read()
                audio_bytes = bytes(raw or b"")
                latency_ms = int((time.monotonic() - t0) * 1000)
                return audio_bytes, {
                    "model": resolved_model,
                    "voice": resolved_voice,
                    "char_count": len(clean_text),
                    "estimated_cost_usd": estimate_tts_cost_usd(resolved_model, len(clean_text)),
                    "latency_ms": latency_ms,
                }
            except (RateLimitError, APITimeoutError, APIConnectionError):
                if attempt + 1 < attempts:
                    await asyncio.sleep(0.7 * (2**attempt))
                    continue
                raise
            except APIStatusError as exc:
                if exc.status_code >= 500 and attempt + 1 < attempts:
                    await asyncio.sleep(0.7 * (2**attempt))
                    continue
                raise
        raise RuntimeError("Unreachable speech synthesis retry state")
