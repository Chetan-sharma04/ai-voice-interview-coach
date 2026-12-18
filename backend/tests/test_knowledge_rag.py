"""Tests for PDF/DOCX extraction, resume/JD metadata, ChromaDB indexing, reindex, and delete."""

from __future__ import annotations

import io
from unittest.mock import AsyncMock

import docx
import pymupdf
from app.sessions.manager import services
from fastapi.testclient import TestClient


def _make_sample_pdf_bytes() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text(
        (72, 72),
        "Summary\nPrincipal AI Architect specializing in LangGraph, FastAPI, Azure OpenAI, and RAG.\n"
        "Experience\nLed Sherlook AI procurement intelligence and FleetPulse Nexus predictive uptime.",
    )
    data = doc.tobytes()
    doc.close()
    return data


def _make_sample_docx_bytes() -> bytes:
    d = docx.Document()
    d.add_paragraph("Principal AI Architect - Job Description")
    d.add_paragraph("- Design scalable multi-agent LangGraph systems with Python and FastAPI.")
    d.add_paragraph("- Deploy production RAG pipelines on AWS or Azure with OpenTelemetry.")
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def test_pdf_docx_upload_search_reindex_delete(client: TestClient, monkeypatch) -> None:
    # Mock OpenAI embedding calls with deterministic 8-dim vectors
    async def _fake_embeddings(texts, **_kwargs):
        vecs = [[float((i + 1) % 5 + 0.1) for _ in range(8)] for i, _ in enumerate(texts)]
        return vecs, {"model": "text-embedding-3-small", "input_tokens": 12, "total_tokens": 12, "latency_ms": 5}

    monkeypatch.setattr(services.rag_store.openai_client, "create_embeddings", AsyncMock(side_effect=_fake_embeddings))

    # 1. Upload Resume PDF
    pdf_bytes = _make_sample_pdf_bytes()
    res_pdf = client.post(
        "/api/knowledge/upload",
        files={"file": ("resume.pdf", pdf_bytes, "application/pdf")},
        data={"doc_category": "resume", "title": "Candidate Resume"},
    )
    assert res_pdf.status_code == 201, res_pdf.text
    pdf_doc = res_pdf.json()
    assert pdf_doc["file_type"] == "pdf"
    assert pdf_doc["doc_category"] == "resume"
    assert pdf_doc["chunk_count"] >= 1
    assert "LangGraph" in pdf_doc["extracted_metadata_json"]["skills_detected"]

    # 2. Upload JD DOCX
    docx_bytes = _make_sample_docx_bytes()
    res_docx = client.post(
        "/api/knowledge/upload",
        files={"file": ("target_jd.docx", docx_bytes, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
        data={"doc_category": "job_description", "title": "Target JD"},
    )
    assert res_docx.status_code == 201, res_docx.text
    docx_doc = res_docx.json()
    assert docx_doc["file_type"] == "docx"
    assert docx_doc["extracted_metadata_json"]["document_kind"] == "job_description"

    # 3. Search across knowledge + seeded profiles
    res_search = client.post(
        "/api/knowledge/search",
        json={"query": "Sherlook AI procurement Azure OpenAI", "top_k": 5},
    )
    assert res_search.status_code == 200
    hits = res_search.json()
    assert any(h["title"] == "Sherlook AI" for h in hits)

    # 4. Reindex document
    res_reindex = client.post(f"/api/knowledge/documents/{pdf_doc['id']}/reindex")
    assert res_reindex.status_code == 200
    assert res_reindex.json()["index_status"] == "indexed"

    # 5. Delete document
    res_del = client.delete(f"/api/knowledge/documents/{pdf_doc['id']}")
    assert res_del.status_code == 204
    docs = client.get("/api/knowledge/documents").json()
    assert all(d["id"] != pdf_doc["id"] for d in docs)


def test_project_profile_crud(client: TestClient) -> None:
    res = client.get("/api/knowledge/profiles")
    assert res.status_code == 200
    profiles = res.json()
    assert len(profiles) == 6

    sherlook = next(p for p in profiles if p["name"] == "Sherlook AI")
    updated_payload = {
        "name": sherlook["name"],
        "domain": sherlook["domain"],
        "cloud_platform": sherlook["cloud_platform"],
        "business_problem": sherlook["business_problem"],
        "implemented_architecture_json": sherlook["implemented_architecture_json"],
        "proposed_architecture_json": sherlook["proposed_architecture_json"],
        "main_workflow_json": sherlook["main_workflow_json"],
        "interview_focus_json": [*sherlook["interview_focus_json"], "Cost controls"],
        "source_accuracy_notes": sherlook["source_accuracy_notes"],
    }
    res_upd = client.put(f"/api/knowledge/profiles/{sherlook['id']}", json=updated_payload)
    assert res_upd.status_code == 200
    assert "Cost controls" in res_upd.json()["interview_focus_json"]
