"""REST API routes for Knowledge Base ingestion, RAG search, and seeded Project Profiles."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.entities import KnowledgeDocument, ProjectProfile
from app.schemas.knowledge import (
    KnowledgeDocumentOut,
    KnowledgeSearchRequest,
    KnowledgeUploadOut,
    ProjectExtractionResponse,
    ProjectProfileCreateUpdate,
    ProjectProfileOut,
    RetrievalHit,
)
from app.sessions.manager import services

router = APIRouter(prefix="/api/knowledge", tags=["knowledge"])

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".md", ".markdown", ".txt"}


@router.post("/upload", response_model=KnowledgeUploadOut, status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(...),
    doc_category: str = Form("general"),
    title: str | None = Form(None),
    db: Session = Depends(get_db),
) -> KnowledgeUploadOut:
    filename = file.filename or "document.txt"
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file type '{ext}'. Allowed: PDF, DOCX, MD, TXT.",
        )
    if doc_category not in ("resume", "job_description", "project", "general"):
        raise HTTPException(status_code=400, detail="Invalid doc_category")

    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")

    try:
        doc = await services.knowledge.ingest_uploaded_file(
            db=db,
            filename=filename,
            raw_bytes=raw_bytes,
            doc_category=doc_category,
            title=title,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    extracted_names: list[str] = []
    extraction_status: str | None = None
    if doc_category in ("resume", "project"):
        profiles, extraction_status = await services.knowledge.extract_projects_from_document(
            db, doc.id
        )
        extracted_names = [p.name for p in profiles]

    return KnowledgeUploadOut.model_validate(doc).model_copy(
        update={
            "extracted_projects_count": len(extracted_names),
            "extracted_project_names": extracted_names,
            "project_extraction_status": extraction_status,
        }
    )


@router.post("/documents/{document_id}/extract-projects", response_model=ProjectExtractionResponse)
async def extract_projects_from_document(
    document_id: str, db: Session = Depends(get_db)
) -> ProjectExtractionResponse:
    try:
        profiles, extraction_status = await services.knowledge.extract_projects_from_document(
            db, document_id
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    return ProjectExtractionResponse(
        document_id=document_id,
        status=extraction_status,
        extracted_projects_count=len(profiles),
        extracted_project_names=[p.name for p in profiles],
        profiles=[ProjectProfileOut.model_validate(p) for p in profiles],
    )


@router.get("/documents", response_model=list[KnowledgeDocumentOut])
def list_documents(db: Session = Depends(get_db)) -> list[KnowledgeDocument]:
    return services.knowledge.list_documents(db)


@router.post("/documents/{document_id}/reindex", response_model=KnowledgeDocumentOut)
async def reindex_document(
    document_id: str, db: Session = Depends(get_db)
) -> KnowledgeDocument:
    try:
        return await services.knowledge.reindex_document(db, document_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.delete("/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(document_id: str, db: Session = Depends(get_db)) -> None:
    try:
        services.knowledge.delete_document(db, document_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/reindex-all")
async def reindex_all(db: Session = Depends(get_db)) -> dict[str, int]:
    return await services.knowledge.reindex_all(db)


@router.post("/search", response_model=list[RetrievalHit])
async def search_knowledge(
    payload: KnowledgeSearchRequest, db: Session = Depends(get_db)
) -> list[RetrievalHit]:
    return await services.knowledge.search(
        db=db,
        query=payload.query,
        top_k=payload.top_k,
        doc_category=payload.doc_category,
    )


@router.get("/profiles", response_model=list[ProjectProfileOut])
def list_profiles(db: Session = Depends(get_db)) -> list[ProjectProfile]:
    return services.knowledge.list_profiles(db)


@router.post("/profiles", response_model=ProjectProfileOut, status_code=status.HTTP_201_CREATED)
async def create_profile(
    payload: ProjectProfileCreateUpdate, db: Session = Depends(get_db)
) -> ProjectProfile:
    return await services.knowledge.create_profile(db, payload)


@router.put("/profiles/{profile_id}", response_model=ProjectProfileOut)
async def update_profile(
    profile_id: str, payload: ProjectProfileCreateUpdate, db: Session = Depends(get_db)
) -> ProjectProfile:
    try:
        return await services.knowledge.update_profile(db, profile_id, payload)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.delete("/profiles/{profile_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_profile(profile_id: str, db: Session = Depends(get_db)) -> None:
    try:
        services.knowledge.delete_profile(db, profile_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
