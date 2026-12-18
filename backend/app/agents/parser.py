"""Parser converting structured Markdown sections into typed UI dictionaries."""

from __future__ import annotations

import re
from typing import Any

_SECTION_RE = re.compile(r"^##\s+(.+?)\s*$", re.MULTILINE)
_CODE_BLOCK_RE = re.compile(r"```([a-zA-Z0-9_-]*)\n(.*?)```", re.DOTALL)


def parse_structured_sections(markdown_text: str, engine: str) -> dict[str, Any]:
    """Extract optional level-2 sections, direct first sentence/paragraph, code blocks, and Mermaid diagrams."""
    matches = list(_SECTION_RE.finditer(markdown_text))
    sections: dict[str, str] = {}

    if matches:
        for i, m in enumerate(matches):
            title = m.group(1).strip()
            start = m.end()
            end = matches[i + 1].start() if i + 1 < len(matches) else len(markdown_text)
            sections[title] = markdown_text[start:end].strip()

    # Derive direct answer either from explicit section or first non-code paragraph
    direct_answer = sections.get("Direct Answer", "").strip()
    if not direct_answer:
        paragraphs = [
            p.strip()
            for p in re.split(r"\n{2,}", markdown_text.strip())
            if p.strip() and not p.strip().startswith("```") and not p.strip().startswith("#")
        ]
        direct_answer = paragraphs[0] if paragraphs else ""

    code_blocks: list[dict[str, str]] = []
    mermaid_diagram: str | None = None
    for lang, body in _CODE_BLOCK_RE.findall(markdown_text):
        clean_lang = (lang or "text").strip().lower()
        clean_body = body.strip()
        if clean_lang == "mermaid" and mermaid_diagram is None:
            mermaid_diagram = clean_body
        else:
            code_blocks.append({"language": clean_lang, "code": clean_body})

    return {
        "engine": engine,
        "direct_answer": direct_answer,
        "sections": sections,
        "code_blocks": code_blocks,
        "mermaid_diagram": mermaid_diagram,
    }


def compute_retrieval_confidence(scores: list[float]) -> tuple[str, float]:
    """Derive confidence label and numeric score strictly from retrieval similarity quality."""
    if not scores:
        return "low", 0.28
    top = max(scores)
    avg = sum(scores[:3]) / min(3, len(scores))
    combined = round(min(0.98, 0.65 * top + 0.35 * avg), 3)
    if combined >= 0.72:
        return "high", combined
    if combined >= 0.45:
        return "medium", combined
    return "low", combined


def _extract_bullets(block: str) -> list[str]:
    items: list[str] = []
    for raw in block.splitlines():
        line = raw.strip()
        if line.startswith(("- ", "* ")):
            items.append(line[2:].strip())
    return items


def parse_evaluation_markdown(markdown_text: str, candidate_answer: str = "") -> dict[str, Any]:
    """Parse streamed mock-interview accuracy evaluation & coaching into structured UI metadata."""
    base = parse_structured_sections(markdown_text, engine="mock_eval")
    sections: dict[str, str] = base.get("sections", {})

    # Extract Score: XX/100 from section heading or body
    overall_score = 0.0
    score_heading = next((k for k in sections if k.lower().startswith("score")), "")
    m_overall = re.search(r"score\s*:?\s*(\d{1,3})\s*/\s*100", markdown_text, re.IGNORECASE)
    if m_overall:
        overall_score = float(max(0, min(100, int(m_overall.group(1)))))

    rubric: dict[str, int] = {}
    rubric_map = (
        ("technical_accuracy", r"Technical Accuracy[^:\n]*:[\s*]*(\d{1,2})\s*/\s*25"),
        ("kb_grounding", r"(?:Resume\s*(?:&|and)?\s*JD Grounding|Knowledge Grounding)[^:\n]*:[\s*]*(\d{1,2})\s*/\s*25"),
        ("depth_tradeoffs", r"(?:Architecture\s*(?:&|and)?\s*Trade-?offs|Depth)[^:\n]*:[\s*]*(\d{1,2})\s*/\s*25"),
        ("clarity", r"(?:Communication\s*Clarity|Clarity)[^:\n]*:[\s*]*(\d{1,2})\s*/\s*25"),
    )
    for key, pat in rubric_map:
        m_sub = re.search(pat, markdown_text, re.IGNORECASE)
        if m_sub:
            rubric[key] = max(0, min(25, int(m_sub.group(1))))

    if overall_score == 0.0 and len(rubric) == 4:
        overall_score = float(sum(rubric.values()))
    if overall_score == 0.0 and markdown_text.strip():
        overall_score = 70.0

    m_verdict = re.search(r"\*\*Verdict:?\*\*[\s:]*(.+)", markdown_text, re.IGNORECASE)
    verdict = m_verdict.group(1).strip() if m_verdict else ""
    if not verdict and score_heading:
        lines = [
            ln.strip()
            for ln in sections[score_heading].splitlines()
            if ln.strip() and not ln.strip().startswith("-")
        ]
        verdict = lines[0] if lines else ""
    if not verdict:
        verdict = base.get("direct_answer", "") or f"Evaluated overall accuracy: {int(overall_score)}/100."

    strengths_block = next(
        (v for k, v in sections.items() if "nailed" in k.lower() or "strength" in k.lower()), ""
    )
    missed_block = next(
        (v for k, v in sections.items() if "missed" in k.lower() or "improvement" in k.lower()), ""
    )
    ideal_block = next(
        (v for k, v in sections.items() if "recommended" in k.lower() or "ideal" in k.lower()), ""
    )
    followup_block = next(
        (v for k, v in sections.items() if "follow-up" in k.lower() or "follow up" in k.lower()), ""
    )

    follow_up_q = ""
    if followup_block:
        follow_up_q = " ".join(ln.strip("-* ").strip() for ln in followup_block.splitlines() if ln.strip())

    return {
        **base,
        "mode": "mock_evaluation",
        "direct_answer": verdict,
        "overall_score": round(overall_score, 1),
        "rubric": rubric,
        "strengths": _extract_bullets(strengths_block),
        "missed_points": _extract_bullets(missed_block),
        "ideal_answer": ideal_block.strip(),
        "follow_up_question": follow_up_q,
        "candidate_answer": candidate_answer.strip(),
    }
