"""Document ingestion pipeline service: extract -> chunk -> embed -> pgvector store."""

import asyncio
import logging
import uuid
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.chunking.chunker import PageAwareChunker
from app.ai.embeddings.embedder import EmbeddingProvider
from app.core.config import Settings
from app.document_processing.extractor import DocumentExtractionError, extract_pages_from_file
from app.models.document import Document, DocumentChunk, DocumentStatus, JobStatus, ProcessingJob
from app.repositories.document_repository import DocumentRepository
from app.services.storage_service import StorageService

logger = logging.getLogger(__name__)


class IngestionService:
    """Executes asynchronous, idempotent document ingestion into pgvector."""

    def __init__(
        self,
        *,
        session: AsyncSession,
        settings: Settings,
        storage: StorageService,
        embedder: EmbeddingProvider,
    ) -> None:
        self._session = session
        self._settings = settings
        self._storage = storage
        self._embedder = embedder
        self._repo = DocumentRepository(session)

    async def process_document_job(
        self,
        *,
        document_id: uuid.UUID,
        job_id: uuid.UUID,
        force_reembed: bool = False,
    ) -> None:
        """Run full ingestion pipeline for a queued document and processing job."""
        document = await self._repo.get_by_id(document_id)
        job = await self._repo.get_job_by_id(job_id)
        if document is None or job is None:
            logger.warning(
                "Skipping ingestion: document=%s or job=%s no longer exists.",
                document_id,
                job_id,
            )
            return

        now = datetime.now(UTC)
        document.status = DocumentStatus.PROCESSING.value
        document.error_message = None
        job.status = JobStatus.PROCESSING.value
        job.stage = "validating"
        job.started_at = now
        job.error_message = None
        await self._session.commit()

        target_model = self._embedder.model_name
        target_chunk_size = self._settings.chunk_size_tokens
        target_overlap = self._settings.chunk_overlap_tokens

        try:
            # 1. Skip re-embedding if this document already has matching vectors
            if not force_reembed and await self._can_reuse_existing_self_chunks(
                document,
                target_model=target_model,
                target_chunk_size=target_chunk_size,
                target_overlap=target_overlap,
            ):
                existing_count = await self._repo.count_chunks(document.id)
                await self._mark_ready(
                    document=document,
                    job=job,
                    page_count=document.page_count or 1,
                    chunks_created=existing_count,
                    embedding_model=target_model,
                    chunk_size=target_chunk_size,
                    chunk_overlap=target_overlap,
                )
                logger.info("Skipped re-embedding unchanged document %s", document.id)
                return

            # 2. Skip re-embedding if another ready document of the same user matches hash + model
            if not force_reembed:
                donor = await self._repo.find_reusable_ingested_document(
                    user_id=document.user_id,
                    sha256_hash=document.sha256_hash,
                    embedding_model=target_model,
                    chunk_size=target_chunk_size,
                    chunk_overlap=target_overlap,
                    exclude_document_id=document.id,
                )
                if donor is not None:
                    donor_chunks = await self._repo.get_chunks_for_document(donor.id)
                    if donor_chunks:
                        cloned_chunks = [
                            DocumentChunk(
                                document_id=document.id,
                                user_id=document.user_id,
                                chunk_index=src.chunk_index,
                                page_number=src.page_number,
                                page_end=src.page_end,
                                char_start=src.char_start,
                                char_end=src.char_end,
                                token_count=src.token_count,
                                content=src.content,
                                embedding=list(src.embedding),
                                embedding_model=src.embedding_model,
                                metadata_json=src.metadata_json,
                            )
                            for src in donor_chunks
                        ]
                        await self._repo.replace_document_chunks(document.id, cloned_chunks)
                        await self._mark_ready(
                            document=document,
                            job=job,
                            page_count=donor.page_count or 1,
                            chunks_created=len(cloned_chunks),
                            embedding_model=target_model,
                            chunk_size=target_chunk_size,
                            chunk_overlap=target_overlap,
                        )
                        logger.info(
                            "Cloned %d vectors from matching hash donor %s -> %s",
                            len(cloned_chunks),
                            donor.id,
                            document.id,
                        )
                        return

            # 3. Extract text per 1-based page without blocking event loop
            job.stage = "extracting"
            await self._session.commit()

            file_path = self._storage.resolve_existing_file(document.storage_path)
            extraction = await asyncio.to_thread(
                extract_pages_from_file,
                file_path,
                document.mime_type,
            )

            # 4. Chunk per page while preserving page numbers and exact char offsets
            job.stage = "chunking"
            await self._session.commit()

            chunker = PageAwareChunker(
                chunk_size_tokens=target_chunk_size,
                chunk_overlap_tokens=target_overlap,
            )
            chunk_payloads = chunker.chunk_pages(extraction.pages)
            if not chunk_payloads:
                raise DocumentExtractionError("Document yielded zero text chunks after cleaning.")

            # 5. Generate CPU embeddings in batches
            job.stage = "embedding"
            await self._session.commit()

            vectors = await self._embedder.embed_texts([c.content for c in chunk_payloads])
            if len(vectors) != len(chunk_payloads):
                raise RuntimeError("Embedding batch returned mismatched vector count.")

            # 6. Persist chunks + vectors in pgvector and mark document ready
            job.stage = "indexing"
            orm_chunks = [
                DocumentChunk(
                    document_id=document.id,
                    user_id=document.user_id,
                    chunk_index=payload.chunk_index,
                    page_number=payload.page_number,
                    page_end=payload.page_number,
                    char_start=payload.char_start,
                    char_end=payload.char_end,
                    token_count=payload.token_count,
                    content=payload.content,
                    embedding=vector,
                    embedding_model=target_model,
                )
                for payload, vector in zip(chunk_payloads, vectors, strict=True)
            ]
            await self._repo.replace_document_chunks(document.id, orm_chunks)
            await self._mark_ready(
                document=document,
                job=job,
                page_count=extraction.page_count,
                chunks_created=len(orm_chunks),
                embedding_model=target_model,
                chunk_size=target_chunk_size,
                chunk_overlap=target_overlap,
            )
            logger.info(
                "Ingested document %s (%d pages, %d chunks)",
                document.id,
                extraction.page_count,
                len(orm_chunks),
            )

        except DocumentExtractionError as exc:
            await self._mark_failed(document_id=document_id, job_id=job_id, message=str(exc))
        except Exception:
            logger.exception("Unexpected failure during ingestion of document %s", document_id)
            await self._mark_failed(
                document_id=document_id,
                job_id=job_id,
                message="Document processing failed due to an unexpected internal error.",
            )

    async def _can_reuse_existing_self_chunks(
        self,
        document: Document,
        *,
        target_model: str,
        target_chunk_size: int,
        target_overlap: int,
    ) -> bool:
        if (
            document.embedding_model != target_model
            or document.chunk_size != target_chunk_size
            or document.chunk_overlap != target_overlap
        ):
            return False
        existing_count = await self._repo.count_chunks(document.id)
        return existing_count > 0

    async def _mark_ready(
        self,
        *,
        document: Document,
        job: ProcessingJob,
        page_count: int,
        chunks_created: int,
        embedding_model: str,
        chunk_size: int,
        chunk_overlap: int,
    ) -> None:
        finished_at = datetime.now(UTC)
        document.status = DocumentStatus.READY.value
        document.page_count = page_count
        document.embedding_model = embedding_model
        document.chunk_size = chunk_size
        document.chunk_overlap = chunk_overlap
        document.ingested_at = finished_at
        document.error_message = None

        job.status = JobStatus.COMPLETED.value
        job.stage = "done"
        job.chunks_created = chunks_created
        job.completed_at = finished_at
        job.error_message = None
        await self._session.commit()

    async def _mark_failed(
        self,
        *,
        document_id: uuid.UUID,
        job_id: uuid.UUID,
        message: str,
    ) -> None:
        await self._session.rollback()
        document = await self._repo.get_by_id(document_id)
        job = await self._repo.get_job_by_id(job_id)
        finished_at = datetime.now(UTC)
        if document is not None:
            document.status = DocumentStatus.FAILED.value
            document.error_message = message
        if job is not None:
            job.status = JobStatus.FAILED.value
            job.error_message = message
            job.completed_at = finished_at
        await self._session.commit()
