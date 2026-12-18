"""Tests for PDF/DOCX extraction, auto resume-to-project extraction, ChromaDB search, and project CRUD."""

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
        "Summary\nSenior Software Engineer specializing in Python, FastAPI, Kafka, and Cloud APIs.\n"
        "Projects\n"
        "OrderStream Engine: Built event-driven order reconciliation on AWS ECS with PostgreSQL and Kafka.\n"
        "PulseTelemetry: Designed real-time health monitoring pipeline using OpenTelemetry and Grafana.",
    )
    data = doc.tobytes()
    doc.close()
    return data


def _make_sample_docx_bytes() -> bytes:
    d = docx.Document()
    d.add_paragraph("Senior Platform Engineer - Job Description")
    d.add_paragraph("- Design scalable event-driven microservices with Python and FastAPI.")
    d.add_paragraph("- Deploy production pipelines on AWS with OpenTelemetry and PostgreSQL.")
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def test_pdf_docx_upload_auto_extracts_projects_and_supports_search_delete(
    client: TestClient, monkeypatch
) -> None:
    async def _fake_embeddings(texts, **_kwargs):
        vecs = [[float((i + 1) % 5 + 0.1) for _ in range(8)] for i, _ in enumerate(texts)]
        return vecs, {
            "model": "text-embedding-3-small",
            "input_tokens": 12,
            "total_tokens": 12,
            "latency_ms": 5,
        }

    async def _fake_extract_projects(**_kwargs):
        return (
            '{"projects": ['
            '{"name": "OrderStream Engine", "domain": "Event-Driven Order Processing", '
            '"cloud_platform": "AWS ECS", "business_problem": "Process and reconcile enterprise orders asynchronously.", '
            '"implemented_architecture": ["Python FastAPI", "Kafka event streams", "PostgreSQL"], '
            '"proposed_architecture": [], "main_workflow": ["Ingest orders via Kafka", "Persist ACID ledger in PostgreSQL"], '
            '"interview_focus": ["Idempotency", "Kafka partitioning"], '
            '"source_accuracy_notes": "Extracted strictly from uploaded resume."},'
            '{"name": "PulseTelemetry", "domain": "Service Observability", '
            '"cloud_platform": "Kubernetes", "business_problem": "Monitor distributed pipeline health in real time.", '
            '"implemented_architecture": ["OpenTelemetry", "Grafana"], "proposed_architecture": [], '
            '"main_workflow": ["Collect spans", "Alert on latency SLOs"], "interview_focus": ["Trace sampling"], '
            '"source_accuracy_notes": "Extracted strictly from uploaded resume."}'
            "]}",
            {
                "model": "gpt-4o-mini",
                "input_tokens": 150,
                "output_tokens": 120,
                "total_tokens": 270,
                "latency_ms": 30,
            },
        )

    monkeypatch.setattr(
        services.rag_store.openai_client, "create_embeddings", AsyncMock(side_effect=_fake_embeddings)
    )

    # 1. Upload Resume PDF without OpenAI key configured yet -> skips auto-extraction cleanly
    pdf_bytes = _make_sample_pdf_bytes()
    res_no_key = client.post(
        "/api/knowledge/upload",
        files={"file": ("resume.pdf", pdf_bytes, "application/pdf")},
        data={"doc_category": "resume", "title": "Candidate Resume"},
    )
    assert res_no_key.status_code == 201, res_no_key.text
    pdf_doc = res_no_key.json()
    assert pdf_doc["file_type"] == "pdf"
    assert pdf_doc["doc_category"] == "resume"
    assert pdf_doc["chunk_count"] >= 1
    assert "FastAPI" in pdf_doc["extracted_metadata_json"]["skills_detected"]
    assert pdf_doc["project_extraction_status"] == "skipped_no_openai"
    assert client.get("/api/knowledge/profiles").json() == []

    # 2. Configure API key and trigger on-demand project extraction from the uploaded Resume
    client.put("/api/settings", json={"openai_api_key": "sk-test-1234567890abcd"})
    monkeypatch.setattr(
        services.rag_store.openai_client, "create_response", _fake_extract_projects
    )
    ext_res = client.post(f"/api/knowledge/documents/{pdf_doc['id']}/extract-projects")
    assert ext_res.status_code == 200, ext_res.text
    ext_body = ext_res.json()
    assert ext_body["status"] == "extracted"
    assert ext_body["extracted_projects_count"] == 2
    assert set(ext_body["extracted_project_names"]) == {"OrderStream Engine", "PulseTelemetry"}

    # 3. Upload JD DOCX and re-upload Resume with key active (auto-extracts without duplicates)
    docx_bytes = _make_sample_docx_bytes()
    res_docx = client.post(
        "/api/knowledge/upload",
        files={
            "file": (
                "target_jd.docx",
                docx_bytes,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
        data={"doc_category": "job_description", "title": "Target JD"},
    )
    assert res_docx.status_code == 201, res_docx.text
    assert res_docx.json()["extracted_metadata_json"]["document_kind"] == "job_description"

    res_pdf_auto = client.post(
        "/api/knowledge/upload",
        files={"file": ("resume_v2.pdf", pdf_bytes, "application/pdf")},
        data={"doc_category": "resume", "title": "Candidate Resume v2"},
    )
    assert res_pdf_auto.status_code == 201
    assert res_pdf_auto.json()["extracted_projects_count"] == 2
    assert len(client.get("/api/knowledge/profiles").json()) == 2  # idempotent by slug

    # 4. Search across uploaded documents + extracted project profiles
    res_search = client.post(
        "/api/knowledge/search",
        json={"query": "OrderStream Engine AWS ECS Kafka PostgreSQL", "top_k": 5},
    )
    assert res_search.status_code == 200
    hits = res_search.json()
    assert any(h["title"] == "OrderStream Engine" for h in hits)

    # 5. Reindex & delete document
    res_reindex = client.post(f"/api/knowledge/documents/{pdf_doc['id']}/reindex")
    assert res_reindex.status_code == 200
    assert res_reindex.json()["index_status"] == "indexed"

    res_del = client.delete(f"/api/knowledge/documents/{pdf_doc['id']}")
    assert res_del.status_code == 204
    docs = client.get("/api/knowledge/documents").json()
    assert all(d["id"] != pdf_doc["id"] for d in docs)


def test_manual_project_create_update_delete(client: TestClient) -> None:
    assert client.get("/api/knowledge/profiles").json() == []

    create_res = client.post(
        "/api/knowledge/profiles",
        json={
            "name": "Payments Gateway API",
            "domain": "FinTech Checkout",
            "cloud_platform": "AWS EKS",
            "business_problem": "Handle idempotent card authorizations across regions.",
            "implemented_architecture_json": ["Python FastAPI", "PostgreSQL ledger", "Redis locks"],
            "proposed_architecture_json": ["Multi-region active-active failover"],
            "main_workflow_json": ["Validate idempotency key", "Authorize charge", "Record settlement"],
            "interview_focus_json": ["Distributed locking", "Double-charge prevention"],
            "source_accuracy_notes": "Verified production facts from developer resume.",
        },
    )
    assert create_res.status_code == 201, create_res.text
    created = create_res.json()
    assert created["name"] == "Payments Gateway API"
    assert created["is_seeded"] is False

    upd_res = client.put(
        f"/api/knowledge/profiles/{created['id']}",
        json={
            "name": created["name"],
            "domain": created["domain"],
            "cloud_platform": created["cloud_platform"],
            "business_problem": created["business_problem"],
            "implemented_architecture_json": [*created["implemented_architecture_json"], "OpenTelemetry"],
            "proposed_architecture_json": created["proposed_architecture_json"],
            "main_workflow_json": created["main_workflow_json"],
            "interview_focus_json": [*created["interview_focus_json"], "Latency budgets"],
            "source_accuracy_notes": created["source_accuracy_notes"],
        },
    )
    assert upd_res.status_code == 200
    assert "Latency budgets" in upd_res.json()["interview_focus_json"]

    del_res = client.delete(f"/api/knowledge/profiles/{created['id']}")
    assert del_res.status_code == 204
    assert client.get("/api/knowledge/profiles").json() == []
