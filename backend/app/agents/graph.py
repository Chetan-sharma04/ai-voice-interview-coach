"""LangGraph StateGraphs orchestrating mock question generation, RAG grounding, evaluation & streaming."""

from __future__ import annotations

import asyncio
import json
import time
from collections.abc import Callable
from typing import Any, TypedDict

from langgraph.graph import END, StateGraph
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.parser import (
    compute_retrieval_confidence,
    parse_evaluation_markdown,
    parse_structured_sections,
)
from app.agents.prompts import (
    build_instructions,
    build_interview_plan_instructions,
    build_mock_evaluator_instructions,
    build_mock_question_instructions,
)
from app.config import settings
from app.intelligence.detector import question_hash
from app.llm.openai_client import (
    GenerationCancelledError,
    OpenAINotConfiguredError,
    OpenAIResponsesClient,
    get_setting_str,
    record_model_usage,
)
from app.models.entities import (
    AnswerSuggestion,
    InterviewSession,
    KnowledgeChunk,
    KnowledgeDocument,
    ProjectProfile,
    Question,
)
from app.rag.chroma_store import ChromaKnowledgeStore
from app.schemas.events import (
    AnswerCompletedPayload,
    AnswerDeltaPayload,
    AnswerErrorPayload,
    AnswerStartedPayload,
    build_ws_event,
)
from app.schemas.knowledge import RetrievalHit


class InterviewAgentState(TypedDict, total=False):
    session_id: str
    question_id: str
    question_text: str
    category: str
    subcategory: str | None
    engine: str
    is_follow_up: bool
    context_summary: str | None
    coding_language: str | None
    evidence_hits: list[dict[str, Any]]
    evidence_refs: list[dict[str, Any]]
    confidence: str
    confidence_score: float
    instructions: str
    prompt_input: str


def _hits_to_refs(hits: list[RetrievalHit]) -> list[dict[str, Any]]:
    return [
        {
            "chunk_id": h.chunk_id,
            "source_type": h.source_type,
            "title": h.title,
            "doc_category": h.doc_category,
            "section_title": h.section_title,
            "similarity_score": h.similarity_score,
            "snippet": h.content[:260],
        }
        for h in hits
    ]


class InterviewCopilotOrchestrator:
    """LangGraph workflows + streaming OpenAI Responses executor with cancellation registry."""

    def __init__(
        self,
        *,
        rag_store: ChromaKnowledgeStore | None = None,
        openai_client: OpenAIResponsesClient | None = None,
    ) -> None:
        self.rag_store = rag_store or ChromaKnowledgeStore()
        self.openai_client = openai_client or OpenAIResponsesClient()
        self._cancel_events: dict[str, asyncio.Event] = {}

    def cancel_session_generation(self, session_id: str) -> bool:
        ev = self._cancel_events.get(session_id)
        if ev:
            ev.set()
            return True
        return False

    def _build_graph(self, db: Session):
        orchestrator = self

        async def prepare_route(state: InterviewAgentState) -> InterviewAgentState:
            category = state.get("category", "technical")
            engine = "answer" if category == "technical" else category
            return {"engine": engine}

        async def retrieve_evidence(state: InterviewAgentState) -> InterviewAgentState:
            query = state["question_text"]
            lower_q = query.lower()
            ctx = state.get("context_summary")
            if ctx:
                query = f"{query}\nContext: {ctx[:400]}"

            is_resume_intro = any(
                kw in lower_q
                for kw in (
                    "tell me about yourself",
                    "introduce yourself",
                    "walk me through your",
                    "background",
                    "resume",
                    "experience",
                )
            )
            hits: list[RetrievalHit] = await orchestrator.rag_store.search(
                query=query,
                db=db,
                top_k=5,
                doc_category="resume" if is_resume_intro else None,
            )
            if is_resume_intro:
                resume_rows = db.execute(
                    select(KnowledgeChunk, KnowledgeDocument)
                    .join(KnowledgeDocument, KnowledgeChunk.document_id == KnowledgeDocument.id)
                    .where(KnowledgeDocument.doc_category == "resume")
                    .order_by(KnowledgeChunk.chunk_index.asc())
                ).all()
                seen_cids = {h.chunk_id for h in hits}
                for chunk, doc in resume_rows[:4]:
                    if chunk.chroma_id not in seen_cids:
                        hits.insert(
                            0,
                            RetrievalHit(
                                chunk_id=chunk.chroma_id,
                                source_type="document",
                                source_id=doc.id,
                                title=doc.title,
                                doc_category=doc.doc_category,
                                section_title=chunk.section_title,
                                content=chunk.content,
                                similarity_score=0.88,
                                metadata=chunk.metadata_json or {},
                            ),
                        )
                        seen_cids.add(chunk.chroma_id)
                hits = hits[:5]
            else:
                prof_hits = await orchestrator.rag_store.search(
                    query=query, db=db, top_k=2, doc_category="project"
                )
                seen_cids = {h.chunk_id for h in hits}
                for ph in prof_hits:
                    if ph.chunk_id not in seen_cids:
                        hits.append(ph)
                        seen_cids.add(ph.chunk_id)
                hits = hits[:6]

            conf_label, conf_score = compute_retrieval_confidence(
                [h.similarity_score for h in hits]
            )
            return {
                "evidence_hits": [h.model_dump() for h in hits],
                "evidence_refs": _hits_to_refs(hits),
                "confidence": conf_label,
                "confidence_score": conf_score,
            }

        async def compose_prompt(state: InterviewAgentState) -> InterviewAgentState:
            engine = state.get("engine", "answer")
            sub = state.get("coding_language") or state.get("subcategory")
            instructions = build_instructions(
                engine, subcategory=sub, question_text=state["question_text"]
            )
            evidence_blocks = [
                f"[Evidence {idx} | {hit.get('title')} ({hit.get('doc_category')}) | "
                f"score={hit.get('similarity_score')}]\n{hit.get('content')}"
                for idx, hit in enumerate(state.get("evidence_hits", []), start=1)
            ]
            evidence_text = (
                "\n\n".join(evidence_blocks)
                if evidence_blocks
                else "No matching personal documents or project profiles retrieved. Rely strictly on general engineering principles and state clearly that no personal project match was retrieved."
            )
            parts = [
                f"Interview Question ({state.get('category', 'technical')}):",
                state["question_text"],
            ]
            if state.get("is_follow_up"):
                parts.append("Note: This is a FOLLOW-UP question continuing the recent conversation.")
            if state.get("context_summary"):
                parts.append(f"Conversation Context:\n{state['context_summary']}")
            parts.append(f"Retrieved Personal & Project Evidence:\n{evidence_text}")
            return {
                "instructions": instructions,
                "prompt_input": "\n\n".join(parts),
            }

        builder = StateGraph(InterviewAgentState)
        builder.add_node("prepare_route", prepare_route)
        builder.add_node("retrieve_evidence", retrieve_evidence)
        builder.add_node("compose_prompt", compose_prompt)
        builder.set_entry_point("prepare_route")
        builder.add_edge("prepare_route", "retrieve_evidence")
        builder.add_edge("retrieve_evidence", "compose_prompt")
        builder.add_edge("compose_prompt", END)
        return builder.compile()

    def _build_eval_graph(self, db: Session):
        orchestrator = self

        async def retrieve_eval_evidence(state: InterviewAgentState) -> InterviewAgentState:
            q_text = state["question_text"]
            cand_ans = str(state.get("prompt_input", ""))
            rag_query = f"{q_text}\nCandidate mentioned: {cand_ans[:350]}"
            hits: list[RetrievalHit] = await orchestrator.rag_store.search(
                query=rag_query, db=db, top_k=5
            )
            seen = {h.chunk_id for h in hits}
            for cat in ("job_description", "resume", "project"):
                extra_hits = await orchestrator.rag_store.search(
                    query=rag_query, db=db, top_k=2, doc_category=cat
                )
                for eh in extra_hits:
                    if eh.chunk_id not in seen:
                        hits.append(eh)
                        seen.add(eh.chunk_id)
            hits = hits[:8]
            return {
                "evidence_hits": [h.model_dump() for h in hits],
                "evidence_refs": _hits_to_refs(hits),
            }

        async def compose_eval_prompt(state: InterviewAgentState) -> InterviewAgentState:
            cand_ans = str(state.get("prompt_input", ""))
            instructions = build_mock_evaluator_instructions(
                state.get("category", "technical"),
                state["question_text"],
            )
            blocks = [
                f"[Evidence {idx} | {hit.get('title')} ({hit.get('doc_category')})]\n{hit.get('content')}"
                for idx, hit in enumerate(state.get("evidence_hits", []), start=1)
            ]
            evidence_text = (
                "\n\n".join(blocks)
                if blocks
                else "No uploaded resume/JD/project documents retrieved; evaluate strictly on engineering correctness."
            )
            sections = [
                f"Interview Question ({state.get('category', 'technical')}):\n{state['question_text']}",
            ]
            if state.get("context_summary"):
                sections.append(f"Interviewer Rubric / Expected Concepts:\n{state['context_summary']}")
            sections.append(f"Candidate's Actual Spoken / Written Answer:\n{cand_ans}")
            sections.append(f"Verified Resume, JD & Project Portfolio Evidence:\n{evidence_text}")
            return {
                "instructions": instructions,
                "prompt_input": "\n\n".join(sections),
            }

        builder = StateGraph(InterviewAgentState)
        builder.add_node("retrieve_eval_evidence", retrieve_eval_evidence)
        builder.add_node("compose_eval_prompt", compose_eval_prompt)
        builder.set_entry_point("retrieve_eval_evidence")
        builder.add_edge("retrieve_eval_evidence", "compose_eval_prompt")
        builder.add_edge("compose_eval_prompt", END)
        return builder.compile()

    async def _stream_to_answer(
        self,
        *,
        db: Session,
        question: Question,
        engine: str,
        model: str,
        instructions: str,
        prompt_input: str | list[dict[str, Any]],
        evidence_refs: list[dict[str, Any]],
        operation: str,
        temperature: float,
        error_code: str,
        emit_event,
        initial_confidence: tuple[str, float] = ("medium", 0.5),
        finalize_structured: Callable[[str], tuple[dict[str, Any], str, float]] | None = None,
    ) -> AnswerSuggestion:
        """Shared Responses API streaming loop with cancellation, usage ledger, and WS events."""
        self.cancel_session_generation(question.session_id)
        cancel_event = asyncio.Event()
        self._cancel_events[question.session_id] = cancel_event

        conf_label, conf_score = initial_confidence
        question.status = "answering"
        answer = AnswerSuggestion(
            session_id=question.session_id,
            question_id=question.id,
            engine=engine,
            model=model,
            direct_answer="",
            full_markdown="",
            structured_json={"engine": engine, "sections": {}},
            evidence_refs_json=evidence_refs,
            confidence=conf_label,
            confidence_score=conf_score,
            status="streaming",
        )
        db.add(answer)
        db.commit()
        db.refresh(answer)

        await emit_event(
            build_ws_event(
                "answer.started",
                question.session_id,
                AnswerStartedPayload(
                    answer_id=answer.id,
                    question_id=question.id,
                    engine=engine,  # type: ignore[arg-type]
                    model=model,
                ),
            )
        )

        t0 = time.monotonic()
        accumulated = ""
        try:
            async for chunk in self.openai_client.stream_response(
                db=db,
                instructions=instructions,
                input_text=prompt_input,
                model=model,
                temperature=temperature,
                cancel_event=cancel_event,
            ):
                if not chunk.done:
                    accumulated += chunk.delta
                    await emit_event(
                        build_ws_event(
                            "answer.delta",
                            question.session_id,
                            AnswerDeltaPayload(
                                answer_id=answer.id,
                                question_id=question.id,
                                delta=chunk.delta,
                                accumulated_text=accumulated,
                            ),
                        )
                    )
                    continue

                full_text = chunk.full_text or accumulated
                if finalize_structured:
                    structured, final_conf_label, final_conf_score = finalize_structured(full_text)
                else:
                    structured = parse_structured_sections(full_text, engine=engine)
                    final_conf_label, final_conf_score = conf_label, conf_score

                answer.full_markdown = full_text
                answer.direct_answer = structured.get("direct_answer", "")
                answer.structured_json = structured
                answer.confidence = final_conf_label
                answer.confidence_score = final_conf_score
                answer.status = "completed"
                answer.latency_ms = chunk.latency_ms or int((time.monotonic() - t0) * 1000)
                question.status = "answered"
                db.commit()
                db.refresh(answer)

                usage_row = record_model_usage(
                    db,
                    operation=operation,
                    model=model,
                    session_id=question.session_id,
                    question_id=question.id,
                    input_tokens=chunk.input_tokens,
                    output_tokens=chunk.output_tokens,
                    total_tokens=chunk.total_tokens,
                    latency_ms=answer.latency_ms,
                    status="ok",
                )

                await emit_event(
                    build_ws_event(
                        "answer.completed",
                        question.session_id,
                        AnswerCompletedPayload(
                            answer_id=answer.id,
                            question_id=question.id,
                            engine=engine,  # type: ignore[arg-type]
                            model=model,
                            direct_answer=answer.direct_answer or "",
                            full_markdown=answer.full_markdown,
                            structured_json=structured,
                            evidence_refs=evidence_refs,
                            confidence=final_conf_label,  # type: ignore[arg-type]
                            confidence_score=final_conf_score,
                            latency_ms=answer.latency_ms,
                            usage={
                                "input_tokens": usage_row.input_tokens,
                                "output_tokens": usage_row.output_tokens,
                                "total_tokens": usage_row.total_tokens,
                                "estimated_cost_usd": usage_row.estimated_cost_usd,
                            },
                        ),
                    )
                )
                return answer
            return answer

        except GenerationCancelledError as exc:
            answer.status = "cancelled"
            answer.full_markdown = accumulated
            answer.error_message = str(exc)
            question.status = "classified"
            db.commit()
            await emit_event(
                build_ws_event(
                    "answer.error",
                    question.session_id,
                    AnswerErrorPayload(
                        answer_id=answer.id,
                        question_id=question.id,
                        code="CANCELLED",
                        message="Generation was cancelled.",
                    ),
                )
            )
            return answer

        except OpenAINotConfiguredError as exc:
            answer.status = "error"
            answer.error_message = str(exc)
            question.status = "error"
            db.commit()
            await emit_event(
                build_ws_event(
                    "answer.error",
                    question.session_id,
                    AnswerErrorPayload(
                        answer_id=answer.id,
                        question_id=question.id,
                        code="OPENAI_NOT_CONFIGURED",
                        message=str(exc),
                    ),
                )
            )
            return answer

        except Exception as exc:
            answer.status = "error"
            answer.error_message = str(exc)
            question.status = "error"
            db.commit()
            record_model_usage(
                db,
                operation=operation,
                model=model,
                session_id=question.session_id,
                question_id=question.id,
                latency_ms=int((time.monotonic() - t0) * 1000),
                status="error",
            )
            await emit_event(
                build_ws_event(
                    "answer.error",
                    question.session_id,
                    AnswerErrorPayload(
                        answer_id=answer.id,
                        question_id=question.id,
                        code=error_code,
                        message=f"OpenAI request failed: {exc}",
                    ),
                )
            )
            return answer

        finally:
            if self._cancel_events.get(question.session_id) is cancel_event:
                self._cancel_events.pop(question.session_id, None)

    async def generate_answer_stream(
        self,
        *,
        db: Session,
        question: Question,
        emit_event,
        coding_language: str | None = None,
    ) -> AnswerSuggestion:
        """Run LangGraph planning/RAG, stream Responses API deltas, and persist ideal answer."""
        compiled = self._build_graph(db)
        plan_state: InterviewAgentState = await compiled.ainvoke(
            {
                "session_id": question.session_id,
                "question_id": question.id,
                "question_text": question.question_text,
                "category": question.category,
                "subcategory": question.subcategory,
                "is_follow_up": question.is_follow_up,
                "context_summary": question.context_summary,
                "coding_language": coding_language,
            }
        )
        engine = plan_state.get("engine", "answer")
        model = get_setting_str(db, "openai_responses_model", settings.openai_responses_model)
        return await self._stream_to_answer(
            db=db,
            question=question,
            engine=engine,
            model=model,
            instructions=plan_state["instructions"],
            prompt_input=plan_state["prompt_input"],
            evidence_refs=plan_state.get("evidence_refs", []),
            operation="responses",
            temperature=0.3,
            error_code="OPENAI_RESPONSE_ERROR",
            emit_event=emit_event,
            initial_confidence=(
                plan_state.get("confidence", "medium"),
                float(plan_state.get("confidence_score", 0.5)),
            ),
        )

    async def generate_vision_answer_stream(
        self,
        *,
        db: Session,
        question: Question,
        image_b64: str,
        prompt_hint: str,
        emit_event,
    ) -> AnswerSuggestion:
        """Analyze an image via OpenAI Responses API multimodal input."""
        model = get_setting_str(db, "openai_responses_model", settings.openai_responses_model)
        instructions = build_instructions("coding", question_text=prompt_hint)
        instructions += (
            "\n\nInspect the provided practice problem image, restate the problem clearly, "
            "and give the complete optimal solution, complexity, and edge cases."
        )
        multimodal_input = [
            {
                "role": "user",
                "content": [
                    {
                        "type": "input_text",
                        "text": prompt_hint
                        or "Read the coding, SQL, or technical question shown in this image and provide a clear, complete solution.",
                    },
                    {
                        "type": "input_image",
                        "image_url": f"data:image/png;base64,{image_b64}",
                        "detail": "high",
                    },
                ],
            }
        ]
        return await self._stream_to_answer(
            db=db,
            question=question,
            engine="coding",
            model=model,
            instructions=instructions,
            prompt_input=multimodal_input,
            evidence_refs=[],
            operation="responses_vision",
            temperature=0.25,
            error_code="VISION_RESPONSE_ERROR",
            emit_event=emit_event,
            initial_confidence=("high", 0.88),
        )

    def _collect_spread_chunks(
        self, db: Session, doc_categories: tuple[str, ...], max_chunks: int = 10
    ) -> list[str]:
        docs = list(
            db.scalars(
                select(KnowledgeDocument)
                .where(KnowledgeDocument.doc_category.in_(doc_categories))
                .order_by(KnowledgeDocument.created_at.desc())
            ).all()
        )
        snippets: list[str] = []
        for doc in docs:
            meta = doc.extracted_metadata_json or {}
            skills = meta.get("skills_detected") or []
            if skills:
                snippets.append(
                    f"[{doc.title} ({doc.doc_category}) | Extracted Skills: {', '.join(str(s) for s in skills[:30])}]"
                )
            chunks = list(
                db.scalars(
                    select(KnowledgeChunk)
                    .where(KnowledgeChunk.document_id == doc.id)
                    .order_by(KnowledgeChunk.chunk_index.asc())
                ).all()
            )
            if not chunks:
                continue
            if len(chunks) <= max_chunks:
                selected = chunks
            else:
                # Sample evenly across entire document (start, middle, projects, end)
                step = (len(chunks) - 1) / float(max_chunks - 1)
                indices = sorted({round(i * step) for i in range(max_chunks)})
                selected = [chunks[i] for i in indices]
            for ch in selected:
                snippets.append(f"[{doc.title} · {ch.section_title or f'Chunk {ch.chunk_index}'}]\n{ch.content[:800]}")
        return snippets

    def _gather_candidate_dossier(
        self, db: Session, *, extra_jd_text: str | None = None
    ) -> str:
        sections: list[str] = []

        jd_chunks = self._collect_spread_chunks(db, ("job_description",), max_chunks=8)
        if extra_jd_text and extra_jd_text.strip():
            sections.append(f"TARGET JOB DESCRIPTION (Current Session):\n{extra_jd_text.strip()[:4500]}")
        elif jd_chunks:
            sections.append("UPLOADED JOB DESCRIPTIONS:\n" + "\n\n".join(jd_chunks[:10]))
        else:
            sections.append(
                "TARGET JOB DESCRIPTION: None uploaded yet—focus deeply on the Resume and Project Portfolio below."
            )

        resume_chunks = self._collect_spread_chunks(db, ("resume",), max_chunks=10)
        if resume_chunks:
            sections.append("UPLOADED CANDIDATE RESUME / CV:\n" + "\n\n".join(resume_chunks[:12]))

        other_docs = self._collect_spread_chunks(db, ("project", "general"), max_chunks=8)
        if other_docs:
            sections.append("UPLOADED PROJECT & REFERENCE DOCUMENTS:\n" + "\n\n".join(other_docs[:10]))

        profiles = list(db.scalars(select(ProjectProfile).order_by(ProjectProfile.name.asc())).all())
        if profiles:
            prof_lines = [
                (
                    f"- {p.name} ({p.domain} | {p.cloud_platform}): {p.business_problem} "
                    f"Implemented: {', '.join(p.implemented_architecture_json[:5])}. "
                    f"Focus: {', '.join(p.interview_focus_json[:3])}."
                )
                for p in profiles
            ]
            sections.append("PORTFOLIO PROJECT PROFILES:\n" + "\n".join(prof_lines))

        return "\n\n".join(sections)

    @staticmethod
    def _normalize_difficulty(raw: Any) -> str:
        val = str(raw or "").strip().lower()
        if val == "easy":
            return "easy"
        if val in ("difficult", "hard"):
            return "difficult"
        return "medium"

    @staticmethod
    def _parse_json_payload(raw_json: str) -> dict[str, Any]:
        cleaned = raw_json.strip()
        if cleaned.startswith("```"):
            cleaned = cleaned.strip("`").lstrip("json").strip()
        try:
            parsed = json.loads(cleaned)
            return parsed if isinstance(parsed, dict) else {}
        except json.JSONDecodeError:
            return {}

    @staticmethod
    def _format_question_context(
        *,
        difficulty: str,
        basis: str = "",
        expected: list[str] | None = None,
        note: str = "",
    ) -> str:
        parts = [f"[Difficulty: {difficulty.capitalize()}]"]
        if basis:
            parts.append(f"Basis: {basis}")
        if note:
            parts.append(note)
        if expected:
            parts.append("Expected key concepts: " + "; ".join(expected))
        return "\n".join(parts)

    async def prepare_interview_plan(
        self,
        *,
        db: Session,
        session_obj: InterviewSession,
        count: int = 6,
        difficulty: str = "default",
        extra_jd_text: str | None = None,
    ) -> tuple[list[Question], dict[str, Any]]:
        """Read full Resume + JD + Uploaded Docs and prepare a customized interview plan."""
        target_count = max(1, min(30, int(count)))
        requested_diff = (difficulty or "default").strip().lower()
        if requested_diff == "moderate":
            requested_diff = "medium"
        elif requested_diff == "hard":
            requested_diff = "difficult"
        elif requested_diff not in ("default", "easy", "medium", "difficult"):
            requested_diff = "default"

        dossier = self._gather_candidate_dossier(db, extra_jd_text=extra_jd_text)
        model = get_setting_str(db, "openai_responses_model", settings.openai_responses_model)
        base_input = (
            f"Session Title: {session_obj.title}\n"
            f"Target Role: {session_obj.role_title or 'Principal AI Architect'}\n"
            f"Company: {session_obj.company or 'Not specified'}\n"
            f"Requested Count: {target_count}\n"
            f"Requested Difficulty Mode: {requested_diff}\n\n"
            f"{dossier}"
        )

        collected_raw: list[dict[str, Any]] = []
        seen_texts: set[str] = {
            q.question_text.strip().lower() for q in (session_obj.questions or []) if q.question_text
        }
        prep_brief: dict[str, Any] = {
            "candidate_skills": [],
            "jd_focus_areas": [],
            "prep_summary": "",
        }

        for attempt in range(3):
            remaining = target_count - len(collected_raw)
            if remaining <= 0:
                break
            instructions = build_interview_plan_instructions(
                session_type=session_obj.session_type,
                role_title=session_obj.role_title,
                company=session_obj.company,
                count=remaining,
                difficulty=requested_diff,
            )
            attempt_input = base_input
            if collected_raw:
                already_text = "\n".join(
                    f"- {item.get('question_text', '')}" for item in collected_raw
                )
                attempt_input += (
                    f"\n\nAlready generated questions (DO NOT repeat; generate {remaining} MORE distinct questions):\n"
                    f"{already_text}"
                )

            raw_json, usage = await self.openai_client.create_response(
                db=db,
                instructions=instructions,
                input_text=attempt_input,
                model=model,
                temperature=0.35,
                max_output_tokens=min(8000, max(1800, remaining * 280)),
            )
            record_model_usage(
                db,
                operation="interview_plan" if attempt == 0 else "interview_plan_topup",
                model=usage["model"],
                session_id=session_obj.id,
                input_tokens=usage["input_tokens"],
                output_tokens=usage["output_tokens"],
                total_tokens=usage["total_tokens"],
                latency_ms=usage["latency_ms"],
                status="ok",
            )

            parsed = self._parse_json_payload(raw_json)
            if attempt == 0:
                prep_brief = {
                    "candidate_skills": [
                        str(s) for s in parsed.get("candidate_skills", []) if str(s).strip()
                    ],
                    "jd_focus_areas": [
                        str(s) for s in parsed.get("jd_focus_areas", []) if str(s).strip()
                    ],
                    "prep_summary": str(
                        parsed.get("prep_summary", "") or ("" if parsed else raw_json.strip()[:300])
                    ).strip(),
                }

            batch = parsed.get("questions") or []
            added_this_round = 0
            for item in batch:
                if not isinstance(item, dict):
                    continue
                q_text = str(item.get("question_text", "")).strip()
                norm = q_text.lower()
                if not q_text or norm in seen_texts:
                    continue
                seen_texts.add(norm)
                collected_raw.append(item)
                added_this_round += 1
                if len(collected_raw) >= target_count:
                    break
            if added_this_round == 0:
                break

        created: list[Question] = []
        existing_count = len(session_obj.questions)
        for idx, item in enumerate(collected_raw[:target_count]):
            q_text = str(item.get("question_text", "")).strip()
            raw_cat = str(item.get("category", "technical")).lower()
            category = (
                raw_cat if raw_cat in ("hr", "technical", "coding", "system_design") else "technical"
            )
            subcategory = str(item.get("subcategory", "") or "dossier_prepared")
            q_diff = (
                requested_diff
                if requested_diff in ("easy", "medium", "difficult")
                else self._normalize_difficulty(item.get("difficulty"))
            )
            basis = str(item.get("source_basis", "") or "").strip()
            expected = [str(c) for c in item.get("expected_concepts", []) if str(c).strip()]

            q = Question(
                session_id=session_obj.id,
                question_text=q_text,
                normalized_hash=question_hash(f"{q_text}:{existing_count + idx}"),
                category=category,
                subcategory=subcategory,
                is_follow_up=False,
                context_summary=self._format_question_context(
                    difficulty=q_diff,
                    basis=basis,
                    expected=expected,
                ),
                confidence=0.95,
                status="classified" if idx == 0 else "prepared",
            )
            db.add(q)
            created.append(q)

        existing_analytics = dict(session_obj.analytics_json or {})
        existing_analytics["prep_brief"] = prep_brief
        session_obj.analytics_json = existing_analytics
        db.commit()
        for q in created:
            db.refresh(q)
        return created, prep_brief

    async def generate_mock_question(
        self,
        *,
        db: Session,
        session_obj: InterviewSession,
        focus: str | None = None,
        difficulty: str = "default",
        parent_question_id: str | None = None,
    ) -> tuple[Question, str]:
        """Generate a comprehensive Resume + JD + Portfolio grounded interview question."""
        requested_diff = (difficulty or "default").strip().lower()
        if requested_diff == "moderate":
            requested_diff = "medium"
        elif requested_diff == "hard":
            requested_diff = "difficult"
        elif requested_diff not in ("default", "easy", "medium", "difficult"):
            requested_diff = "default"

        asked_rows = list(
            db.scalars(
                select(Question)
                .where(Question.session_id == session_obj.id)
                .order_by(Question.created_at.asc())
            ).all()
        )
        parent_q = db.get(Question, parent_question_id) if parent_question_id else None
        dossier = self._gather_candidate_dossier(db)

        parts: list[str] = [
            f"Target Role: {session_obj.role_title or 'Principal AI Architect'}",
            f"Company: {session_obj.company or 'Not specified'}",
            f"Requested Difficulty Mode: {requested_diff}",
            f"Questions Already Asked ({len(asked_rows)}):",
        ]
        if asked_rows:
            parts.append("\n".join(f"- ({q.category}) {q.question_text}" for q in asked_rows[-12:]))
        else:
            parts.append("- None yet (opening question — anchor specifically to Resume + JD)")

        parts.append(dossier)

        if parent_q:
            last_ans = db.scalar(
                select(AnswerSuggestion)
                .where(AnswerSuggestion.question_id == parent_q.id)
                .order_by(AnswerSuggestion.created_at.desc())
                .limit(1)
            )
            parts.append(f"Parent Question to Follow Up On:\n{parent_q.question_text}")
            if last_ans and isinstance(last_ans.structured_json, dict):
                cand = last_ans.structured_json.get("candidate_answer")
                missed = last_ans.structured_json.get("missed_points")
                suggested_fu = last_ans.structured_json.get("follow_up_question")
                if cand:
                    parts.append(f"Candidate's Prior Spoken Answer:\n{cand}")
                if missed:
                    parts.append(f"Identified Gaps:\n{missed}")
                if suggested_fu:
                    parts.append(f"Coach Suggested Follow-up Direction:\n{suggested_fu}")

        instructions = build_mock_question_instructions(
            session_type=session_obj.session_type,
            role_title=session_obj.role_title,
            company=session_obj.company,
            focus=focus,
            is_follow_up=bool(parent_q),
            difficulty=requested_diff,
        )
        model = get_setting_str(db, "openai_responses_model", settings.openai_responses_model)
        raw_json, usage = await self.openai_client.create_response(
            db=db,
            instructions=instructions,
            input_text="\n\n".join(parts),
            model=model,
            temperature=0.4,
            max_output_tokens=550,
        )
        record_model_usage(
            db,
            operation="mock_question",
            model=usage["model"],
            session_id=session_obj.id,
            input_tokens=usage["input_tokens"],
            output_tokens=usage["output_tokens"],
            total_tokens=usage["total_tokens"],
            latency_ms=usage["latency_ms"],
            status="ok",
        )

        parsed = self._parse_json_payload(raw_json)
        if not parsed:
            cleaned = raw_json.strip()
            parsed = {
                "question_text": (cleaned.splitlines()[0].strip() if cleaned else "")
                or "In Sherlook AI on Azure App Service, why did you pair Azure AI Search with PostgreSQL and how would you govern latency?",
                "category": focus if focus in ("technical", "coding", "system_design", "hr") else "technical",
                "subcategory": "architecture_deep_dive",
                "difficulty": requested_diff if requested_diff != "default" else "medium",
                "source_basis": "Candidate Resume & Portfolio",
                "expected_concepts": [],
                "interviewer_note": "Generated from candidate dossier.",
            }

        q_text = str(parsed.get("question_text", "")).strip()
        if not q_text:
            q_text = "In FleetPulse Nexus, why do you separate Amazon SageMaker RUL scoring from LangGraph agent orchestration?"

        raw_cat = str(parsed.get("category", "technical")).lower()
        category = raw_cat if raw_cat in ("hr", "technical", "coding", "system_design") else "technical"
        subcategory = str(parsed.get("subcategory", "") or "mock_practice")
        q_diff = (
            requested_diff
            if requested_diff in ("easy", "medium", "difficult")
            else self._normalize_difficulty(parsed.get("difficulty"))
        )
        basis = str(parsed.get("source_basis", "") or "").strip()
        expected = [str(c) for c in parsed.get("expected_concepts", []) if str(c).strip()]
        note = str(parsed.get("interviewer_note", "") or "")

        question = Question(
            session_id=session_obj.id,
            question_text=q_text,
            normalized_hash=question_hash(f"{q_text}:{len(asked_rows)}"),
            category=category,
            subcategory=subcategory,
            is_follow_up=bool(parent_q),
            parent_question_id=parent_q.id if parent_q else None,
            context_summary=self._format_question_context(
                difficulty=q_diff,
                basis=basis,
                expected=expected,
                note=note,
            ),
            confidence=0.92,
            status="classified",
        )
        db.add(question)
        db.commit()
        db.refresh(question)
        return question, (basis or note)

    async def evaluate_candidate_answer_stream(
        self,
        *,
        db: Session,
        question: Question,
        candidate_answer: str,
        emit_event,
    ) -> AnswerSuggestion:
        """Evaluate candidate's spoken/written mock response via LangGraph + Responses API."""
        compiled = self._build_eval_graph(db)
        eval_state: InterviewAgentState = await compiled.ainvoke(
            {
                "session_id": question.session_id,
                "question_id": question.id,
                "question_text": question.question_text,
                "category": question.category,
                "subcategory": question.subcategory,
                "context_summary": question.context_summary,
                "prompt_input": candidate_answer,
            }
        )
        model = get_setting_str(db, "openai_responses_model", settings.openai_responses_model)

        def _finalize(full_text: str) -> tuple[dict[str, Any], str, float]:
            structured = parse_evaluation_markdown(full_text, candidate_answer=candidate_answer)
            overall_score = float(structured.get("overall_score", 70.0))
            conf_score = round(max(0.0, min(1.0, overall_score / 100.0)), 3)
            conf_label = "high" if overall_score >= 80 else "medium" if overall_score >= 60 else "low"
            return structured, conf_label, conf_score

        return await self._stream_to_answer(
            db=db,
            question=question,
            engine="mock_eval",
            model=model,
            instructions=eval_state["instructions"],
            prompt_input=eval_state["prompt_input"],
            evidence_refs=eval_state.get("evidence_refs", []),
            operation="mock_evaluation",
            temperature=0.2,
            error_code="OPENAI_EVAL_ERROR",
            emit_event=emit_event,
            initial_confidence=("medium", 0.5),
            finalize_structured=_finalize,
        )
