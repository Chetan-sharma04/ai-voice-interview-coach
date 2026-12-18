"""Document extraction (PyMuPDF, python-docx, Markdown/Text) and Resume/JD metadata parsing."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import docx
import pymupdf


@dataclass
class ExtractedPage:
    page_number: int | None
    text: str


@dataclass
class ExtractedDocument:
    full_text: str
    pages: list[ExtractedPage]
    content_hash: str
    metadata: dict[str, Any]


KNOWN_TECH_TERMS = [
    "Python",
    "FastAPI",
    "Django",
    "Flask",
    "TypeScript",
    "JavaScript",
    "React",
    "Next.js",
    "Node.js",
    "Go",
    "Java",
    "Spring Boot",
    "Rust",
    "C++",
    "LangGraph",
    "LangChain",
    "OpenAI",
    "Azure OpenAI",
    "Azure",
    "Azure AI Search",
    "Azure Functions",
    "AWS",
    "IoT Core",
    "ECS",
    "EKS",
    "SageMaker",
    "Bedrock",
    "Lambda",
    "RDS",
    "GCP",
    "Vertex AI",
    "PostgreSQL",
    "MySQL",
    "MongoDB",
    "Redis",
    "SQLite",
    "ChromaDB",
    "FAISS",
    "Pinecone",
    "pgvector",
    "Elasticsearch",
    "DocumentDB",
    "Kafka",
    "RabbitMQ",
    "Snowflake",
    "Spark",
    "Airflow",
    "OpenShift",
    "Kubernetes",
    "Docker",
    "Terraform",
    "GraphQL",
    "gRPC",
    "Pydantic",
    "PyTorch",
    "TensorFlow",
    "Scikit-learn",
    "Hugging Face",
    "PyMuPDF",
    "OpenTelemetry",
    "Prometheus",
    "Grafana",
    "Langfuse",
    "SQL",
    "RAG",
    "MCP",
]


def _extract_matching_terms(text: str) -> list[str]:
    lower = text.lower()
    found: list[str] = []
    for term in KNOWN_TECH_TERMS:
        if re.search(rf"\b{re.escape(term.lower())}\b", lower):
            found.append(term)
    return found


def extract_resume_metadata(text: str) -> dict[str, Any]:
    """Extract structured summary, skills, experience sections, and projects from resume text."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    headings = [
        line
        for line in lines
        if len(line) < 80
        and any(
            kw in line.lower()
            for kw in ("experience", "skills", "summary", "education", "projects", "certification")
        )
    ]
    email_match = re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", text)
    return {
        "document_kind": "resume",
        "skills_detected": _extract_matching_terms(text),
        "sections_detected": headings[:20],
        "email_detected": email_match.group(0) if email_match else None,
        "line_count": len(lines),
        "word_count": len(text.split()),
    }


def extract_jd_metadata(text: str) -> dict[str, Any]:
    """Extract role focus, required technologies, and responsibilities from a job description."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    role_guess = lines[0][:120] if lines else "Target Role"
    responsibilities = [
        line.lstrip("-*• ").strip()
        for line in lines
        if line.startswith(("-", "*", "•")) and len(line) > 15
    ][:12]
    return {
        "document_kind": "job_description",
        "inferred_role": role_guess,
        "required_skills": _extract_matching_terms(text),
        "key_points": responsibilities,
        "word_count": len(text.split()),
    }


def extract_document(file_path: Path, doc_category: str = "general") -> ExtractedDocument:
    """Extract text and structured metadata from PDF, DOCX, Markdown, or TXT files."""
    suffix = file_path.suffix.lower()
    raw_bytes = file_path.read_bytes()
    content_hash = hashlib.sha256(raw_bytes).hexdigest()

    pages: list[ExtractedPage] = []
    if suffix == ".pdf":
        with pymupdf.open(stream=raw_bytes, filetype="pdf") as pdf:
            for idx, page in enumerate(pdf, start=1):
                txt = page.get_text("text") or ""
                if txt.strip():
                    pages.append(ExtractedPage(page_number=idx, text=txt.strip()))
    elif suffix == ".docx":
        document = docx.Document(str(file_path))
        blocks: list[str] = []
        for para in document.paragraphs:
            if para.text.strip():
                blocks.append(para.text.strip())
        for table in document.tables:
            for row in table.rows:
                row_text = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
                if row_text:
                    blocks.append(row_text)
        pages.append(ExtractedPage(page_number=1, text="\n".join(blocks)))
    elif suffix in (".md", ".markdown", ".txt"):
        decoded = raw_bytes.decode("utf-8", errors="replace")
        pages.append(ExtractedPage(page_number=None, text=decoded.strip()))
    else:
        raise ValueError(f"Unsupported file format '{suffix}'. Supported: .pdf, .docx, .md, .txt")

    full_text = "\n\n".join(p.text for p in pages if p.text).strip()
    if not full_text:
        raise ValueError(f"No extractable text found in {file_path.name}")

    if doc_category == "resume":
        metadata = extract_resume_metadata(full_text)
    elif doc_category == "job_description":
        metadata = extract_jd_metadata(full_text)
    else:
        metadata = {
            "document_kind": doc_category,
            "skills_detected": _extract_matching_terms(full_text),
            "page_count": len(pages),
            "word_count": len(full_text.split()),
        }

    return ExtractedDocument(
        full_text=full_text,
        pages=pages,
        content_hash=content_hash,
        metadata=metadata,
    )
