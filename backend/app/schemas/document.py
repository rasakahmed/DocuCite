"""Pydantic v2 schemas for document uploads, metadata, and ingestion job tracking."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class ProcessingJobResponse(BaseModel):
    """Status snapshot of a document's background ingestion job."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    status: str
    stage: str | None
    attempt_number: int
    chunks_created: int
    error_message: str | None
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime


class DocumentResponse(BaseModel):
    """User-facing document representation including ingestion metadata."""

    id: uuid.UUID
    original_filename: str
    mime_type: str
    file_size_bytes: int
    sha256_hash: str
    page_count: int | None
    status: str
    error_message: str | None
    embedding_model: str | None
    chunk_size: int | None
    chunk_overlap: int | None
    chunk_count: int = 0
    ingested_at: datetime | None
    created_at: datetime
    updated_at: datetime
    latest_job: ProcessingJobResponse | None = None


class DocumentListResponse(BaseModel):
    """List of documents owned by the authenticated user."""

    items: list[DocumentResponse]
    total: int


class DocumentUploadResponse(BaseModel):
    """Response returned when one or more files are uploaded and queued for ingestion."""

    uploaded: list[DocumentResponse]
