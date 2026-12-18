"""Tests for question boundary detection, classification, follow-ups, and deduplication."""

from __future__ import annotations

from app.intelligence.detector import QuestionIntelligenceService
from app.models.entities import InterviewSession, Question
from sqlalchemy.orm import Session


def test_question_classification_and_deduplication(isolated_env: Session) -> None:
    sess = InterviewSession(title="Mock Interview", session_type="mixed")
    isolated_env.add(sess)
    isolated_env.commit()
    isolated_env.refresh(sess)

    intel = QuestionIntelligenceService()

    # 1. Coding question
    q1 = intel.analyze_utterance(
        db=isolated_env,
        session_id=sess.id,
        text="Can you write a Python function using a sliding window and explain its time complexity?",
        speaker_label="interviewer",
    )
    assert q1.detected is True
    assert q1.category == "coding"
    assert q1.engine == "coding"
    isolated_env.add(
        Question(
            session_id=sess.id,
            question_text=q1.question_text,
            normalized_hash=q1.normalized_hash,
            category=q1.category,
            subcategory=q1.subcategory,
        )
    )
    isolated_env.commit()

    # 2. Duplicate suppression
    dup = intel.analyze_utterance(
        db=isolated_env,
        session_id=sess.id,
        text="Can you write a Python function using a sliding window and explain its time complexity?",
        speaker_label="interviewer",
    )
    assert dup.detected is True
    assert dup.is_duplicate is True

    # 3. System design question
    q2 = intel.analyze_utterance(
        db=isolated_env,
        session_id=sess.id,
        text="How would you design a scalable multi-region RAG microservices architecture with Kafka and Redis?",
        speaker_label="interviewer",
    )
    assert q2.detected is True
    assert q2.category == "system_design"
    assert q2.engine == "system_design"

    # 4. HR behavioral question + intro
    q_intro = intel.analyze_utterance(
        db=isolated_env,
        session_id=sess.id,
        text="Tell me about yourself.",
        speaker_label="interviewer",
    )
    assert q_intro.detected is True
    assert q_intro.category == "hr"

    q3 = intel.analyze_utterance(
        db=isolated_env,
        session_id=sess.id,
        text="Tell me about a time you resolved a conflict with a difficult stakeholder under tight deadlines.",
        speaker_label="interviewer",
    )
    assert q3.detected is True
    assert q3.category == "hr"
    assert q3.engine == "hr"

    # 5. Follow-up linking
    isolated_env.add(
        Question(
            session_id=sess.id,
            question_text=q2.question_text,
            normalized_hash=q2.normalized_hash,
            category=q2.category,
            subcategory=q2.subcategory,
        )
    )
    isolated_env.commit()
    follow = intel.analyze_utterance(
        db=isolated_env,
        session_id=sess.id,
        text="What if traffic spikes 10x in that architecture?",
        speaker_label="interviewer",
    )
    assert follow.detected is True
    assert follow.is_follow_up is True
    assert follow.parent_question_id is not None
