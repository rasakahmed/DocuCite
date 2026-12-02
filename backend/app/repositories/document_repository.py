"""Repository for Documents, ProcessingJobs, and DocumentChunks."""

import uuid
from collections.abc import Sequence

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.collection import CollectionDocument
from app.models.document import Document, DocumentChunk, DocumentStatus, JobStatus, ProcessingJob


class DocumentRepository:
    """Async SQLAlchemy repository enforcing per-user document isolation."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create_document(
        self,
        *,
        document_id: uuid.UUID,
        user_id: uuid.UUID,
        original_filename: str,
        storage_path: str,
        mime_type: str,
        file_size_bytes: int,
        sha256_hash: str,
    ) -> Document:
        doc = Document(
            id=document_id,
            user_id=user_id,
            original_filename=original_filename,
            storage_path=storage_path,
            mime_type=mime_type,
            file_size_bytes=file_size_bytes,
            sha256_hash=sha256_hash,
            status=DocumentStatus.QUEUED.value,
        )
        self._session.add(doc)
        await self._session.flush()
        await self._session.refresh(doc)
        return doc

    async def create_processing_job(
        self,
        *,
        document_id: uuid.UUID,
        user_id: uuid.UUID,
        attempt_number: int = 1,
    ) -> ProcessingJob:
        job = ProcessingJob(
            document_id=document_id,
            user_id=user_id,
            status=JobStatus.QUEUED.value,
            stage="queued",
            attempt_number=attempt_number,
        )
        self._session.add(job)
        await self._session.flush()
        await self._session.refresh(job)
        return job

    async def get_by_id(self, document_id: uuid.UUID) -> Document | None:
        """Internal worker lookup by primary key."""
        result = await self._session.execute(select(Document).where(Document.id == document_id))
        return result.scalar_one_or_none()

    async def get_job_by_id(self, job_id: uuid.UUID) -> ProcessingJob | None:
        """Internal worker lookup for a ProcessingJob."""
        result = await self._session.execute(
            select(ProcessingJob).where(ProcessingJob.id == job_id)
        )
        return result.scalar_one_or_none()

    async def get_user_document(
        self,
        document_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> Document | None:
        result = await self._session.execute(
            select(Document).where(
                Document.id == document_id,
                Document.user_id == user_id,
            )
        )
        return result.scalar_one_or_none()

    async def get_user_documents_by_ids(
        self,
        document_ids: Sequence[uuid.UUID],
        user_id: uuid.UUID,
    ) -> list[Document]:
        if not document_ids:
            return []
        result = await self._session.execute(
            select(Document).where(
                Document.id.in_(document_ids),
                Document.user_id == user_id,
            )
        )
        return list(result.scalars().all())

    async def list_user_documents(
        self,
        user_id: uuid.UUID,
        *,
        status_filter: str | None = None,
        collection_id: uuid.UUID | None = None,
    ) -> list[tuple[Document, int, ProcessingJob | None]]:
        stmt = select(Document).where(Document.user_id == user_id)
        if status_filter:
            stmt = stmt.where(Document.status == status_filter)
        if collection_id is not None:
            stmt = stmt.join(
                CollectionDocument,
                CollectionDocument.document_id == Document.id,
            ).where(CollectionDocument.collection_id == collection_id)

        stmt = stmt.order_by(Document.created_at.desc())
        docs_result = await self._session.execute(stmt)
        docs = list(docs_result.scalars().all())
        return await self._attach_stats(docs)

    async def list_recent_user_documents(
        self,
        user_id: uuid.UUID,
        *,
        limit: int,
        statuses: Sequence[str] | None = None,
    ) -> list[tuple[Document, int, ProcessingJob | None]]:
        """Return the most recently uploaded documents (optionally filtered by status)."""
        stmt = select(Document).where(Document.user_id == user_id)
        if statuses:
            stmt = stmt.where(Document.status.in_(list(statuses)))
        stmt = stmt.order_by(Document.created_at.desc()).limit(limit)
        docs = list((await self._session.execute(stmt)).scalars().all())
        return await self._attach_stats(docs)

    async def count_user_documents_by_status(self, user_id: uuid.UUID) -> dict[str, int]:
        """Return {status: count} for all documents owned by the user."""
        result = await self._session.execute(
            select(Document.status, func.count(Document.id))
            .where(Document.user_id == user_id)
            .group_by(Document.status)
        )
        return {str(status): int(count) for status, count in result.all()}

    async def count_user_chunks(self, user_id: uuid.UUID) -> int:
        result = await self._session.execute(
            select(func.count(DocumentChunk.id)).where(DocumentChunk.user_id == user_id)
        )
        return int(result.scalar_one())

    async def get_user_document_with_stats(
        self,
        document_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> tuple[Document, int, ProcessingJob | None] | None:
        doc = await self.get_user_document(document_id, user_id)
        if doc is None:
            return None
        enriched = await self._attach_stats([doc])
        return enriched[0]

    async def _attach_stats(
        self,
        docs: Sequence[Document],
    ) -> list[tuple[Document, int, ProcessingJob | None]]:
        if not docs:
            return []
        doc_ids = [d.id for d in docs]

        counts_result = await self._session.execute(
            select(DocumentChunk.document_id, func.count(DocumentChunk.id))
            .where(DocumentChunk.document_id.in_(doc_ids))
            .group_by(DocumentChunk.document_id)
        )
        chunk_counts = {row[0]: int(row[1]) for row in counts_result.all()}

        jobs_result = await self._session.execute(
            select(ProcessingJob)
            .where(ProcessingJob.document_id.in_(doc_ids))
            .order_by(ProcessingJob.document_id, ProcessingJob.attempt_number.desc())
        )
        latest_jobs: dict[uuid.UUID, ProcessingJob] = {}
        for job in jobs_result.scalars().all():
            if job.document_id not in latest_jobs:
                latest_jobs[job.document_id] = job

        return [(doc, chunk_counts.get(doc.id, 0), latest_jobs.get(doc.id)) for doc in docs]

    async def count_chunks(self, document_id: uuid.UUID) -> int:
        result = await self._session.execute(
            select(func.count(DocumentChunk.id)).where(DocumentChunk.document_id == document_id)
        )
        return int(result.scalar_one())

    async def find_reusable_ingested_document(
        self,
        *,
        user_id: uuid.UUID,
        sha256_hash: str,
        embedding_model: str,
        chunk_size: int,
        chunk_overlap: int,
        exclude_document_id: uuid.UUID,
    ) -> Document | None:
        """Locate an already-ready document with identical content hash and embedding parameters."""
        result = await self._session.execute(
            select(Document)
            .where(
                Document.user_id == user_id,
                Document.sha256_hash == sha256_hash,
                Document.status == DocumentStatus.READY.value,
                Document.embedding_model == embedding_model,
                Document.chunk_size == chunk_size,
                Document.chunk_overlap == chunk_overlap,
                Document.id != exclude_document_id,
            )
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def get_chunks_for_document(self, document_id: uuid.UUID) -> list[DocumentChunk]:
        result = await self._session.execute(
            select(DocumentChunk)
            .where(DocumentChunk.document_id == document_id)
            .order_by(DocumentChunk.chunk_index.asc())
        )
        return list(result.scalars().all())

    async def replace_document_chunks(
        self,
        document_id: uuid.UUID,
        chunks: Sequence[DocumentChunk],
    ) -> None:
        await self._session.execute(
            delete(DocumentChunk).where(DocumentChunk.document_id == document_id)
        )
        if chunks:
            self._session.add_all(chunks)
        await self._session.flush()

    async def get_latest_attempt_number(self, document_id: uuid.UUID) -> int:
        result = await self._session.execute(
            select(func.coalesce(func.max(ProcessingJob.attempt_number), 0)).where(
                ProcessingJob.document_id == document_id
            )
        )
        return int(result.scalar_one())

    async def delete_document(self, document: Document) -> None:
        await self._session.delete(document)
        await self._session.flush()
