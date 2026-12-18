"""Question boundary detection, classification, follow-up linking, and deduplication."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.entities import Question, Transcript

_CODING_PATTERNS = re.compile(
    r"\b(python|sql|query|window function|cte|join|algorithm|leetcode|time complexity|space complexity|"
    r"big o|binary search|hash map|linked list|tree|graph|dfs|bfs|dynamic programming|debug|bug|"
    r"stack trace|exception|decorator|generator|async def|dataframe|pandas|write a function|implement a function)\b",
    re.IGNORECASE,
)

_SYSTEM_DESIGN_PATTERNS = re.compile(
    r"\b(system design|design a|architect|architecture|high[- ]level design|hld|scalability|throughput|"
    r"latency|load balancer|sharding|partitioning|kafka|message queue|event[- ]driven|microservices|"
    r"rate limiter|cache|redis|api gateway|multi[- ]region|fault tolerance|distributed|data pipeline)\b",
    re.IGNORECASE,
)

_HR_PATTERNS = re.compile(
    r"\b(tell me about yourself|introduce yourself|walk me through your (?:background|resume|experience|career)|"
    r"tell me about a time|conflict|disagree|disagreement|challenge|mistake|failure|leadership|"
    r"ownership|stakeholder|teamwork|mentor|pressure|deadline|why do you want|strength|weakness|"
    r"behavioral|star method|difficult colleague|handled pushback|proud of|biggest achievement)\b",
    re.IGNORECASE,
)

_INTERROGATIVE_PREFIXES = (
    "what ",
    "why ",
    "how ",
    "when ",
    "where ",
    "which ",
    "who ",
    "can you ",
    "could you ",
    "would you ",
    "will you ",
    "tell me ",
    "walk me through ",
    "explain ",
    "describe ",
    "compare ",
    "design ",
    "write ",
    "implement ",
    "debug ",
    "optimize ",
    "give me ",
    "share an example",
)

_FOLLOW_UP_MARKERS = (
    "why did you",
    "how did you handle",
    "what if",
    "what about",
    "and if",
    "follow up",
    "following up",
    "in that project",
    "in that system",
    "in that architecture",
    "how would you scale that",
    "how would you debug that",
    "can you optimize",
    "elaborate on",
    "tell me more",
    "what trade-offs",
    "what tradeoffs",
)


@dataclass
class DetectedQuestionResult:
    detected: bool
    is_duplicate: bool = False
    question_text: str = ""
    normalized_hash: str = ""
    category: str = "technical"
    subcategory: str | None = None
    engine: str = "answer"
    is_follow_up: bool = False
    parent_question_id: str | None = None
    context_summary: str | None = None
    confidence: float = 0.85


def normalize_question_text(text: str) -> str:
    cleaned = re.sub(r"[^a-z0-9\s]", " ", text.lower())
    return re.sub(r"\s+", " ", cleaned).strip()


def question_hash(text: str) -> str:
    norm = normalize_question_text(text)
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()


def _jaccard_similarity(a: str, b: str) -> float:
    sa = set(normalize_question_text(a).split())
    sb = set(normalize_question_text(b).split())
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def classify_question_text(text: str) -> tuple[str, str | None, str, float]:
    """Classify into (category, subcategory, engine, confidence)."""
    lower = text.lower()

    if _CODING_PATTERNS.search(lower):
        sub = "algorithms"
        if "sql" in lower or "join" in lower or "cte" in lower or "window function" in lower:
            sub = "sql"
        elif "debug" in lower or "bug" in lower or "exception" in lower or "stack trace" in lower:
            sub = "debugging"
        elif "python" in lower or "decorator" in lower or "pandas" in lower or "async" in lower:
            sub = "python"
        return "coding", sub, "coding", 0.90

    if _SYSTEM_DESIGN_PATTERNS.search(lower):
        sub = "distributed_architecture"
        if "rag" in lower or "llm" in lower or "agent" in lower:
            sub = "ai_system_design"
        elif "kafka" in lower or "stream" in lower or "pipeline" in lower:
            sub = "data_streaming_design"
        return "system_design", sub, "system_design", 0.90

    if _HR_PATTERNS.search(lower):
        sub = "ownership"
        if "conflict" in lower or "disagree" in lower or "pushback" in lower:
            sub = "conflict_resolution"
        elif "lead" in lower or "mentor" in lower or "stakeholder" in lower:
            sub = "leadership"
        return "hr", sub, "hr", 0.88

    # Technical architecture / AI / engineering default
    sub = "general_technical"
    if any(k in lower for k in ("rag", "embedding", "vector", "chroma", "faiss", "search")):
        sub = "rag_retrieval"
    elif any(k in lower for k in ("langgraph", "agent", "mcp", "tool calling", "llm")):
        sub = "agentic_ai"
    elif any(k in lower for k in ("azure", "aws", "openshift", "kubernetes", "docker")):
        sub = "cloud_mlops"
    elif any(k in lower for k in ("sherlook", "beetlebot", "fleetpulse", "lastenheft", "ava", "vehicle", "tractor")):
        sub = "project_deep_dive"
    return "technical", sub, "answer", 0.84


def extract_question_candidate(text: str) -> str | None:
    """Detect whether an utterance contains an interview question or prompt boundary."""
    stripped = text.strip()
    if len(stripped.split()) < 3:
        return None

    # Split sentences and pick the question/prompt sentence(s)
    parts = [p.strip() for p in re.split(r"(?<=[?!.])\s+", stripped) if p.strip()]
    question_sentences: list[str] = []
    for part in parts:
        low = part.lower()
        if part.endswith("?") or low.startswith(_INTERROGATIVE_PREFIXES) or (
            _CODING_PATTERNS.search(low)
            or _SYSTEM_DESIGN_PATTERNS.search(low)
            or _HR_PATTERNS.search(low)
        ) and len(part.split()) >= 5:
            question_sentences.append(part)

    if question_sentences:
        return " ".join(question_sentences)
    return None


class QuestionIntelligenceService:
    """Stateful session-aware question boundary, classification, follow-up, and dedup engine."""

    def analyze_utterance(
        self,
        *,
        db: Session,
        session_id: str,
        text: str,
        speaker_label: str = "interviewer",
        force_question: bool = False,
        category_override: str | None = None,
        explicit_parent_id: str | None = None,
    ) -> DetectedQuestionResult:
        if not force_question and speaker_label == "candidate":
            return DetectedQuestionResult(detected=False)

        candidate = text.strip() if force_question else extract_question_candidate(text)
        if not candidate:
            return DetectedQuestionResult(detected=False)

        norm_hash = question_hash(candidate)

        # Check duplicates against existing session questions (last 20)
        recent_questions = list(
            db.scalars(
                select(Question)
                .where(Question.session_id == session_id)
                .order_by(Question.created_at.desc())
                .limit(20)
            ).all()
        )
        for prev in recent_questions:
            if not force_question and (
                prev.normalized_hash == norm_hash
                or _jaccard_similarity(prev.question_text, candidate) >= 0.86
            ):
                return DetectedQuestionResult(
                    detected=True,
                    is_duplicate=True,
                    question_text=candidate,
                    normalized_hash=norm_hash,
                )

        if category_override in ("hr", "technical", "coding", "system_design"):
            category = category_override
            _, sub, _, conf = classify_question_text(candidate)
            engine = "answer" if category == "technical" else category
        else:
            category, sub, engine, conf = classify_question_text(candidate)

        # Follow-up detection + context summary from recent transcripts/questions
        is_follow_up = explicit_parent_id is not None
        parent_id = explicit_parent_id
        lower_cand = candidate.lower()

        if not is_follow_up and recent_questions:
            latest_q = recent_questions[0]
            if any(marker in lower_cand for marker in _FOLLOW_UP_MARKERS) or (
                len(candidate.split()) <= 12
                and any(pron in lower_cand.split() for pron in ("that", "it", "those", "this", "them"))
            ) or _jaccard_similarity(latest_q.question_text, candidate) >= 0.32 and len(recent_questions) > 0:
                is_follow_up = True
                parent_id = latest_q.id

        # Rolling conversation context summary
        recent_turns = list(
            db.scalars(
                select(Transcript)
                .where(Transcript.session_id == session_id, Transcript.is_final.is_(True))
                .order_by(Transcript.created_at.desc())
                .limit(6)
            ).all()
        )
        context_lines = [
            f"{t.speaker_label}: {t.text}" for t in reversed(recent_turns)
        ]
        if is_follow_up and parent_id:
            parent_q = next((q for q in recent_questions if q.id == parent_id), None)
            if parent_q:
                context_lines.insert(0, f"Previous question: {parent_q.question_text}")

        return DetectedQuestionResult(
            detected=True,
            is_duplicate=False,
            question_text=candidate,
            normalized_hash=norm_hash,
            category=category,
            subcategory=sub,
            engine=engine,
            is_follow_up=is_follow_up,
            parent_question_id=parent_id,
            context_summary="\n".join(context_lines) if context_lines else None,
            confidence=conf,
        )
