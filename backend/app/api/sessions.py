"""REST API routes for session lifecycle, transcripts, questions, notes, and analytics."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.llm.openai_client import OpenAINotConfiguredError
from app.models.entities import InterviewNote, InterviewSession, Question
from app.schemas.sessions import (
    AskQuestionRequest,
    AskVisionRequest,
    MockEvaluateRequest,
    MockPrepareRequest,
    MockPrepareResponse,
    MockQuestionRequest,
    MockQuestionResponse,
    NoteCreateRequest,
    NoteOut,
    NoteUpdateRequest,
    QuestionOut,
    SessionCreateRequest,
    SessionDetailOut,
    SessionSummaryOut,
    SessionUpdateRequest,
    SpeakRequest,
    SpeakResponse,
    TranscriptIngestRequest,
)
from app.schemas.settings import AnalyticsReportOut
from app.sessions.manager import services

router = APIRouter(prefix="/api/sessions", tags=["sessions"])


def _get_session_or_404(db: Session, session_id: str) -> InterviewSession:
    obj = db.get(InterviewSession, session_id)
    if not obj:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    return obj


@router.post("", response_model=SessionSummaryOut, status_code=status.HTTP_201_CREATED)
def create_session(payload: SessionCreateRequest, db: Session = Depends(get_db)) -> InterviewSession:
    obj = InterviewSession(
        title=payload.title,
        role_title=payload.role_title,
        company=payload.company,
        session_type=payload.session_type,
        status="active",
        audio_consent_granted=payload.audio_consent_granted,
        mic_device=payload.mic_device,
        system_audio_device=payload.system_audio_device,
    )
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return obj


@router.get("", response_model=list[SessionSummaryOut])
def list_sessions(db: Session = Depends(get_db)) -> list[InterviewSession]:
    return list(
        db.scalars(select(InterviewSession).order_by(InterviewSession.created_at.desc())).all()
    )


@router.get("/{session_id}", response_model=SessionDetailOut)
def get_session_detail(session_id: str, db: Session = Depends(get_db)) -> InterviewSession:
    return _get_session_or_404(db, session_id)


@router.patch("/{session_id}", response_model=SessionSummaryOut)
def update_session(
    session_id: str, payload: SessionUpdateRequest, db: Session = Depends(get_db)
) -> InterviewSession:
    obj = _get_session_or_404(db, session_id)
    for field in (
        "title",
        "role_title",
        "company",
        "audio_consent_granted",
        "mic_device",
        "system_audio_device",
    ):
        val = getattr(payload, field)
        if val is not None:
            setattr(obj, field, val)
    db.commit()
    db.refresh(obj)
    return obj


@router.post("/{session_id}/pause", response_model=SessionSummaryOut)
async def pause_session(session_id: str, db: Session = Depends(get_db)) -> InterviewSession:
    obj = _get_session_or_404(db, session_id)
    updated = services.pause_session(db, obj)
    await services.emit_session_state(updated, "session.paused")
    return updated


@router.post("/{session_id}/resume", response_model=SessionSummaryOut)
async def resume_session(session_id: str, db: Session = Depends(get_db)) -> InterviewSession:
    obj = _get_session_or_404(db, session_id)
    updated = services.resume_session(db, obj)
    await services.emit_session_state(updated, "session.resumed")
    return updated


@router.post("/{session_id}/stop", response_model=SessionSummaryOut)
async def stop_session(session_id: str, db: Session = Depends(get_db)) -> InterviewSession:
    obj = _get_session_or_404(db, session_id)
    updated = services.stop_session(db, obj)
    await services.emit_session_state(updated, "session.stopped")
    return updated


@router.delete("/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_session(session_id: str, db: Session = Depends(get_db)) -> None:
    obj = _get_session_or_404(db, session_id)
    services.orchestrator.cancel_session_generation(session_id)
    services.close_audio_pipeline(session_id)
    db.delete(obj)
    db.commit()


@router.post("/{session_id}/transcripts/ingest")
async def ingest_transcript_line(
    session_id: str,
    payload: TranscriptIngestRequest,
    db: Session = Depends(get_db),
) -> dict:
    obj = _get_session_or_404(db, session_id)
    transcript, question = await services.process_transcript_and_trigger(
        db=db,
        session_obj=obj,
        source=payload.source,
        speaker_label=payload.speaker_label,
        text=payload.text,
        is_final=payload.is_final,
        start_ms=payload.start_ms,
        end_ms=payload.end_ms,
        provider="manual" if payload.source == "manual" else "live_stream",
        model="transcript_ingest",
        auto_generate_answer=payload.auto_generate_answer,
    )
    return {
        "transcript_id": transcript.id if transcript else None,
        "question_id": question.id if question else None,
    }


@router.post("/{session_id}/ask", response_model=QuestionOut)
async def ask_question(
    session_id: str,
    payload: AskQuestionRequest,
    db: Session = Depends(get_db),
) -> Question:
    obj = _get_session_or_404(db, session_id)
    _, question = await services.process_transcript_and_trigger(
        db=db,
        session_obj=obj,
        source="manual",
        speaker_label="interviewer",
        text=payload.question_text,
        is_final=True,
        provider="manual",
        model="manual",
        auto_generate_answer=True,
        force_question=True,
        category_override=payload.category_override,
        parent_question_id=payload.parent_question_id,
        coding_language=payload.coding_language,
    )
    if not question:
        raise HTTPException(status_code=400, detail="Could not create question from empty input")
    return question


@router.post("/{session_id}/ask-vision", response_model=QuestionOut)
async def ask_vision_question(
    session_id: str,
    payload: AskVisionRequest,
    db: Session = Depends(get_db),
) -> Question:
    obj = _get_session_or_404(db, session_id)
    raw = payload.image_b64.split(",", 1)[-1].strip()
    return await services.launch_vision_answer(
        db=db,
        session_obj=obj,
        image_b64=raw,
        prompt_hint=payload.prompt_hint or "",
    )


@router.post("/{session_id}/questions/{question_id}/answer")
async def trigger_question_answer(
    session_id: str,
    question_id: str,
    db: Session = Depends(get_db),
) -> dict[str, str]:
    _get_session_or_404(db, session_id)
    q = db.get(Question, question_id)
    if not q or q.session_id != session_id:
        raise HTTPException(status_code=404, detail="Question not found")
    await services.launch_answer_generation(question_id=q.id, session_id=session_id)
    return {"status": "started", "question_id": q.id}


@router.post("/{session_id}/mock/prepare", response_model=MockPrepareResponse)
async def prepare_mock_interview(
    session_id: str,
    payload: MockPrepareRequest,
    db: Session = Depends(get_db),
) -> dict:
    obj = _get_session_or_404(db, session_id)
    try:
        return await services.prepare_and_start_mock_interview(
            db=db,
            session_obj=obj,
            count=payload.count,
            difficulty=payload.difficulty,
            job_description_text=payload.job_description_text,
            speak_first=payload.speak_first,
            voice=payload.voice,
        )
    except OpenAINotConfiguredError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=502, detail=f"Failed to prepare AI interview plan: {exc}"
        ) from exc


@router.post("/{session_id}/mock/next-question", response_model=MockQuestionResponse)
async def generate_next_mock_question(
    session_id: str,
    payload: MockQuestionRequest,
    db: Session = Depends(get_db),
) -> dict:
    obj = _get_session_or_404(db, session_id)
    try:
        return await services.create_and_emit_mock_question(
            db=db,
            session_obj=obj,
            focus=payload.focus,
            difficulty=payload.difficulty,
            parent_question_id=payload.parent_question_id,
            question_id=payload.question_id,
            regenerate=payload.regenerate,
            speak=payload.speak,
            voice=payload.voice,
        )
    except OpenAINotConfiguredError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Failed to generate mock question: {exc}") from exc


@router.post("/{session_id}/mock/evaluate")
async def evaluate_mock_answer(
    session_id: str,
    payload: MockEvaluateRequest,
    db: Session = Depends(get_db),
) -> dict[str, str]:
    obj = _get_session_or_404(db, session_id)
    q = db.get(Question, payload.question_id)
    if not q or q.session_id != session_id:
        raise HTTPException(status_code=404, detail="Question not found")
    await services.launch_mock_evaluation(
        db=db,
        session_obj=obj,
        question=q,
        candidate_answer=payload.answer_text,
        source=payload.source,
        record_transcript=payload.record_transcript,
    )
    return {"status": "evaluating", "question_id": q.id}


@router.post("/{session_id}/speak", response_model=SpeakResponse)
async def speak_session_text(
    session_id: str,
    payload: SpeakRequest,
    db: Session = Depends(get_db),
) -> dict:
    obj = _get_session_or_404(db, session_id)
    try:
        return await services.speak_text(
            db=db, session_obj=obj, text=payload.text, voice=payload.voice
        )
    except OpenAINotConfiguredError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Text-to-speech failed: {exc}") from exc


@router.post("/{session_id}/answers/cancel")
def cancel_active_answer(session_id: str, db: Session = Depends(get_db)) -> dict[str, bool]:
    _get_session_or_404(db, session_id)
    cancelled = services.orchestrator.cancel_session_generation(session_id)
    return {"cancelled": cancelled}


@router.post("/{session_id}/notes", response_model=NoteOut, status_code=status.HTTP_201_CREATED)
def create_note(
    session_id: str, payload: NoteCreateRequest, db: Session = Depends(get_db)
) -> InterviewNote:
    _get_session_or_404(db, session_id)
    note = InterviewNote(
        session_id=session_id,
        question_id=payload.question_id,
        content=payload.content,
        tag=payload.tag,
    )
    db.add(note)
    db.commit()
    db.refresh(note)
    return note


@router.put("/{session_id}/notes/{note_id}", response_model=NoteOut)
def update_note(
    session_id: str,
    note_id: str,
    payload: NoteUpdateRequest,
    db: Session = Depends(get_db),
) -> InterviewNote:
    _get_session_or_404(db, session_id)
    note = db.get(InterviewNote, note_id)
    if not note or note.session_id != session_id:
        raise HTTPException(status_code=404, detail="Note not found")
    note.content = payload.content
    note.tag = payload.tag
    db.commit()
    db.refresh(note)
    return note


@router.delete("/{session_id}/notes/{note_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_note(session_id: str, note_id: str, db: Session = Depends(get_db)) -> None:
    _get_session_or_404(db, session_id)
    note = db.get(InterviewNote, note_id)
    if not note or note.session_id != session_id:
        raise HTTPException(status_code=404, detail="Note not found")
    db.delete(note)
    db.commit()


@router.post("/{session_id}/analyze", response_model=AnalyticsReportOut)
async def analyze_session(
    session_id: str, db: Session = Depends(get_db)
) -> AnalyticsReportOut:
    obj = _get_session_or_404(db, session_id)
    return await services.analytics.generate_session_analytics(db, obj)


@router.get("/{session_id}/analytics", response_model=AnalyticsReportOut)
async def get_session_analytics(
    session_id: str, db: Session = Depends(get_db)
) -> AnalyticsReportOut:
    obj = _get_session_or_404(db, session_id)
    if obj.analytics_json:
        return AnalyticsReportOut(**obj.analytics_json)
    return await services.analytics.generate_session_analytics(db, obj)
