"""Dashboard aggregation service (read-only, per-user scoped)."""

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.document import DocumentStatus
from app.models.user import User
from app.repositories.collection_repository import CollectionRepository
from app.repositories.conversation_repository import ConversationRepository
from app.repositories.document_repository import DocumentRepository
from app.schemas.conversation import ConversationSummaryResponse
from app.schemas.dashboard import DashboardCounts, DashboardSummaryResponse
from app.services.document_service import build_document_response

RECENT_LIMIT = 5
ACTIVE_LIMIT = 10


class DashboardService:
    """Builds the workspace summary shown on the dashboard."""

    def __init__(self, session: AsyncSession) -> None:
        self._documents = DocumentRepository(session)
        self._collections = CollectionRepository(session)
        self._conversations = ConversationRepository(session)

    async def get_summary(self, *, user: User) -> DashboardSummaryResponse:
        status_counts = await self._documents.count_user_documents_by_status(user.id)
        in_progress = status_counts.get(DocumentStatus.QUEUED.value, 0) + status_counts.get(
            DocumentStatus.PROCESSING.value, 0
        )

        counts = DashboardCounts(
            documents_total=sum(status_counts.values()),
            documents_ready=status_counts.get(DocumentStatus.READY.value, 0),
            documents_in_progress=in_progress,
            documents_failed=status_counts.get(DocumentStatus.FAILED.value, 0),
            chunks_total=await self._documents.count_user_chunks(user.id),
            collections_total=await self._collections.count_for_user(user.id),
            conversations_total=await self._conversations.count_for_user(user.id),
        )

        recent_docs = await self._documents.list_recent_user_documents(
            user.id, limit=RECENT_LIMIT
        )
        active_docs = await self._documents.list_recent_user_documents(
            user.id,
            limit=ACTIVE_LIMIT,
            statuses=[DocumentStatus.QUEUED.value, DocumentStatus.PROCESSING.value],
        )
        recent_convs = await self._conversations.list_for_user(user.id, limit=RECENT_LIMIT)

        return DashboardSummaryResponse(
            counts=counts,
            recent_documents=[build_document_response(d, c, j) for d, c, j in recent_docs],
            active_documents=[build_document_response(d, c, j) for d, c, j in active_docs],
            recent_conversations=[
                ConversationSummaryResponse(
                    id=conv.id,
                    title=conv.title,
                    collection_id=conv.collection_id,
                    document_id=conv.document_id,
                    message_count=msg_count,
                    created_at=conv.created_at,
                    updated_at=conv.updated_at,
                )
                for conv, msg_count in recent_convs
            ],
        )
