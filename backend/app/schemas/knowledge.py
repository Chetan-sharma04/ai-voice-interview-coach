"""Pydantic schemas for knowledge documents, RAG retrieval, and dynamic project profiles."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class KnowledgeDocumentOut(BaseModel):
    id: str
    title: str
    filename: str
    file_type: str
    doc_category: str
    content_hash: str
    extracted_metadata_json: dict[str, Any] | None = None
    chunk_count: int
    index_status: str
    error_message: str | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class KnowledgeUploadOut(KnowledgeDocumentOut):
    extracted_projects_count: int = 0
    extracted_project_names: list[str] = Field(default_factory=list)
    project_extraction_status: str | None = None


class KnowledgeSearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=20)
    doc_category: Literal["resume", "job_description", "project", "general"] | None = None


class RetrievalHit(BaseModel):
    chunk_id: str
    source_type: Literal["document", "project_profile"]
    source_id: str
    title: str
    doc_category: str
    section_title: str | None = None
    content: str
    similarity_score: float
    metadata: dict[str, Any] = Field(default_factory=dict)


class ProjectProfileCreateUpdate(BaseModel):
    slug: str | None = Field(default=None, max_length=128)
    name: str = Field(min_length=1, max_length=255)
    domain: str = Field(min_length=1, max_length=255)
    cloud_platform: str = Field(min_length=1, max_length=128)
    business_problem: str = Field(min_length=1)
    implemented_architecture_json: list[str] = Field(default_factory=list)
    proposed_architecture_json: list[str] = Field(default_factory=list)
    main_workflow_json: list[str] = Field(default_factory=list)
    interview_focus_json: list[str] = Field(default_factory=list)
    source_accuracy_notes: str = ""


class ProjectProfileOut(BaseModel):
    id: str
    slug: str
    name: str
    domain: str
    cloud_platform: str
    business_problem: str
    implemented_architecture_json: list[str]
    proposed_architecture_json: list[str]
    main_workflow_json: list[str]
    interview_focus_json: list[str]
    source_accuracy_notes: str
    is_seeded: bool
    indexed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ProjectExtractionResponse(BaseModel):
    document_id: str
    status: str
    extracted_projects_count: int = 0
    extracted_project_names: list[str] = Field(default_factory=list)
    profiles: list[ProjectProfileOut] = Field(default_factory=list)
