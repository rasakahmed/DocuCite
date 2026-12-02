"""Pydantic v2 request and response schemas for conversations, messages, and verified citations."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class ConversationCreateRequest(BaseModel):
    """Payload to start a conversation scoped to either a collection or a single document."""

    title: str | None = Field(default=None, min_length=1, max_length=255)
    collection_id: uuid.UUID | None = None
    document_id: uuid.UUID | None = None

    @field_validator("title", mode="before")
    @classmethod
    def strip_optional_title(cls, value: object) -> object:
        if isinstance(value, str):
            stripped = value.strip()
            return stripped if stripped else None
        return value

    @model_validator(mode="after")
    def validate_xor_scope(self) -> "ConversationCreateRequest":
        if (self.collection_id is None) == (self.document_id is None):
            raise ValueError("Provide exactly one of 'collection_id' or 'document_id'.")
        return self


class ConversationUpdateRequest(BaseModel):
    """Payload to rename an existing conversation."""

    title: str = Field(min_length=1, max_length=255)

    @field_validator("title", mode="before")
    @classmethod
    def strip_title(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value


class MessageCreateRequest(BaseModel):
    """Payload to ask a question inside a conversation."""

    question: str = Field(min_length=1, max_length=4000)
    retrieval_mode: Literal["vector", "keyword", "hybrid"] | None = None
    top_k: int | None = Field(default=None, ge=1, le=30)
    candidate_k: int | None = Field(default=None, ge=1, le=200)
    rrf_k: int | None = Field(default=None, ge=1, le=500)

    @field_validator("question", mode="before")
    @classmethod
    def strip_question(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value


class CitationResponse(BaseModel):
    """Verified citation attached to an assistant message."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    citation_index: int
    document_id: uuid.UUID
    chunk_id: uuid.UUID
    document_name: str
    page_number: int
    supporting_quote: str
    char_start: int | None
    char_end: int | None
    verification_status: str


class MessageResponse(BaseModel):
    """Single conversation turn (user question or grounded assistant answer)."""

    id: uuid.UUID
    conversation_id: uuid.UUID
    role: Literal["user", "assistant"]
    content: str
    rewritten_query: str | None = None
    retrieval_mode: str | None = None
    is_refusal: bool
    latency_ms: int | None = None
    citations: list[CitationResponse] = Field(default_factory=list)
    created_at: datetime


class ConversationSummaryResponse(BaseModel):
    """Summary metadata for a conversation in the sidebar/history list."""

    id: uuid.UUID
    title: str
    collection_id: uuid.UUID | None
    document_id: uuid.UUID | None
    message_count: int
    created_at: datetime
    updated_at: datetime


class ConversationDetailResponse(ConversationSummaryResponse):
    """Full conversation history with ordered messages and verified citations."""

    messages: list[MessageResponse]


class ConversationListResponse(BaseModel):
    """List of conversations owned by the authenticated user."""

    items: list[ConversationSummaryResponse]
    total: int


class ChatTurnResponse(BaseModel):
    """Completed Q&A turn returning persisted user message, assistant message, and latencies."""

    conversation_id: uuid.UUID
    user_message: MessageResponse
    assistant_message: MessageResponse
    retrieval_latency_ms: int
    generation_latency_ms: int
    total_latency_ms: int
