"""Section-aware overlapping text chunker for RAG indexing."""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.knowledge.extractors import ExtractedPage


@dataclass
class TextChunk:
    chunk_index: int
    content: str
    section_title: str | None
    page_number: int | None
    token_estimate: int


_HEADING_RE = re.compile(r"^(?:#{1,4}\s+.+|[A-Z][A-Za-z0-9 &/\-]{2,55}:?)$")


def chunk_pages(
    pages: list[ExtractedPage],
    *,
    max_chars: int = 900,
    overlap_chars: int = 150,
) -> list[TextChunk]:
    """Split extracted pages into clean overlapping chunks with section metadata."""
    chunks: list[TextChunk] = []
    chunk_idx = 0
    current_section: str | None = None

    for page in pages:
        paragraphs = [p.strip() for p in re.split(r"\n{2,}", page.text) if p.strip()]
        buffer = ""

        for para in paragraphs:
            first_line = para.splitlines()[0].strip()
            if len(first_line) <= 72 and _HEADING_RE.match(first_line):
                current_section = first_line.lstrip("# ").rstrip(":")

            if len(para) > max_chars:
                if buffer:
                    chunks.append(
                        TextChunk(
                            chunk_index=chunk_idx,
                            content=buffer.strip(),
                            section_title=current_section,
                            page_number=page.page_number,
                            token_estimate=max(1, len(buffer) // 4),
                        )
                    )
                    chunk_idx += 1
                    buffer = ""

                step = max(200, max_chars - overlap_chars)
                for start in range(0, len(para), step):
                    part = para[start : start + max_chars].strip()
                    if part:
                        chunks.append(
                            TextChunk(
                                chunk_index=chunk_idx,
                                content=part,
                                section_title=current_section,
                                page_number=page.page_number,
                                token_estimate=max(1, len(part) // 4),
                            )
                        )
                        chunk_idx += 1
                continue

            candidate = f"{buffer}\n\n{para}".strip() if buffer else para
            if len(candidate) <= max_chars:
                buffer = candidate
            else:
                if buffer:
                    chunks.append(
                        TextChunk(
                            chunk_index=chunk_idx,
                            content=buffer.strip(),
                            section_title=current_section,
                            page_number=page.page_number,
                            token_estimate=max(1, len(buffer) // 4),
                        )
                    )
                    chunk_idx += 1
                tail = buffer[-overlap_chars:].strip() if overlap_chars > 0 and buffer else ""
                buffer = f"{tail}\n\n{para}".strip() if tail else para

        if buffer.strip():
            chunks.append(
                TextChunk(
                    chunk_index=chunk_idx,
                    content=buffer.strip(),
                    section_title=current_section,
                    page_number=page.page_number,
                    token_estimate=max(1, len(buffer) // 4),
                )
            )
            chunk_idx += 1

    return chunks
