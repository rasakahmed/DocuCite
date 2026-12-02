"""Pydantic v2 schemas for user collections and collection-document membership."""

import uuid
from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.schemas.document import DocumentResponse


class CollectionCreateRequest(BaseModel):
    """Payload to create a new collection."""

    name: str = Field(min_length=1, max_length=150)
    description: str | None = Field(default=None, max_length=1000)

    @field_validator("name", mode="before")
    @classmethod
    def strip_name(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value


class CollectionUpdateRequest(BaseModel):
    """Payload to rename or update description of an existing collection."""

    name: str | None = Field(default=None, min_length=1, max_length=150)
    description: str | None = Field(default=None, max_length=1000)

    @field_validator("name", mode="before")
    @classmethod
    def strip_optional_name(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value


class CollectionAddDocumentsRequest(BaseModel):
    """Payload attaching one or more user documents into a collection."""

    document_ids: list[uuid.UUID] = Field(min_length=1, max_length=100)


class CollectionSummaryResponse(BaseModel):
    """Summary representation of a collection with document counts."""

    id: uuid.UUID
    name: str
    description: str | None
    document_count: int
    ready_document_count: int
    created_at: datetime
    updated_at: datetime


class CollectionDetailResponse(CollectionSummaryResponse):
    """Detailed collection representation including attached documents."""

    documents: list[DocumentResponse]


class CollectionListResponse(BaseModel):
    """List of collections owned by the authenticated user."""

    items: list[CollectionSummaryResponse]
    total: int
