"""Document upload, lifecycle management, private download, and reprocessing service."""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from fastapi import UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import AppError, ConflictError, NotFoundError
from app.document_processing.validator import ValidatedUpload, validate_upload_bytes
from app.models.document import Document, DocumentStatus, ProcessingJob
from app.models.user import User
from app.repositories.collection_repository import CollectionRepository
from app.repositories.document_repository import DocumentRepository
from app.schemas.document import (
    DocumentListResponse,
    DocumentResponse,
    ProcessingJobResponse,
)
from app.services.storage_service import StorageService


@dataclass(frozen=True)
class QueuedIngestionTask:
    """Identifiers needed by BackgroundTasks to run ingestion after transaction commit."""

    document_id: uuid.UUID
    job_id: uuid.UUID
    response: DocumentResponse


@dataclass(frozen=True)
class PrivateDocumentFile:
    """Resolved private file path and download metadata for an authorized owner."""

    path: Path
    filename: str
    mime_type: str


def build_document_response(
    doc: Document,
    chunk_count: int = 0,
    latest_job: ProcessingJob | None = None,
) -> DocumentResponse:
    """Map Document ORM entity + stats into a typed DocumentResponse."""
    return DocumentResponse(
        id=doc.id,
        original_filename=doc.original_filename,
        mime_type=doc.mime_type,
        file_size_bytes=doc.file_size_bytes,
        sha256_hash=doc.sha256_hash,
        page_count=doc.page_count,
        status=doc.status,
        error_message=doc.error_message,
        embedding_model=doc.embedding_model,
        chunk_size=doc.chunk_size,
        chunk_overlap=doc.chunk_overlap,
        chunk_count=chunk_count,
        ingested_at=doc.ingested_at,
        created_at=doc.created_at,
        updated_at=doc.updated_at,
        latest_job=ProcessingJobResponse.model_validate(latest_job) if latest_job else None,
    )


class DocumentService:
    """Coordinates multi-file uploads, ownership checks, reprocessing, and deletion."""

    def __init__(
        self,
        *,
        session: AsyncSession,
        settings: Settings,
        storage: StorageService,
    ) -> None:
        self._session = session
        self._settings = settings
        self._storage = storage
        self._docs = DocumentRepository(session)
        self._collections = CollectionRepository(session)

    async def upload_documents(
        self,
        *,
        user: User,
        files: Sequence[UploadFile],
        collection_id: uuid.UUID | None = None,
    ) -> list[QueuedIngestionTask]:
        if not files:
            raise AppError(
                "At least one PDF or TXT file must be provided.",
                code="NO_FILES_PROVIDED",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        if collection_id is not None:
            collection = await self._collections.get_by_id_and_user(collection_id, user.id)
            if collection is None:
                raise NotFoundError("Collection not found.")

        # Validate all files in memory before persisting any file or DB row
        validated_batch: list[ValidatedUpload] = []
        max_bytes = self._settings.max_upload_size_mb * 1024 * 1024
        for upload in files:
            content = await upload.read(max_bytes + 1)
            validated = validate_upload_bytes(
                upload.filename,
                content,
                max_size_mb=self._settings.max_upload_size_mb,
            )
            validated_batch.append(validated)

        queued_tasks: list[QueuedIngestionTask] = []
        saved_keys: list[str] = []

        try:
            created_doc_ids: list[uuid.UUID] = []
            for item in validated_batch:
                doc_id = uuid.uuid4()
                storage_key = await self._storage.save_private_file(
                    user_id=user.id,
                    document_id=doc_id,
                    extension=item.extension,
                    content=item.content,
                )
                saved_keys.append(storage_key)

                doc = await self._docs.create_document(
                    document_id=doc_id,
                    user_id=user.id,
                    original_filename=item.sanitized_filename,
                    storage_path=storage_key,
                    mime_type=item.mime_type,
                    file_size_bytes=item.size_bytes,
                    sha256_hash=item.sha256_hash,
                )
                job = await self._docs.create_processing_job(
                    document_id=doc.id,
                    user_id=user.id,
                    attempt_number=1,
                )
                created_doc_ids.append(doc.id)
                queued_tasks.append(
                    QueuedIngestionTask(
                        document_id=doc.id,
                        job_id=job.id,
                        response=build_document_response(doc, chunk_count=0, latest_job=job),
                    )
                )

            if collection_id is not None:
                await self._collections.add_documents(collection_id, created_doc_ids)

            await self._session.commit()
        except Exception:
            await self._session.rollback()
            for key in saved_keys:
                await self._storage.delete_private_file(key)
            raise

        return queued_tasks

    async def list_documents(
        self,
        *,
        user: User,
        status_filter: str | None = None,
        collection_id: uuid.UUID | None = None,
    ) -> DocumentListResponse:
        if collection_id is not None:
            collection = await self._collections.get_by_id_and_user(collection_id, user.id)
            if collection is None:
                raise NotFoundError("Collection not found.")

        rows = await self._docs.list_user_documents(
            user.id,
            status_filter=status_filter,
            collection_id=collection_id,
        )
        items = [build_document_response(doc, count, job) for doc, count, job in rows]
        return DocumentListResponse(items=items, total=len(items))

    async def get_document(self, *, user: User, document_id: uuid.UUID) -> DocumentResponse:
        row = await self._docs.get_user_document_with_stats(document_id, user.id)
        if row is None:
            raise NotFoundError("Document not found.")
        doc, count, job = row
        return build_document_response(doc, count, job)

    async def get_private_file(
        self,
        *,
        user: User,
        document_id: uuid.UUID,
    ) -> PrivateDocumentFile:
        doc = await self._docs.get_user_document(document_id, user.id)
        if doc is None:
            raise NotFoundError("Document not found.")
        file_path = self._storage.resolve_existing_file(doc.storage_path)
        return PrivateDocumentFile(
            path=file_path,
            filename=doc.original_filename,
            mime_type=doc.mime_type,
        )

    async def reprocess_document(
        self,
        *,
        user: User,
        document_id: uuid.UUID,
    ) -> QueuedIngestionTask:
        doc = await self._docs.get_user_document(document_id, user.id)
        if doc is None:
            raise NotFoundError("Document not found.")
        if doc.status == DocumentStatus.PROCESSING.value:
            raise ConflictError("Document is currently being processed.")
        if doc.status != DocumentStatus.FAILED.value:
            raise ConflictError("Only failed documents need reprocessing.")

        # Ensure private file still exists before scheduling background work
        self._storage.resolve_existing_file(doc.storage_path)

        prev_attempt = await self._docs.get_latest_attempt_number(doc.id)
        doc.status = DocumentStatus.QUEUED.value
        doc.error_message = None
        job = await self._docs.create_processing_job(
            document_id=doc.id,
            user_id=user.id,
            attempt_number=prev_attempt + 1,
        )
        await self._session.commit()
        await self._session.refresh(doc)
        chunk_count = await self._docs.count_chunks(doc.id)

        return QueuedIngestionTask(
            document_id=doc.id,
            job_id=job.id,
            response=build_document_response(doc, chunk_count=chunk_count, latest_job=job),
        )

    async def delete_document(self, *, user: User, document_id: uuid.UUID) -> None:
        doc = await self._docs.get_user_document(document_id, user.id)
        if doc is None:
            raise NotFoundError("Document not found.")
        storage_key = doc.storage_path
        await self._docs.delete_document(doc)
        await self._session.commit()
        await self._storage.delete_private_file(storage_key)
