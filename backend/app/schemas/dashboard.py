"""Pydantic v2 schemas for the dashboard summary endpoint."""

from pydantic import BaseModel

from app.schemas.conversation import ConversationSummaryResponse
from app.schemas.document import DocumentResponse


class DashboardCounts(BaseModel):
    """Aggregate counters for the authenticated user's workspace."""

    documents_total: int
    documents_ready: int
    documents_in_progress: int
    documents_failed: int
    chunks_total: int
    collections_total: int
    conversations_total: int


class DashboardSummaryResponse(BaseModel):
    """Workspace overview: counts, recent activity, and active ingestion jobs."""

    counts: DashboardCounts
    recent_documents: list[DocumentResponse]
    recent_conversations: list[ConversationSummaryResponse]
    active_documents: list[DocumentResponse]
