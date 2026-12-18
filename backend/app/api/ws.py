"""Typed WebSocket endpoint for live audio streaming, transcripts, questions, and answers."""

from __future__ import annotations

import asyncio
import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from sqlalchemy import select

from app.config import settings
from app.database.session import SessionLocal
from app.llm.openai_client import OpenAINotConfiguredError
from app.models.entities import AppSetting, InterviewSession, Question, Transcript
from app.schemas.events import AudioErrorPayload, TranscriptEventPayload, build_ws_event
from app.sessions.manager import services

logger = logging.getLogger("interview_copilot.api.ws")
router = APIRouter()


@router.websocket("/ws/sessions/{session_id}")
async def session_websocket(websocket: WebSocket, session_id: str) -> None:
    db = SessionLocal()
    session_obj = db.get(InterviewSession, session_id)
    if not session_obj:
        await websocket.close(code=4404, reason="Session not found")
        db.close()
        return
    db.close()

    await services.ws_manager.connect(session_id, websocket)
    pipeline = services.get_audio_pipeline(session_id)

    try:
        # Send initial inactive audio status snapshots for both channels
        for src in ("microphone", "system_audio"):
            await websocket.send_json(
                build_ws_event("audio.status", session_id, pipeline.health.get_status(src))
            )

        while True:
            msg = await websocket.receive_json()
            msg_type = str(msg.get("type", ""))
            payload = msg.get("payload") or {}

            if msg_type == "session.ping":
                await websocket.send_json({"type": "pong", "session_id": session_id})
                continue

            if msg_type == "answer.cancel":
                services.orchestrator.cancel_session_generation(session_id)
                continue

            db = SessionLocal()
            try:
                session_obj = db.get(InterviewSession, session_id)
                if not session_obj:
                    break

                if msg_type == "audio.control":
                    action = payload.get("action")
                    source = payload.get("source")
                    if action == "stop":
                        utterances = pipeline.flush(source, force=True)
                        for utt in utterances:
                            await _transcribe_and_dispatch(
                                db,
                                session_obj,
                                utt,
                                auto_generate_override=payload.get("auto_generate_answer"),
                                evaluate_question_id=payload.get("evaluate_question_id"),
                            )
                        if source in ("microphone", "system_audio"):
                            pipeline.health.set_active(source, False)
                            await services.emit(
                                session_id,
                                build_ws_event(
                                    "audio.status",
                                    session_id,
                                    pipeline.health.get_status(source),
                                ),
                            )
                    elif action == "error":
                        await services.emit(
                            session_id,
                            build_ws_event(
                                "audio.error",
                                session_id,
                                AudioErrorPayload(
                                    source=payload.get("source", "pipeline"),
                                    code=str(payload.get("code", "AUDIO_ERROR")),
                                    message=str(payload.get("message", "Audio source error")),
                                    recoverable=bool(payload.get("recoverable", True)),
                                ),
                            ),
                        )
                    continue

                if msg_type == "audio.chunk":
                    if settings.require_explicit_audio_consent and not session_obj.audio_consent_granted:
                        await services.emit(
                            session_id,
                            build_ws_event(
                                "audio.error",
                                session_id,
                                AudioErrorPayload(
                                    source=payload.get("source", "pipeline"),
                                    code="CONSENT_REQUIRED",
                                    message="Explicit audio recording consent must be granted before streaming audio.",
                                    recoverable=True,
                                ),
                            ),
                        )
                        continue

                    if session_obj.status != "active":
                        continue

                    result = pipeline.ingest_chunk(
                        source=payload["source"],
                        pcm_b64=payload["pcm_b64"],
                        timestamp_ms=int(payload.get("timestamp_ms", 0)),
                        sample_rate=int(payload.get("sample_rate", 16000)),
                        channels=int(payload.get("channels", 1)),
                        sample_format=str(payload.get("sample_format", "pcm_s16le")),
                        device_name=payload.get("device_name"),
                    )
                    await services.emit(
                        session_id,
                        build_ws_event("audio.status", session_id, result.status),
                    )
                    for utt in result.utterances:
                        await _transcribe_and_dispatch(db, session_obj, utt)
                    continue

                if msg_type == "transcript.submit":
                    await services.process_transcript_and_trigger(
                        db=db,
                        session_obj=session_obj,
                        source=str(payload.get("source", "manual")),
                        speaker_label=str(payload.get("speaker_label", "interviewer")),
                        text=str(payload.get("text", "")),
                        is_final=bool(payload.get("is_final", True)),
                        start_ms=int(payload.get("start_ms", 0)),
                        end_ms=int(payload.get("end_ms", 0)),
                        provider="manual",
                        model="manual",
                        auto_generate_answer=bool(payload.get("auto_generate_answer", True)),
                    )
                    continue

                if msg_type == "question.trigger":
                    qid = payload.get("question_id")
                    if qid and db.get(Question, qid):
                        await services.launch_answer_generation(
                            question_id=qid,
                            session_id=session_id,
                            coding_language=payload.get("coding_language"),
                        )
            finally:
                db.close()

    except WebSocketDisconnect:
        pass
    except Exception as exc:
        logger.exception("WebSocket error on session %s: %s", session_id, exc)
    finally:
        await services.ws_manager.disconnect(session_id, websocket)
        # Guarantee ephemeral audio buffers are wiped when client disconnects
        pipeline.close()


async def _transcribe_and_dispatch(
    db,
    session_obj: InterviewSession,
    utt,
    auto_generate_override: bool | None = None,
    evaluate_question_id: str | None = None,
) -> None:
    try:
        stt = await services.transcription.transcribe_pcm16(
            pcm16_bytes=utt.pcm16_bytes,
            sample_rate=settings.audio_sample_rate,
            db=db,
            session_id=session_obj.id,
            is_final=utt.is_final,
        )
        if stt.text:
            # In Mock Interviewer voice flow, candidate mic answers evaluate the active question directly
            if evaluate_question_id and utt.is_final and utt.source == "microphone":
                tr = Transcript(
                    session_id=session_obj.id,
                    source=utt.source,
                    speaker_label="candidate",
                    text=stt.text.strip(),
                    is_final=True,
                    start_ms=utt.start_ms,
                    end_ms=utt.end_ms,
                    confidence=stt.confidence,
                    provider=stt.provider,
                    model=stt.model,
                )
                db.add(tr)
                db.commit()
                db.refresh(tr)
                await services.emit(
                    session_obj.id,
                    build_ws_event(
                        "transcript.final",
                        session_obj.id,
                        TranscriptEventPayload(
                            transcript_id=tr.id,
                            source="microphone",
                            speaker_label="candidate",
                            text=tr.text,
                            is_final=True,
                            start_ms=utt.start_ms,
                            end_ms=utt.end_ms,
                            confidence=stt.confidence,
                            provider=stt.provider,
                            model=stt.model,
                        ),
                    ),
                )
                target_q = db.get(Question, str(evaluate_question_id))
                if target_q and target_q.session_id == session_obj.id:
                    await services.launch_mock_evaluation(
                        db=db,
                        session_obj=session_obj,
                        question=target_q,
                        candidate_answer=tr.text,
                        source="microphone",
                        record_transcript=False,
                    )
                return

            setting_row = db.scalar(
                select(AppSetting).where(AppSetting.key == "auto_generate_answers")
            )
            auto_pref = (
                bool(setting_row.value_json)
                if setting_row and setting_row.value_json is not None
                else True
            )
            if auto_generate_override is not None:
                should_generate = bool(auto_generate_override)
            else:
                # System audio interviewer questions respect auto_generate_answers setting;
                # microphone turns only transcribe unless explicitly requested.
                should_generate = utt.is_final and utt.source == "system_audio" and auto_pref

            force_q = bool(auto_generate_override)
            await services.process_transcript_and_trigger(
                db=db,
                session_obj=session_obj,
                source=utt.source,
                speaker_label=utt.speaker_label,
                text=stt.text,
                is_final=utt.is_final,
                start_ms=utt.start_ms,
                end_ms=utt.end_ms,
                confidence=stt.confidence,
                provider=stt.provider,
                model=stt.model,
                auto_generate_answer=should_generate,
                force_question=force_q,
            )
    except OpenAINotConfiguredError as exc:
        await services.emit(
            session_obj.id,
            build_ws_event(
                "audio.error",
                session_obj.id,
                AudioErrorPayload(
                    source=utt.source,
                    code="OPENAI_NOT_CONFIGURED",
                    message=str(exc),
                    recoverable=True,
                ),
            ),
        )
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        await services.emit(
            session_obj.id,
            build_ws_event(
                "audio.error",
                session_obj.id,
                AudioErrorPayload(
                    source=utt.source,
                    code="TRANSCRIPTION_ERROR",
                    message=f"Speech transcription failed: {exc}",
                    recoverable=True,
                ),
            ),
        )
