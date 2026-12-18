"""Post-interview and live session analytics engine."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from app.llm.openai_client import (
    OpenAINotConfiguredError,
    OpenAIResponsesClient,
    record_model_usage,
)
from app.models.entities import InterviewSession
from app.schemas.settings import AnalyticsReportOut


class AnalyticsService:
    """Evaluates answer completeness, missing concepts, communication, technical gaps, and action plan."""

    def __init__(self, openai_client: OpenAIResponsesClient | None = None) -> None:
        self.openai_client = openai_client or OpenAIResponsesClient()

    async def generate_session_analytics(
        self, db: Session, session_obj: InterviewSession
    ) -> AnalyticsReportOut:
        questions = session_obj.questions
        transcripts = [t for t in session_obj.transcripts if t.is_final]
        answers = session_obj.answers
        candidate_lines = [t.text for t in transcripts if t.speaker_label == "candidate"]

        # Deterministic baseline structural evaluation
        q_count = len(questions)
        answered_q_ids = {a.question_id for a in answers if a.status == "completed"}
        answered_count = len(answered_q_ids)

        per_question_scores: list[dict[str, Any]] = []
        for q in questions:
            q_answers = [a for a in answers if a.question_id == q.id and a.status == "completed"]
            has_candidate_reply = any(
                t.created_at >= q.created_at and t.speaker_label == "candidate" for t in transcripts
            )
            latest_struct = (
                q_answers[-1].structured_json
                if q_answers and isinstance(q_answers[-1].structured_json, dict)
                else {}
            )
            if isinstance(latest_struct.get("overall_score"), (int, float)):
                score = float(latest_struct["overall_score"])
            else:
                score = 50.0
                if q_answers:
                    score += 25.0
                    if q_answers[-1].confidence == "high":
                        score += 15.0
                if has_candidate_reply:
                    score += 10.0
            per_question_scores.append(
                {
                    "question_id": q.id,
                    "question_text": q.question_text,
                    "category": q.category,
                    "score": min(100.0, score),
                    "has_suggested_answer": bool(q_answers),
                    "candidate_spoke": has_candidate_reply,
                }
            )

        avg_score = (
            round(
                sum(p["score"] for p in per_question_scores) / len(per_question_scores),
                1,
            )
            if per_question_scores
            else 0.0
        )

        missing_concepts: list[str] = []
        communication_feedback: list[str] = []
        technical_gaps: list[str] = []
        improvement_plan: list[dict[str, Any]] = []
        summary = (
            f"Session '{session_obj.title}' captured {len(transcripts)} transcript segments, "
            f"{q_count} detected questions, and {answered_count} generated answer suggestions."
        )

        if not candidate_lines:
            communication_feedback.append(
                "No candidate speech lines were captured; enable Microphone capture during practice to assess spoken clarity and pacing."
            )
        else:
            avg_words = sum(len(line.split()) for line in candidate_lines) / len(candidate_lines)
            if avg_words > 45:
                communication_feedback.append(
                    "Candidate turns averaged over 45 words; aim for shorter, punchier 12-18 word sentences."
                )
            else:
                communication_feedback.append(
                    "Good sentence pacing observed in candidate responses."
                )

        # Enhance with OpenAI Responses API structured review when configured and session has content
        if q_count > 0 or transcripts:
            try:
                transcript_snippet = "\n".join(
                    f"[{t.speaker_label}] {t.text}" for t in transcripts[-30:]
                )
                question_snippet = "\n".join(
                    f"- ({q.category}) {q.question_text}" for q in questions[:20]
                )
                prompt_input = (
                    f"Session Title: {session_obj.title}\n"
                    f"Role: {session_obj.role_title or 'Senior AI Engineer / Architect'}\n"
                    f"Questions:\n{question_snippet or 'None'}\n\n"
                    f"Transcript Excerpt:\n{transcript_snippet or 'None'}"
                )
                instructions = (
                    "Analyze this interview session and respond strictly with valid JSON containing keys: "
                    "completeness_score (number 0-100), missing_concepts (list of strings), "
                    "communication_feedback (list of strings), technical_gaps (list of strings), "
                    "interview_summary (string), improvement_plan (list of objects with keys topic, priority, action). "
                    "Be factual and base every observation only on the transcript and questions provided."
                )
                raw_json, usage = await self.openai_client.create_response(
                    db=db,
                    instructions=instructions,
                    input_text=prompt_input,
                )
                record_model_usage(
                    db,
                    operation="analytics",
                    model=usage["model"],
                    session_id=session_obj.id,
                    input_tokens=usage["input_tokens"],
                    output_tokens=usage["output_tokens"],
                    total_tokens=usage["total_tokens"],
                    latency_ms=usage["latency_ms"],
                    status="ok",
                )
                cleaned = raw_json.strip()
                if cleaned.startswith("```"):
                    cleaned = cleaned.strip("`").lstrip("json").strip()
                parsed = json.loads(cleaned)
                avg_score = float(parsed.get("completeness_score", avg_score))
                missing_concepts = list(parsed.get("missing_concepts", missing_concepts))
                communication_feedback = list(
                    parsed.get("communication_feedback", communication_feedback)
                )
                technical_gaps = list(parsed.get("technical_gaps", technical_gaps))
                summary = str(parsed.get("interview_summary", summary))
                improvement_plan = list(parsed.get("improvement_plan", improvement_plan))
            except OpenAINotConfiguredError:
                missing_concepts.append(
                    "Configure OpenAI API key in Settings to unlock AI-evaluated concept coverage and gap analysis."
                )
            except Exception:
                # Keep deterministic baseline analytics cleanly if LLM JSON parsing fails
                pass

        if not missing_concepts and q_count == 0:
            missing_concepts.append("No questions detected yet in this session.")
        if not technical_gaps:
            technical_gaps.append(
                "Continue emphasizing implemented vs. proposed architectural boundaries and explicit trade-offs."
            )
        if not improvement_plan:
            improvement_plan.append(
                {
                    "topic": "Direct Answer + Project Grounding Drill",
                    "priority": "high",
                    "action": "Lead every answer with a 1-2 sentence direct claim followed by a concrete verified project example.",
                }
            )

        now = datetime.now(UTC)
        report = AnalyticsReportOut(
            session_id=session_obj.id,
            completeness_score=round(max(0.0, min(100.0, avg_score)), 1),
            question_count=q_count,
            answered_count=answered_count,
            missing_concepts=missing_concepts,
            communication_feedback=communication_feedback,
            technical_gaps=technical_gaps,
            interview_summary=summary,
            improvement_plan=improvement_plan,
            per_question_scores=per_question_scores,
            generated_at=now,
        )
        existing_prep = (
            session_obj.analytics_json.get("prep_brief")
            if isinstance(session_obj.analytics_json, dict)
            else None
        )
        dump = report.model_dump(mode="json")
        if existing_prep:
            dump["prep_brief"] = existing_prep
        session_obj.summary = summary
        session_obj.completeness_score = report.completeness_score
        session_obj.analytics_json = dump
        db.commit()
        return report
