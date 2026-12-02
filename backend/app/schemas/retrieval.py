"""Pydantic v2 request and response schemas for configurable retrieval."""

import uuid
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator


class RetrievalSearchRequest(BaseModel):
    """Request payload for vector, keyword, or hybrid RRF chunk retrieval."""

    query: str = Field(min_length=1, max_length=2000)
    collection_id: uuid.UUID | None = None
    document_id: uuid.UUID | None = None
    mode: Literal["vector", "keyword", "hybrid"] | None = None
    top_k: int | None = Field(default=None, ge=1, le=50)
    candidate_k: int | None = Field(default=None, ge=1, le=200)
    rrf_k: int | None = Field(default=None, ge=1, le=500)
    min_vector_similarity: float | None = Field(default=None, ge=-1.0, le=1.0)

    @field_validator("query", mode="before")
    @classmethod
    def strip_query(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value

    @model_validator(mode="after")
    def validate_xor_scope(self) -> "RetrievalSearchRequest":
        if (self.collection_id is None) == (self.document_id is None):
            raise ValueError("Provide exactly one of 'collection_id' or 'document_id'.")
        return self


class RetrievedChunkResponse(BaseModel):
    """Single ranked document chunk with page provenance and per-retriever score breakdown."""

    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_name: str
    chunk_index: int
    page_number: int
    page_end: int | None
    char_start: int
    char_end: int
    token_count: int
    content: str
    rank: int
    score: float
    vector_rank: int | None = None
    vector_score: float | None = None
    keyword_rank: int | None = None
    keyword_score: float | None = None


class RetrievalSearchResponse(BaseModel):
    """Response returned by POST /api/v1/retrieval/search."""

    query: str
    mode: Literal["vector", "keyword", "hybrid"]
    top_k: int
    candidate_k: int
    rrf_k: int
    latency_ms: int
    total: int
    results: list[RetrievedChunkResponse]
