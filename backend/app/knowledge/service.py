"""Knowledge Base ingestion, re-indexing, deletion, and project profile service."""

from __future__ import annotations

import json
import logging
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.prompts import build_project_extraction_instructions
from app.config import settings
from app.core.security import safe_resolve_within
from app.knowledge.chunker import chunk_pages
from app.knowledge.extractors import ExtractedPage, extract_document
from app.llm.openai_client import OpenAINotConfiguredError, get_setting_str, record_model_usage
from app.models.entities import KnowledgeChunk, KnowledgeDocument, ProjectProfile
from app.rag.chroma_store import ChromaKnowledgeStore
from app.schemas.knowledge import ProjectProfileCreateUpdate, RetrievalHit

logger = logging.getLogger("interview_copilot.knowledge")


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return slug or "project-profile"


def _clean_str_list(values: Any) -> list[str]:
    if not isinstance(values, list):
        return []
    return [str(v).strip() for v in values if str(v).strip()]


def profile_to_indexable_text(profile: ProjectProfile) -> str:
    """Serialize a ProjectProfile preserving implemented vs proposed architecture boundaries."""
    impl = "\n".join(f"- {item}" for item in profile.implemented_architecture_json)
    prop = "\n".join(f"- {item}" for item in profile.proposed_architecture_json)
    wf = "\n".join(f"{i + 1}. {step}" for i, step in enumerate(profile.main_workflow_json))
    focus = ", ".join(profile.interview_focus_json)
    return (
        f"Project: {profile.name}\n"
        f"Domain: {profile.domain}\n"
        f"Cloud Platform: {profile.cloud_platform}\n\n"
        f"Business Problem:\n{profile.business_problem}\n\n"
        f"Implemented & Confirmed Architecture:\n{impl}\n\n"
        f"Proposed / Target Architecture (Not Confirmed Deployed):\n{prop}\n\n"
        f"Main Workflow:\n{wf}\n\n"
        f"Interview Focus: {focus}\n\n"
        f"Source Accuracy Rules:\n{profile.source_accuracy_notes}"
    )


class KnowledgeService:
    """Handles document ingestion, metadata extraction, Chroma indexing, deletion, and profile CRUD."""

    def __init__(self, store: ChromaKnowledgeStore | None = None) -> None:
        self.store = store or ChromaKnowledgeStore()

    async def ingest_uploaded_file(
        self,
        *,
        db: Session,
        filename: str,
        raw_bytes: bytes,
        doc_category: str = "general",
        title: str | None = None,
    ) -> KnowledgeDocument:
        upload_dir = settings.local_data_dir / "knowledge_uploads"
        upload_dir.mkdir(parents=True, exist_ok=True)
        target_path = safe_resolve_within(upload_dir, filename)
        target_path.write_bytes(raw_bytes)
        return await self.ingest_local_path(
            db=db,
            file_path=target_path,
            doc_category=doc_category,
            title=title or Path(filename).stem,
        )

    async def ingest_local_path(
        self,
        *,
        db: Session,
        file_path: Path,
        doc_category: str = "general",
        title: str | None = None,
    ) -> KnowledgeDocument:
        extracted = extract_document(file_path, doc_category=doc_category)
        doc = KnowledgeDocument(
            title=title or file_path.stem,
            filename=file_path.name,
            file_path=str(file_path.resolve()),
            file_type=file_path.suffix.lower().lstrip("."),
            doc_category=doc_category,
            content_hash=extracted.content_hash,
            extracted_metadata_json=extracted.metadata,
            chunk_count=0,
            index_status="pending",
        )
        db.add(doc)
        db.commit()
        db.refresh(doc)
        return await self._index_document_pages(db=db, doc=doc, pages=extracted.pages)

    async def _index_document_pages(
        self,
        *,
        db: Session,
        doc: KnowledgeDocument,
        pages: list[ExtractedPage],
    ) -> KnowledgeDocument:
        # Remove old chunks first if re-indexing
        old_chunks = db.scalars(
            select(KnowledgeChunk).where(KnowledgeChunk.document_id == doc.id)
        ).all()
        if old_chunks:
            self.store.delete_by_ids([c.chroma_id for c in old_chunks])
            for c in old_chunks:
                db.delete(c)
            db.commit()

        chunks = chunk_pages(pages)
        chroma_ids: list[str] = []
        chunk_texts: list[str] = []
        chunk_metas: list[dict[str, Any]] = []

        for ch in chunks:
            chroma_id = f"doc:{doc.id}:chunk:{ch.chunk_index}"
            meta: dict[str, Any] = {
                "source_type": "document",
                "source_id": doc.id,
                "title": doc.title,
                "doc_category": doc.doc_category,
                "section_title": ch.section_title or "",
                "page_number": ch.page_number or 0,
                "chunk_index": ch.chunk_index,
            }
            db.add(
                KnowledgeChunk(
                    document_id=doc.id,
                    chunk_index=ch.chunk_index,
                    content=ch.content,
                    section_title=ch.section_title,
                    page_number=ch.page_number,
                    token_estimate=ch.token_estimate,
                    chroma_id=chroma_id,
                    metadata_json=meta,
                )
            )
            chroma_ids.append(chroma_id)
            chunk_texts.append(ch.content)
            chunk_metas.append(meta)

        embedded = await self.store.upsert_texts(
            ids=chroma_ids,
            documents=chunk_texts,
            metadatas=chunk_metas,
            db=db,
        )
        doc.chunk_count = len(chunks)
        doc.index_status = "indexed" if embedded else "indexed_lexical_only"
        doc.error_message = (
            None
            if embedded
            else "Chunks stored locally; configure OPENAI_API_KEY and re-index to generate vector embeddings."
        )
        db.commit()
        db.refresh(doc)
        return doc

    async def reindex_document(self, db: Session, document_id: str) -> KnowledgeDocument:
        doc = db.get(KnowledgeDocument, document_id)
        if not doc:
            raise KeyError("Document not found")
        path = Path(doc.file_path)
        if not path.exists():
            raise FileNotFoundError(f"Source file missing on disk: {doc.filename}")
        extracted = extract_document(path, doc_category=doc.doc_category)
        doc.content_hash = extracted.content_hash
        doc.extracted_metadata_json = extracted.metadata
        return await self._index_document_pages(db=db, doc=doc, pages=extracted.pages)

    async def index_profile(self, db: Session, profile: ProjectProfile) -> bool:
        text = profile_to_indexable_text(profile)
        chroma_id = f"profile:{profile.slug}"
        ok = await self.store.upsert_texts(
            ids=[chroma_id],
            documents=[text],
            metadatas=[
                {
                    "source_type": "project_profile",
                    "source_id": profile.id,
                    "title": profile.name,
                    "doc_category": "project",
                    "section_title": profile.domain,
                    "slug": profile.slug,
                }
            ],
            db=db,
        )
        if ok:
            profile.indexed_at = datetime.now(UTC)
            db.commit()
        return ok

    async def reindex_all(self, db: Session) -> dict[str, int]:
        docs = db.scalars(select(KnowledgeDocument)).all()
        profiles = db.scalars(select(ProjectProfile)).all()
        doc_count = 0
        for doc in docs:
            if Path(doc.file_path).exists():
                await self.reindex_document(db, doc.id)
                doc_count += 1
        prof_count = 0
        for prof in profiles:
            if await self.index_profile(db, prof):
                prof_count += 1
        return {"documents_reindexed": doc_count, "profiles_embedded": prof_count}

    def delete_document(self, db: Session, document_id: str) -> None:
        doc = db.get(KnowledgeDocument, document_id)
        if not doc:
            raise KeyError("Document not found")
        self.store.delete_by_source(doc.id)
        upload_dir = (settings.local_data_dir / "knowledge_uploads").resolve()
        file_path = Path(doc.file_path).resolve()
        if upload_dir in file_path.parents and file_path.exists():
            file_path.unlink(missing_ok=True)
        db.delete(doc)
        db.commit()

    def list_documents(self, db: Session) -> list[KnowledgeDocument]:
        return list(
            db.scalars(select(KnowledgeDocument).order_by(KnowledgeDocument.created_at.desc())).all()
        )

    def list_profiles(self, db: Session) -> list[ProjectProfile]:
        return list(db.scalars(select(ProjectProfile).order_by(ProjectProfile.name.asc())).all())

    async def create_profile(
        self, db: Session, payload: ProjectProfileCreateUpdate
    ) -> ProjectProfile:
        slug = _slugify(payload.slug or payload.name)
        existing = db.scalar(select(ProjectProfile).where(ProjectProfile.slug == slug))
        if existing:
            slug = f"{slug}-{str(existing.id)[:6]}"
        prof = ProjectProfile(
            slug=slug,
            name=payload.name,
            domain=payload.domain,
            cloud_platform=payload.cloud_platform,
            business_problem=payload.business_problem,
            implemented_architecture_json=payload.implemented_architecture_json,
            proposed_architecture_json=payload.proposed_architecture_json,
            main_workflow_json=payload.main_workflow_json,
            interview_focus_json=payload.interview_focus_json,
            source_accuracy_notes=payload.source_accuracy_notes,
            is_seeded=False,
        )
        db.add(prof)
        db.commit()
        db.refresh(prof)
        await self.index_profile(db, prof)
        return prof

    async def update_profile(
        self, db: Session, profile_id: str, payload: ProjectProfileCreateUpdate
    ) -> ProjectProfile:
        prof = db.get(ProjectProfile, profile_id)
        if not prof:
            raise KeyError("Project profile not found")
        prof.name = payload.name
        prof.domain = payload.domain
        prof.cloud_platform = payload.cloud_platform
        prof.business_problem = payload.business_problem
        prof.implemented_architecture_json = payload.implemented_architecture_json
        prof.proposed_architecture_json = payload.proposed_architecture_json
        prof.main_workflow_json = payload.main_workflow_json
        prof.interview_focus_json = payload.interview_focus_json
        prof.source_accuracy_notes = payload.source_accuracy_notes
        db.commit()
        db.refresh(prof)
        await self.index_profile(db, prof)
        return prof

    def delete_profile(self, db: Session, profile_id: str) -> None:
        prof = db.get(ProjectProfile, profile_id)
        if not prof:
            raise KeyError("Project profile not found")
        self.store.delete_by_ids([f"profile:{prof.slug}"])
        db.delete(prof)
        db.commit()

    async def extract_projects_from_text(
        self,
        *,
        db: Session,
        document_title: str,
        document_text: str,
    ) -> tuple[list[ProjectProfile], str]:
        """Use OpenAI to identify grounded project profiles directly from uploaded resume/doc text."""
        trimmed = document_text.strip()[:14000]
        if not trimmed:
            return [], "empty"

        model = get_setting_str(db, "openai_fast_model", settings.openai_fast_model)
        try:
            raw_json, usage = await self.store.openai_client.create_response(
                db=db,
                instructions=build_project_extraction_instructions(),
                input_text=f"Document Title: {document_title}\n\n{trimmed}",
                model=model,
                temperature=0.1,
                max_output_tokens=2200,
            )
            record_model_usage(
                db,
                operation="project_extraction",
                model=usage["model"],
                input_tokens=usage.get("input_tokens", 0),
                output_tokens=usage.get("output_tokens", 0),
                total_tokens=usage.get("total_tokens", 0),
                latency_ms=usage.get("latency_ms", 0),
                status="ok",
            )
        except OpenAINotConfiguredError:
            return [], "skipped_no_openai"
        except Exception as exc:
            logger.warning("Project extraction skipped due to error: %s", exc)
            return [], "error"

        cleaned = raw_json.strip()
        if cleaned.startswith("```"):
            cleaned = cleaned.strip("`").lstrip("json").strip()
        try:
            parsed = json.loads(cleaned)
        except json.JSONDecodeError:
            logger.warning("Project extraction returned invalid JSON.")
            return [], "error"

        raw_projects = parsed.get("projects") if isinstance(parsed, dict) else None
        if not isinstance(raw_projects, list) or not raw_projects:
            return [], "none_found"

        saved: list[ProjectProfile] = []
        seen_slugs: set[str] = set()
        for item in raw_projects[:10]:
            if not isinstance(item, dict):
                continue
            name = str(item.get("name", "") or "").strip()
            if not name:
                continue
            slug = _slugify(name)
            if slug in seen_slugs:
                continue
            seen_slugs.add(slug)

            domain = str(item.get("domain", "") or "Software & AI Engineering").strip()[:255]
            cloud = str(item.get("cloud_platform", "") or "Not specified").strip()[:128]
            problem = str(
                item.get("business_problem", "")
                or f"Project {name} extracted from {document_title}."
            ).strip()
            implemented = _clean_str_list(item.get("implemented_architecture"))
            proposed = _clean_str_list(item.get("proposed_architecture"))
            workflow = _clean_str_list(item.get("main_workflow"))
            focus = _clean_str_list(item.get("interview_focus"))
            notes = str(
                item.get("source_accuracy_notes", "")
                or f"Auto-extracted from uploaded document '{document_title}'. Cite only verified resume facts."
            ).strip()

            existing = db.scalar(select(ProjectProfile).where(ProjectProfile.slug == slug))
            if existing:
                existing.name = name[:255]
                existing.domain = domain
                existing.cloud_platform = cloud
                existing.business_problem = problem
                existing.implemented_architecture_json = implemented
                existing.proposed_architecture_json = proposed
                existing.main_workflow_json = workflow
                existing.interview_focus_json = focus
                existing.source_accuracy_notes = notes
                existing.is_seeded = False
                prof = existing
            else:
                prof = ProjectProfile(
                    slug=slug,
                    name=name[:255],
                    domain=domain,
                    cloud_platform=cloud,
                    business_problem=problem,
                    implemented_architecture_json=implemented,
                    proposed_architecture_json=proposed,
                    main_workflow_json=workflow,
                    interview_focus_json=focus,
                    source_accuracy_notes=notes,
                    is_seeded=False,
                )
                db.add(prof)
            db.commit()
            db.refresh(prof)
            await self.index_profile(db, prof)
            saved.append(prof)

        return saved, ("extracted" if saved else "none_found")

    async def extract_projects_from_document(
        self, db: Session, document_id: str
    ) -> tuple[list[ProjectProfile], str]:
        """Extract and index ProjectProfiles from an already ingested KnowledgeDocument."""
        doc = db.get(KnowledgeDocument, document_id)
        if not doc:
            raise KeyError("Document not found")

        doc_text = ""
        path = Path(doc.file_path)
        if path.exists():
            doc_text = extract_document(path, doc_category=doc.doc_category).full_text
        else:
            chunks = list(
                db.scalars(
                    select(KnowledgeChunk)
                    .where(KnowledgeChunk.document_id == doc.id)
                    .order_by(KnowledgeChunk.chunk_index.asc())
                ).all()
            )
            doc_text = "\n\n".join(c.content for c in chunks if c.content)

        profiles, extraction_status = await self.extract_projects_from_text(
            db=db,
            document_title=doc.title or doc.filename,
            document_text=doc_text,
        )
        if profiles:
            meta = dict(doc.extracted_metadata_json or {})
            meta["projects_extracted"] = [p.name for p in profiles]
            doc.extracted_metadata_json = meta
            db.commit()
            db.refresh(doc)
        return profiles, extraction_status

    async def search(
        self, db: Session, query: str, top_k: int = 5, doc_category: str | None = None
    ) -> list[RetrievalHit]:
        return await self.store.search(
            query=query, db=db, top_k=top_k, doc_category=doc_category
        )
