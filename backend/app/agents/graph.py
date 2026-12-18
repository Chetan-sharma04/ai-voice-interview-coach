"""LangGraph StateGraph orchestrating question analysis, RAG retrieval, and streamed OpenAI Responses."""

from __future__ import annotations

import asyncio
import time
from typing import Any, TypedDict

from langgraph.graph import END, StateGraph
from sqlalchemy.orm import Session

from app.agents.parser import compute_retrieval_confidence, parse_structured_sections
from app.agents.prompts import build_instructions
from app.config import settings
from app.llm.openai_client import (
    GenerationCancelledError,
    OpenAINotConfiguredError,
    OpenAIResponsesClient,
    get_setting_str,
    record_model_usage,
)
from app.models.entities import AnswerSuggestion, Question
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


class InterviewCopilotOrchestrator:
    """LangGraph workflow + streaming OpenAI Responses executor with cancellation registry."""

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
            from sqlalchemy import select as sa_select

            from app.models.entities import KnowledgeChunk, KnowledgeDocument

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
                # Guarantee full verified resume chunks are attached for intro/background answers
                resume_rows = db.execute(
                    sa_select(KnowledgeChunk, KnowledgeDocument)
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
                # For technical/system_design questions, also ensure top matching project profiles
                # and resume summary context are available so answers carry real architect proof.
                prof_hits = await orchestrator.rag_store.search(
                    query=query, db=db, top_k=2, doc_category="project"
                )
                seen_cids = {h.chunk_id for h in hits}
                for ph in prof_hits:
                    if ph.chunk_id not in seen_cids:
                        hits.append(ph)
                        seen_cids.add(ph.chunk_id)
                hits = hits[:6]

            scores = [h.similarity_score for h in hits]
            conf_label, conf_score = compute_retrieval_confidence(scores)
            refs = [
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
            return {
                "evidence_hits": [h.model_dump() for h in hits],
                "evidence_refs": refs,
                "confidence": conf_label,
                "confidence_score": conf_score,
            }

        async def compose_prompt(state: InterviewAgentState) -> InterviewAgentState:
            engine = state.get("engine", "answer")
            sub = state.get("coding_language") or state.get("subcategory")
            instructions = build_instructions(
                engine, subcategory=sub, question_text=state["question_text"]
            )

            evidence_blocks: list[str] = []
            for idx, hit in enumerate(state.get("evidence_hits", []), start=1):
                evidence_blocks.append(
                    f"[Evidence {idx} | {hit.get('title')} ({hit.get('doc_category')}) | "
                    f"score={hit.get('similarity_score')}]\n{hit.get('content')}"
                )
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

        # pyrefly: ignore[bad-specialization]
        builder = StateGraph(InterviewAgentState)
        builder.add_node("prepare_route", prepare_route)
        builder.add_node("retrieve_evidence", retrieve_evidence)
        builder.add_node("compose_prompt", compose_prompt)
        builder.set_entry_point("prepare_route")
        builder.add_edge("prepare_route", "retrieve_evidence")
        builder.add_edge("retrieve_evidence", "compose_prompt")
        builder.add_edge("compose_prompt", END)
        return builder.compile()

    async def generate_answer_stream(
        self,
        *,
        db: Session,
        question: Question,
        emit_event,
        coding_language: str | None = None,
    ) -> AnswerSuggestion:
        """Run LangGraph planning/RAG, stream Responses API deltas, and persist suggestion."""
        # Cancel any prior in-flight generation in this session cleanly
        self.cancel_session_generation(question.session_id)
        cancel_event = asyncio.Event()
        self._cancel_events[question.session_id] = cancel_event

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
        evidence_refs = plan_state.get("evidence_refs", [])
        confidence = plan_state.get("confidence", "medium")
        confidence_score = float(plan_state.get("confidence_score", 0.5))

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
            confidence=confidence,
            confidence_score=confidence_score,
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
                instructions=plan_state["instructions"],
                input_text=plan_state["prompt_input"],
                model=model,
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
                else:
                    full_text = chunk.full_text or accumulated
                    structured = parse_structured_sections(full_text, engine=engine)
                    answer.full_markdown = full_text
                    answer.direct_answer = structured.get("direct_answer", "")
                    answer.structured_json = structured
                    answer.status = "completed"
                    answer.latency_ms = chunk.latency_ms or int((time.monotonic() - t0) * 1000)
                    question.status = "answered"
                    db.commit()
                    db.refresh(answer)

                    usage_row = record_model_usage(
                        db,
                        operation="responses",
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
                                confidence=confidence,  # type: ignore[arg-type]
                                confidence_score=confidence_score,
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
                        message="Answer generation was cancelled.",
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
                operation="responses",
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
                        code="OPENAI_RESPONSE_ERROR",
                        message=f"OpenAI response generation failed: {exc}",
                    ),
                )
            )
            return answer
        finally:
            if self._cancel_events.get(question.session_id) is cancel_event:
                self._cancel_events.pop(question.session_id, None)

    async def generate_vision_answer_stream(
        self,
        *,
        db: Session,
        question: Question,
        image_b64: str,
        prompt_hint: str,
        emit_event,
    ) -> AnswerSuggestion:
        """Analyze a user-captured screen image via OpenAI Responses API multimodal input."""
        self.cancel_session_generation(question.session_id)
        cancel_event = asyncio.Event()
        self._cancel_events[question.session_id] = cancel_event

        model = get_setting_str(db, "openai_responses_model", settings.openai_responses_model)
        instructions = build_instructions("coding", question_text=prompt_hint)
        instructions += (
            "\n\nYou are inspecting a screenshot captured by the user during an interview or "
            "coding assessment. First briefly state the exact question/problem visible on screen, "
            "then provide the complete optimal solution, explanation, complexity, and edge cases."
        )

        question.status = "answering"
        answer = AnswerSuggestion(
            session_id=question.session_id,
            question_id=question.id,
            engine="coding",
            model=model,
            direct_answer="",
            full_markdown="",
            structured_json={"engine": "coding", "sections": {}},
            evidence_refs_json=[],
            confidence="high",
            confidence_score=0.88,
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
                    engine="coding",
                    model=model,
                ),
            )
        )

        multimodal_input = [
            {
                "role": "user",
                "content": [
                    {
                        "type": "input_text",
                        "text": prompt_hint
                        or "Read the coding, SQL, or technical question shown in this screen capture and provide a clear, complete solution.",
                    },
                    {
                        "type": "input_image",
                        "image_url": f"data:image/png;base64,{image_b64}",
                        "detail": "high",
                    },
                ],
            }
        ]

        t0 = time.monotonic()
        accumulated = ""
        try:
            async for chunk in self.openai_client.stream_response(
                db=db,
                instructions=instructions,
                input_text=multimodal_input,
                model=model,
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
                else:
                    full_text = chunk.full_text or accumulated
                    structured = parse_structured_sections(full_text, engine="coding")
                    answer.full_markdown = full_text
                    answer.direct_answer = structured.get("direct_answer", "")
                    answer.structured_json = structured
                    answer.status = "completed"
                    answer.latency_ms = chunk.latency_ms or int((time.monotonic() - t0) * 1000)
                    question.status = "answered"
                    db.commit()
                    db.refresh(answer)

                    usage_row = record_model_usage(
                        db,
                        operation="responses_vision",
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
                                engine="coding",
                                model=model,
                                direct_answer=answer.direct_answer or "",
                                full_markdown=answer.full_markdown,
                                structured_json=structured,
                                evidence_refs=[],
                                confidence="high",
                                confidence_score=0.88,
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
        except Exception as exc:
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
                        code="VISION_RESPONSE_ERROR",
                        message=f"Screen analysis failed: {exc}",
                    ),
                )
            )
            return answer
        finally:
            if self._cancel_events.get(question.session_id) is cancel_event:
                self._cancel_events.pop(question.session_id, None)
