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
