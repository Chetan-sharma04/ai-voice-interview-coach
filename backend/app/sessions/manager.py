"""Session lifecycle helpers, WebSocket connection registry, and shared service container."""

from __future__ import annotations

import asyncio
import base64
import logging
from datetime import UTC, datetime
from typing import Any

from fastapi import WebSocket
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.graph import InterviewCopilotOrchestrator
from app.analytics.service import AnalyticsService
from app.audio.pipeline import SessionAudioPipeline
from app.intelligence.detector import QuestionIntelligenceService
from app.knowledge.service import KnowledgeService
from app.llm.openai_client import record_model_usage
from app.models.entities import InterviewSession, Question, Transcript
from app.rag.chroma_store import ChromaKnowledgeStore
from app.schemas.events import (
    QuestionClassifiedPayload,
    QuestionDetectedPayload,
    SessionStatePayload,
    TranscriptEventPayload,
    build_ws_event,
)
from app.transcription.service import TranscriptionService

logger = logging.getLogger("interview_copilot.ws")


class ConnectionManager:
    """Tracks active WebSocket clients per interview session."""

    def __init__(self) -> None:
        self._connections: dict[str, set[WebSocket]] = {}
        self._lock = asyncio.Lock()

    async def connect(self, session_id: str, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._lock:
            self._connections.setdefault(session_id, set()).add(websocket)

    async def disconnect(self, session_id: str, websocket: WebSocket) -> None:
        async with self._lock:
            clients = self._connections.get(session_id)
            if clients:
                clients.discard(websocket)
                if not clients:
                    self._connections.pop(session_id, None)

    async def broadcast(self, session_id: str, event: dict[str, Any]) -> None:
        async with self._lock:
            targets = list(self._connections.get(session_id, set()))
        dead: list[WebSocket] = []
        for ws in targets:
            try:
                await ws.send_json(event)
            except Exception:
                dead.append(ws)
        if dead:
            async with self._lock:
                clients = self._connections.get(session_id)
                if clients:
                    for ws in dead:
                        clients.discard(ws)


class RuntimeServices:
    """Singleton container holding shared pipeline, RAG, transcription, and agent orchestrator."""

    def __init__(self) -> None:
        self.ws_manager = ConnectionManager()
        self.rag_store = ChromaKnowledgeStore()
        self.knowledge = KnowledgeService(store=self.rag_store)
        self.transcription = TranscriptionService()
        self.question_intel = QuestionIntelligenceService()
        self.orchestrator = InterviewCopilotOrchestrator(rag_store=self.rag_store)
        self.analytics = AnalyticsService()
        self.audio_pipelines: dict[str, SessionAudioPipeline] = {}
        self.active_tasks: dict[str, asyncio.Task[Any]] = {}

    def get_audio_pipeline(self, session_id: str) -> SessionAudioPipeline:
        if session_id not in self.audio_pipelines:
            self.audio_pipelines[session_id] = SessionAudioPipeline()
        return self.audio_pipelines[session_id]

    def close_audio_pipeline(self, session_id: str) -> None:
        pipe = self.audio_pipelines.pop(session_id, None)
        if pipe:
            pipe.close()

    def pause_session(self, db: Session, session_obj: InterviewSession) -> InterviewSession:
        now = datetime.now(UTC)
        if session_obj.status == "active":
            ref = session_obj.paused_at or session_obj.started_at
            if ref.tzinfo is None:
                ref = ref.replace(tzinfo=UTC)
            delta = max(0, int((now - ref).total_seconds()))
            session_obj.total_active_seconds += delta
            session_obj.paused_at = now
            session_obj.status = "paused"
            db.commit()
            db.refresh(session_obj)
        return session_obj

    def resume_session(self, db: Session, session_obj: InterviewSession) -> InterviewSession:
        if session_obj.status in ("paused", "stopped"):
            session_obj.paused_at = datetime.now(UTC)
            session_obj.ended_at = None
            session_obj.status = "active"
            db.commit()
            db.refresh(session_obj)
        return session_obj

    def stop_session(self, db: Session, session_obj: InterviewSession) -> InterviewSession:
        now = datetime.now(UTC)
        if session_obj.status == "active":
            ref = session_obj.paused_at or session_obj.started_at
            if ref.tzinfo is None:
                ref = ref.replace(tzinfo=UTC)
            session_obj.total_active_seconds += max(0, int((now - ref).total_seconds()))
        session_obj.status = "stopped"
        session_obj.ended_at = now
        db.commit()
        db.refresh(session_obj)
        self.orchestrator.cancel_session_generation(session_obj.id)
        self.close_audio_pipeline(session_obj.id)
        return session_obj

    async def emit(self, session_id: str, event: dict[str, Any]) -> None:
        await self.ws_manager.broadcast(session_id, event)

    async def emit_session_state(self, session_obj: InterviewSession, event_type: str) -> None:
        await self.emit(
            session_obj.id,
            build_ws_event(
                event_type,
                session_obj.id,
                SessionStatePayload(
                    status=session_obj.status,  # type: ignore[arg-type]
                    total_active_seconds=session_obj.total_active_seconds,
                ),
            ),
        )

    async def process_transcript_and_trigger(
        self,
        *,
        db: Session,
        session_obj: InterviewSession,
        source: str,
        speaker_label: str,
        text: str,
        is_final: bool,
        start_ms: int = 0,
        end_ms: int = 0,
        confidence: float | None = None,
        provider: str = "openai",
        model: str = "gpt-4o-mini-transcribe",
        auto_generate_answer: bool = True,
        force_question: bool = False,
        category_override: str | None = None,
        parent_question_id: str | None = None,
        coding_language: str | None = None,
    ) -> tuple[Transcript | None, Question | None]:
        cleaned = text.strip()
        if not cleaned:
            return None, None

        if not is_final:
            await self.emit(
                session_obj.id,
                build_ws_event(
                    "transcript.partial",
                    session_obj.id,
                    TranscriptEventPayload(
                        transcript_id="partial",
                        source=source,  # type: ignore[arg-type]
                        speaker_label=speaker_label,
                        text=cleaned,
                        is_final=False,
                        start_ms=start_ms,
                        end_ms=end_ms,
                        confidence=confidence,
                        provider=provider,
                        model=model,
                    ),
                ),
            )
            return None, None

        transcript = Transcript(
            session_id=session_obj.id,
            source=source,
            speaker_label=speaker_label,
            text=cleaned,
            is_final=True,
            start_ms=start_ms,
            end_ms=end_ms,
            confidence=confidence,
            provider=provider,
            model=model,
        )
        db.add(transcript)
        db.commit()
        db.refresh(transcript)

        await self.emit(
            session_obj.id,
            build_ws_event(
                "transcript.final",
                session_obj.id,
                TranscriptEventPayload(
                    transcript_id=transcript.id,
                    source=source,  # type: ignore[arg-type]
                    speaker_label=speaker_label,
                    text=cleaned,
                    is_final=True,
                    start_ms=start_ms,
                    end_ms=end_ms,
                    confidence=confidence,
                    provider=provider,
                    model=model,
                ),
            ),
        )

        # Question Intelligence
        detected = self.question_intel.analyze_utterance(
            db=db,
            session_id=session_obj.id,
            text=cleaned,
            speaker_label=speaker_label,
            force_question=force_question,
            category_override=category_override,
            explicit_parent_id=parent_question_id,
        )
        if not detected.detected or detected.is_duplicate:
            return transcript, None

        q = Question(
            session_id=session_obj.id,
            transcript_id=transcript.id,
            question_text=detected.question_text,
            normalized_hash=detected.normalized_hash,
            category=detected.category,
            subcategory=detected.subcategory,
            is_follow_up=detected.is_follow_up,
            parent_question_id=detected.parent_question_id,
            context_summary=detected.context_summary,
            confidence=detected.confidence,
            status="classified",
        )
        db.add(q)
        db.commit()
        db.refresh(q)

        await self.emit(
            session_obj.id,
            build_ws_event(
                "question.detected",
                session_obj.id,
                QuestionDetectedPayload(
                    question_id=q.id,
                    transcript_id=transcript.id,
                    question_text=q.question_text,
                    is_follow_up=q.is_follow_up,
                    parent_question_id=q.parent_question_id,
                    context_summary=q.context_summary,
                ),
            ),
        )
        await self.emit(
            session_obj.id,
            build_ws_event(
                "question.classified",
                session_obj.id,
                QuestionClassifiedPayload(
                    question_id=q.id,
                    question_text=q.question_text,
                    category=q.category,  # type: ignore[arg-type]
                    subcategory=q.subcategory,
                    engine=detected.engine,  # type: ignore[arg-type]
                    confidence=q.confidence,
                    is_follow_up=q.is_follow_up,
                ),
            ),
        )

        if auto_generate_answer:
            await self.launch_answer_generation(
                question_id=q.id,
                session_id=session_obj.id,
                coding_language=coding_language,
            )

        return transcript, q

    async def launch_answer_generation(
        self,
        *,
        question_id: str,
        session_id: str,
        coding_language: str | None = None,
    ) -> None:
        from app.database.session import SessionLocal

        prev_task = self.active_tasks.get(session_id)
        if prev_task and not prev_task.done():
            self.orchestrator.cancel_session_generation(session_id)

        async def _runner() -> None:
            db = SessionLocal()
            try:
                q = db.get(Question, question_id)
                if not q:
                    return
                await self.orchestrator.generate_answer_stream(
                    db=db,
                    question=q,
                    emit_event=lambda ev: self.emit(session_id, ev),
                    coding_language=coding_language,
                )
            finally:
                db.close()

        task = asyncio.create_task(_runner())
        self.active_tasks[session_id] = task

    async def launch_vision_answer(
        self,
        *,
        db: Session,
        session_obj: InterviewSession,
        image_b64: str,
        prompt_hint: str = "",
    ) -> Question:
        from app.database.session import SessionLocal
        from app.intelligence.detector import question_hash

        q_text = prompt_hint.strip() or "Screen Capture Question"
        q = Question(
            session_id=session_obj.id,
            question_text=q_text,
            normalized_hash=question_hash(f"{q_text}:{len(image_b64)}"),
            category="coding",
            subcategory="screen_capture",
            is_follow_up=False,
            confidence=0.9,
            status="classified",
        )
        db.add(q)
        db.commit()
        db.refresh(q)

        await self.emit(
            session_obj.id,
            build_ws_event(
                "question.detected",
                session_obj.id,
                QuestionDetectedPayload(
                    question_id=q.id,
                    question_text=q.question_text,
                    is_follow_up=False,
                ),
            ),
        )
        await self.emit(
            session_obj.id,
            build_ws_event(
                "question.classified",
                session_obj.id,
                QuestionClassifiedPayload(
                    question_id=q.id,
                    question_text=q.question_text,
                    category="coding",
                    subcategory="screen_capture",
                    engine="coding",
                    confidence=0.9,
                    is_follow_up=False,
                ),
            ),
        )

        prev_task = self.active_tasks.get(session_obj.id)
        if prev_task and not prev_task.done():
            self.orchestrator.cancel_session_generation(session_obj.id)

        async def _vision_runner() -> None:
            vdb = SessionLocal()
            try:
                vq = vdb.get(Question, q.id)
                if not vq:
                    return
                await self.orchestrator.generate_vision_answer_stream(
                    db=vdb,
                    question=vq,
                    image_b64=image_b64,
                    prompt_hint=prompt_hint,
                    emit_event=lambda ev: self.emit(session_obj.id, ev),
                )
            finally:
                vdb.close()

        task = asyncio.create_task(_vision_runner())
        self.active_tasks[session_obj.id] = task
        return q

    async def _speak_question_safely(
        self, *, db: Session, session_id: str, q: Question, voice: str | None = None
    ) -> tuple[str | None, str | None, str | None]:
        try:
            audio_bytes, meta = await self.orchestrator.openai_client.synthesize_speech(
                text=q.question_text,
                db=db,
                voice=voice,
            )
            audio_b64 = base64.b64encode(audio_bytes).decode("ascii")
            used_voice = str(meta.get("voice") or voice or "coral")
            record_model_usage(
                db,
                operation="tts_question",
                model=str(meta.get("model", "gpt-4o-mini-tts")),
                session_id=session_id,
                question_id=q.id,
                audio_seconds=round(max(1.0, len(q.question_text) / 14.0), 2),
                estimated_cost_usd=float(meta.get("estimated_cost_usd", 0.0)),
                latency_ms=int(meta.get("latency_ms", 0)),
                status="ok",
            )
            return audio_b64, used_voice, None
        except Exception as exc:
            return None, voice, str(exc)

    async def prepare_and_start_mock_interview(
        self,
        *,
        db: Session,
        session_obj: InterviewSession,
        count: int = 6,
        difficulty: str = "default",
        job_description_text: str | None = None,
        speak_first: bool = True,
        voice: str | None = None,
    ) -> dict[str, Any]:
        """Ingest optional inline JD, prepare dossier-driven questions, and speak Q1."""
        jd_clean = (job_description_text or "").strip()
        if jd_clean:
            title = f"{session_obj.company or ''} {session_obj.role_title or 'Target'} Job Description".strip()
            await self.knowledge.ingest_uploaded_file(
                db=db,
                filename=f"session-{session_obj.id[:8]}-jd.md",
                raw_bytes=jd_clean.encode("utf-8"),
                doc_category="job_description",
                title=title,
            )

        questions, prep_brief = await self.orchestrator.prepare_interview_plan(
            db=db,
            session_obj=session_obj,
            count=count,
            difficulty=difficulty,
            extra_jd_text=jd_clean or None,
        )
        active_q = questions[0] if questions else None
        if active_q:
            engine = "answer" if active_q.category == "technical" else active_q.category
            await self.emit(
                session_obj.id,
                build_ws_event(
                    "question.detected",
                    session_obj.id,
                    QuestionDetectedPayload(
                        question_id=active_q.id,
                        question_text=active_q.question_text,
                        is_follow_up=active_q.is_follow_up,
                        parent_question_id=active_q.parent_question_id,
                        context_summary=active_q.context_summary,
                    ),
                ),
            )
            await self.emit(
                session_obj.id,
                build_ws_event(
                    "question.classified",
                    session_obj.id,
                    QuestionClassifiedPayload(
                        question_id=active_q.id,
                        question_text=active_q.question_text,
                        category=active_q.category,  # type: ignore[arg-type]
                        subcategory=active_q.subcategory,
                        difficulty=active_q.difficulty,  # type: ignore[arg-type]
                        engine=engine,  # type: ignore[arg-type]
                        confidence=active_q.confidence,
                        is_follow_up=active_q.is_follow_up,
                    ),
                ),
            )

        audio_b64: str | None = None
        used_voice = voice
        tts_error: str | None = None
        if active_q and speak_first:
            audio_b64, used_voice, tts_error = await self._speak_question_safely(
                db=db, session_id=session_obj.id, q=active_q, voice=voice
            )

        return {
            "questions": questions,
            "prep_brief": prep_brief,
            "active_question": active_q,
            "audio_b64": audio_b64,
            "mime_type": "audio/mpeg",
            "voice": used_voice,
            "tts_error": tts_error,
        }

    async def create_and_emit_mock_question(
        self,
        *,
        db: Session,
        session_obj: InterviewSession,
        focus: str = "auto",
        difficulty: str = "default",
        parent_question_id: str | None = None,
        question_id: str | None = None,
        regenerate: bool = False,
        speak: bool = True,
        voice: str | None = None,
    ) -> dict[str, Any]:
        """Advance prepared dossier question or synthesize a fresh grounded question, then speak."""
        q: Question | None = None
        note = ""
        if question_id:
            candidate_q = db.get(Question, question_id)
            if candidate_q and candidate_q.session_id == session_obj.id:
                q = candidate_q
                if q.status == "prepared":
                    q.status = "classified"
                    db.commit()
                    db.refresh(q)
                note = q.context_summary or ""
        elif not parent_question_id and not regenerate:
            # Advance to next prepared question matching requested focus & difficulty
            prepared_list = list(
                db.scalars(
                    select(Question)
                    .where(Question.session_id == session_obj.id, Question.status == "prepared")
                    .order_by(Question.created_at.asc())
                ).all()
            )
            if prepared_list:
                pool = prepared_list
                if focus and focus != "auto":
                    pool = [pq for pq in pool if pq.category == focus]
                if difficulty and difficulty != "default":
                    pool = [pq for pq in pool if pq.difficulty == difficulty]
                q = pool[0] if pool else None
                if q is not None:
                    q.status = "classified"
                    db.commit()
                    db.refresh(q)
                    note = q.context_summary or ""

        if q is None:
            q, note = await self.orchestrator.generate_mock_question(
                db=db,
                session_obj=session_obj,
                focus=focus,
                difficulty=difficulty,
                parent_question_id=parent_question_id,
            )

        engine = "answer" if q.category == "technical" else q.category
        await self.emit(
            session_obj.id,
            build_ws_event(
                "question.detected",
                session_obj.id,
                QuestionDetectedPayload(
                    question_id=q.id,
                    question_text=q.question_text,
                    is_follow_up=q.is_follow_up,
                    parent_question_id=q.parent_question_id,
                    context_summary=q.context_summary,
                ),
            ),
        )
        await self.emit(
            session_obj.id,
            build_ws_event(
                "question.classified",
                session_obj.id,
                QuestionClassifiedPayload(
                    question_id=q.id,
                    question_text=q.question_text,
                    category=q.category,  # type: ignore[arg-type]
                    subcategory=q.subcategory,
                    difficulty=q.difficulty,  # type: ignore[arg-type]
                    engine=engine,  # type: ignore[arg-type]
                    confidence=q.confidence,
                    is_follow_up=q.is_follow_up,
                ),
            ),
        )

        audio_b64: str | None = None
        used_voice = voice
        tts_error: str | None = None
        if speak:
            audio_b64, used_voice, tts_error = await self._speak_question_safely(
                db=db, session_id=session_obj.id, q=q, voice=voice
            )

        return {
            "question": q,
            "interviewer_note": note,
            "audio_b64": audio_b64,
            "mime_type": "audio/mpeg",
            "voice": used_voice,
            "tts_error": tts_error,
        }

    async def speak_text(
        self,
        *,
        db: Session,
        session_obj: InterviewSession,
        text: str,
        voice: str | None = None,
    ) -> dict[str, Any]:
        """Synthesize arbitrary question or coaching text into in-memory MP3 base64."""
        audio_bytes, meta = await self.orchestrator.openai_client.synthesize_speech(
            text=text, db=db, voice=voice
        )
        record_model_usage(
            db,
            operation="tts_playback",
            model=str(meta.get("model", "gpt-4o-mini-tts")),
            session_id=session_obj.id,
            audio_seconds=round(max(1.0, len(text) / 14.0), 2),
            estimated_cost_usd=float(meta.get("estimated_cost_usd", 0.0)),
            latency_ms=int(meta.get("latency_ms", 0)),
            status="ok",
        )
        return {
            "audio_b64": base64.b64encode(audio_bytes).decode("ascii"),
            "mime_type": "audio/mpeg",
            "voice": str(meta.get("voice", "coral")),
            "model": str(meta.get("model", "gpt-4o-mini-tts")),
            "latency_ms": int(meta.get("latency_ms", 0)),
        }

    async def launch_mock_evaluation(
        self,
        *,
        db: Session,
        session_obj: InterviewSession,
        question: Question,
        candidate_answer: str,
        source: str = "manual",
        record_transcript: bool = True,
    ) -> None:
        """Persist optional candidate turn and stream accuracy/grounding evaluation."""
        from app.database.session import SessionLocal

        cleaned = candidate_answer.strip()
        if not cleaned:
            return

        if record_transcript:
            tr = Transcript(
                session_id=session_obj.id,
                source=source,
                speaker_label="candidate",
                text=cleaned,
                is_final=True,
                provider="manual" if source == "manual" else "openai",
                model="mock_practice",
            )
            db.add(tr)
            db.commit()
            db.refresh(tr)
            await self.emit(
                session_obj.id,
                build_ws_event(
                    "transcript.final",
                    session_obj.id,
                    TranscriptEventPayload(
                        transcript_id=tr.id,
                        source=source,  # type: ignore[arg-type]
                        speaker_label="candidate",
                        text=cleaned,
                        is_final=True,
                        provider=tr.provider,
                        model=tr.model,
                    ),
                ),
            )

        prev_task = self.active_tasks.get(session_obj.id)
        if prev_task and not prev_task.done():
            self.orchestrator.cancel_session_generation(session_obj.id)

        async def _eval_runner() -> None:
            edb = SessionLocal()
            try:
                eq = edb.get(Question, question.id)
                if not eq:
                    return
                await self.orchestrator.evaluate_candidate_answer_stream(
                    db=edb,
                    question=eq,
                    candidate_answer=cleaned,
                    emit_event=lambda ev: self.emit(session_obj.id, ev),
                )
            finally:
                edb.close()

        task = asyncio.create_task(_eval_runner())
        self.active_tasks[session_obj.id] = task


services = RuntimeServices()
