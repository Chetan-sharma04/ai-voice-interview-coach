"""ChromaDB persistent vector store backed by OpenAI embeddings + deterministic lexical fallback."""

from __future__ import annotations

import contextlib
import logging
import re
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Literal, cast

import chromadb
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.llm.openai_client import (
    OpenAINotConfiguredError,
    OpenAIResponsesClient,
    record_model_usage,
)
from app.models.entities import KnowledgeChunk, KnowledgeDocument, ProjectProfile
from app.schemas.knowledge import RetrievalHit

logger = logging.getLogger("interview_copilot.rag")

COLLECTION_NAME = "interview_copilot_knowledge"


class ChromaKnowledgeStore:
    """Manages local persistent ChromaDB embeddings and hybrid RAG retrieval."""

    def __init__(
        self,
        persist_dir: Path | None = None,
        openai_client: OpenAIResponsesClient | None = None,
    ) -> None:
        self.persist_dir = persist_dir or settings.chroma_persist_dir
        self.persist_dir.mkdir(parents=True, exist_ok=True)
        self._client = chromadb.PersistentClient(path=str(self.persist_dir))
        self._collection = self._client.get_or_create_collection(
            name=COLLECTION_NAME,
            metadata={"hnsw:space": "cosine"},
        )
        self.openai_client = openai_client or OpenAIResponsesClient()

    def health_check(self) -> bool:
        try:
            _ = self._collection.count()
            return True
        except Exception:
            return False

    def count(self) -> int:
        return int(self._collection.count())

    async def upsert_texts(
        self,
        *,
        ids: list[str],
        documents: list[str],
        metadatas: list[dict[str, Any]],
        db: Session | None = None,
    ) -> bool:
        """Embed texts via OpenAI Embeddings API and store in ChromaDB.

        Returns True if OpenAI vector embeddings succeeded, False if OpenAI key is not configured.
        """
        if not ids:
            return True
        try:
            vectors, usage = await self.openai_client.create_embeddings(documents, db=db)
            emb_seq: list[Sequence[float]] = [list(v) for v in vectors]
            chroma_metas: Any = metadatas
            self._collection.upsert(
                ids=ids,
                embeddings=emb_seq,
                documents=documents,
                metadatas=chroma_metas,
            )
            if db is not None:
                record_model_usage(
                    db,
                    operation="embedding",
                    model=usage["model"],
                    input_tokens=usage.get("input_tokens", 0),
                    total_tokens=usage.get("total_tokens", 0),
                    latency_ms=usage.get("latency_ms", 0),
                    status="ok",
                )
            return True
        except OpenAINotConfiguredError:
            logger.info("Skipping OpenAI vector embedding until OPENAI_API_KEY is configured.")
            return False
        except Exception as exc:
            logger.warning(
                "OpenAI vector embedding unavailable; SQLite lexical retrieval remains active: %s",
                exc,
            )
            return False

    def delete_by_ids(self, ids: list[str]) -> None:
        if not ids:
            return
        try:
            self._collection.delete(ids=ids)
        except Exception as exc:
            logger.warning("Chroma delete_by_ids warning: %s", exc)

    def delete_by_source(self, source_id: str) -> None:
        try:
            self._collection.delete(where={"source_id": source_id})
        except Exception as exc:
            logger.warning("Chroma delete_by_source warning: %s", exc)

    def reset_collection(self) -> None:
        with contextlib.suppress(Exception):
            self._client.delete_collection(COLLECTION_NAME)
        self._collection = self._client.get_or_create_collection(
            name=COLLECTION_NAME,
            metadata={"hnsw:space": "cosine"},
        )

    async def search(
        self,
        *,
        query: str,
        db: Session,
        top_k: int = 5,
        doc_category: str | None = None,
    ) -> list[RetrievalHit]:
        """Search ChromaDB with OpenAI embeddings, supplemented with keyword/profile scoring."""
        hits: list[RetrievalHit] = []
        seen_ids: set[str] = set()

        # 1. Vector retrieval via ChromaDB when OpenAI key is configured and collection is populated
        if self.count() > 0:
            try:
                vectors, usage = await self.openai_client.create_embeddings([query], db=db)
                record_model_usage(
                    db,
                    operation="embedding",
                    model=usage["model"],
                    input_tokens=usage.get("input_tokens", 0),
                    total_tokens=usage.get("total_tokens", 0),
                    latency_ms=usage.get("latency_ms", 0),
                    status="ok",
                )
                where_filter: Any = {"doc_category": doc_category} if doc_category else None
                query_emb: list[Sequence[float]] = [list(v) for v in vectors]
                res = self._collection.query(
                    query_embeddings=query_emb,
                    n_results=min(top_k, max(1, self.count())),
                    where=where_filter,
                    include=["documents", "metadatas", "distances"],
                )
                docs = (res.get("documents") or [[]])[0]
                metas = (res.get("metadatas") or [[]])[0]
                dists = (res.get("distances") or [[]])[0]
                ids = (res.get("ids") or [[]])[0]
                for cid, content, meta, dist in zip(ids, docs, metas, dists, strict=False):
                    sim = round(max(0.0, min(1.0, 1.0 - float(dist))), 4)
                    m: dict[str, Any] = dict(meta or {})
                    src_type_raw = str(m.get("source_type", "document"))
                    src_type = cast(
                        Literal["document", "project_profile"],
                        "project_profile" if src_type_raw == "project_profile" else "document",
                    )
                    sec = m.get("section_title")
                    hits.append(
                        RetrievalHit(
                            chunk_id=cid,
                            source_type=src_type,
                            source_id=str(m.get("source_id", cid)),
                            title=str(m.get("title", "Knowledge Chunk")),
                            doc_category=str(m.get("doc_category", "general")),
                            section_title=str(sec) if sec is not None else None,
                            content=content,
                            similarity_score=sim,
                            metadata=m,
                        )
                    )
                    seen_ids.add(cid)
            except OpenAINotConfiguredError:
                pass
            except Exception as exc:
                logger.warning("Chroma vector query fallback triggered: %s", exc)

        # 2. Lexical / SQLite grounded fallback & profile boost so seeded profiles always ground answers
        lexical_hits = self._lexical_search(query=query, db=db, top_k=top_k, doc_category=doc_category)
        for lh in lexical_hits:
            if lh.chunk_id not in seen_ids:
                hits.append(lh)
                seen_ids.add(lh.chunk_id)

        hits.sort(key=lambda h: h.similarity_score, reverse=True)
        return hits[:top_k]

    def _lexical_search(
        self,
        *,
        query: str,
        db: Session,
        top_k: int,
        doc_category: str | None = None,
    ) -> list[RetrievalHit]:
        tokens = {t for t in re.findall(r"[a-z0-9]{2,}", query.lower()) if t not in {"what", "when", "where", "which", "about", "your", "have", "with", "that", "this", "from", "would", "could"}}
        if not tokens:
            tokens = set(re.findall(r"[a-z0-9]+", query.lower()))

        results: list[RetrievalHit] = []

        # Search project profiles (always present & seeded)
        if doc_category in (None, "project"):
            profiles = db.scalars(select(ProjectProfile)).all()
            for prof in profiles:
                text_blob = "\n".join(
                    [
                        f"{prof.name} ({prof.domain}, {prof.cloud_platform})",
                        f"Business Problem: {prof.business_problem}",
                        "Implemented Architecture: " + "; ".join(prof.implemented_architecture_json),
                        "Proposed/Target Architecture: " + "; ".join(prof.proposed_architecture_json),
                        "Workflow: " + " -> ".join(prof.main_workflow_json),
                        "Interview Focus: " + "; ".join(prof.interview_focus_json),
                        f"Accuracy Notes: {prof.source_accuracy_notes}",
                    ]
                )
                score = _token_overlap_score(tokens, text_blob, boost_name=prof.name)
                if score > 0.0:
                    results.append(
                        RetrievalHit(
                            chunk_id=f"profile:{prof.slug}",
                            source_type="project_profile",
                            source_id=prof.id,
                            title=prof.name,
                            doc_category="project",
                            section_title=prof.domain,
                            content=text_blob,
                            similarity_score=round(min(0.95, score), 4),
                            metadata={
                                "slug": prof.slug,
                                "cloud_platform": prof.cloud_platform,
                                "source_status": "implemented_and_proposed_separated",
                            },
                        )
                    )

        # Search uploaded/indexed SQLite knowledge chunks
        stmt = select(KnowledgeChunk, KnowledgeDocument).join(
            KnowledgeDocument, KnowledgeChunk.document_id == KnowledgeDocument.id
        )
        if doc_category:
            stmt = stmt.where(KnowledgeDocument.doc_category == doc_category)
        rows = db.execute(stmt).all()
        for chunk, doc in rows:
            score = _token_overlap_score(tokens, chunk.content, boost_name=doc.title)
            if score > 0.0:
                results.append(
                    RetrievalHit(
                        chunk_id=chunk.chroma_id,
                        source_type="document",
                        source_id=doc.id,
                        title=doc.title,
                        doc_category=doc.doc_category,
                        section_title=chunk.section_title,
                        content=chunk.content,
                        similarity_score=round(min(0.92, score), 4),
                        metadata={
                            "filename": doc.filename,
                            "page_number": chunk.page_number,
                            **(chunk.metadata_json or {}),
                        },
                    )
                )

        results.sort(key=lambda r: r.similarity_score, reverse=True)
        return results[:top_k]


def _token_overlap_score(query_tokens: set[str], text: str, boost_name: str = "") -> float:
    if not query_tokens:
        return 0.0
    lower = text.lower()
    text_tokens = set(re.findall(r"[a-z0-9]{2,}", lower))
    if not text_tokens:
        return 0.0
    matches = query_tokens.intersection(text_tokens)
    base = len(matches) / max(1, len(query_tokens))
    name_lower = boost_name.lower()
    if any(tok in name_lower for tok in query_tokens if len(tok) >= 3):
        base = max(base, 0.78)
    return base * 0.82
