"""Repository for Conversations, Messages, MessageCitations, and DB chunk resolution."""

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.ai.citation_verification.verifier import StoredChunkRecord, VerifiedCitationResult
from app.models.conversation import Conversation, Message, MessageCitation
from app.models.document import Document, DocumentChunk


class ConversationRepository:
    """Async SQLAlchemy repository enforcing per-user conversation isolation."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create_conversation(
        self,
        *,
        user_id: uuid.UUID,
        title: str,
        collection_id: uuid.UUID | None,
        document_id: uuid.UUID | None,
    ) -> Conversation:
        conv = Conversation(
            user_id=user_id,
            title=title,
            collection_id=collection_id,
            document_id=document_id,
        )
        self._session.add(conv)
        await self._session.flush()
        await self._session.refresh(conv)
        return conv

    async def get_by_id_and_user(
        self,
        conversation_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> Conversation | None:
        result = await self._session.execute(
            select(Conversation).where(
                Conversation.id == conversation_id,
                Conversation.user_id == user_id,
            )
        )
        return result.scalar_one_or_none()

    async def get_detail_by_id_and_user(
        self,
        conversation_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> Conversation | None:
        result = await self._session.execute(
            select(Conversation)
            .where(
                Conversation.id == conversation_id,
                Conversation.user_id == user_id,
            )
            .options(selectinload(Conversation.messages).selectinload(Message.citations))
        )
        return result.scalar_one_or_none()

    async def list_for_user(
        self,
        user_id: uuid.UUID,
        *,
        collection_id: uuid.UUID | None = None,
        document_id: uuid.UUID | None = None,
        limit: int | None = None,
    ) -> list[tuple[Conversation, int]]:
        stmt = (
            select(Conversation, func.count(Message.id))
            .outerjoin(Message, Message.conversation_id == Conversation.id)
            .where(Conversation.user_id == user_id)
        )
        if collection_id is not None:
            stmt = stmt.where(Conversation.collection_id == collection_id)
        if document_id is not None:
            stmt = stmt.where(Conversation.document_id == document_id)

        stmt = stmt.group_by(Conversation.id).order_by(Conversation.updated_at.desc())
        if limit is not None:
            stmt = stmt.limit(limit)
        rows = (await self._session.execute(stmt)).all()
        return [(row[0], int(row[1])) for row in rows]

    async def count_for_user(self, user_id: uuid.UUID) -> int:
        result = await self._session.execute(
            select(func.count(Conversation.id)).where(Conversation.user_id == user_id)
        )
        return int(result.scalar_one())

    async def count_messages(self, conversation_id: uuid.UUID) -> int:
        result = await self._session.execute(
            select(func.count(Message.id)).where(Message.conversation_id == conversation_id)
        )
        return int(result.scalar_one())

    async def get_recent_turns(
        self,
        conversation_id: uuid.UUID,
        *,
        limit: int = 6,
    ) -> list[tuple[str, str]]:
        """Fetch most recent (role, content) pairs ordered chronologically."""
        result = await self._session.execute(
            select(Message.role, Message.content)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at.desc())
            .limit(limit)
        )
        rows = list(result.all())
        rows.reverse()
        return [(str(role), str(content)) for role, content in rows]

    async def fetch_stored_chunk_records(
        self,
        chunk_ids: Sequence[uuid.UUID],
        user_id: uuid.UUID,
    ) -> dict[uuid.UUID, StoredChunkRecord]:
        """Load authoritative DocumentChunk + Document metadata directly from PostgreSQL."""
        if not chunk_ids:
            return {}

        stmt = (
            select(DocumentChunk, Document.original_filename)
            .join(Document, Document.id == DocumentChunk.document_id)
            .where(
                DocumentChunk.id.in_(list(chunk_ids)),
                DocumentChunk.user_id == user_id,
                Document.user_id == user_id,
            )
        )
        rows = (await self._session.execute(stmt)).all()
        records: dict[uuid.UUID, StoredChunkRecord] = {}
        for chunk, doc_name in rows:
            records[chunk.id] = StoredChunkRecord(
                chunk_id=chunk.id,
                document_id=chunk.document_id,
                user_id=chunk.user_id,
                document_name=str(doc_name),
                page_number=chunk.page_number,
                content=chunk.content,
            )
        return records

    async def create_message(
        self,
        *,
        conversation_id: uuid.UUID,
        role: str,
        content: str,
        rewritten_query: str | None = None,
        retrieval_mode: str | None = None,
        is_refusal: bool = False,
        latency_ms: int | None = None,
        retrieved_chunk_ids: list[str] | None = None,
    ) -> Message:
        msg = Message(
            conversation_id=conversation_id,
            role=role,
            content=content,
            rewritten_query=rewritten_query,
            retrieval_mode=retrieval_mode,
            is_refusal=is_refusal,
            latency_ms=latency_ms,
            retrieved_chunk_ids=retrieved_chunk_ids,
        )
        self._session.add(msg)
        await self._session.flush()
        await self._session.refresh(msg)
        return msg

    async def create_message_citations(
        self,
        *,
        message_id: uuid.UUID,
        verified_citations: Sequence[VerifiedCitationResult],
    ) -> list[MessageCitation]:
        created: list[MessageCitation] = []
        for item in verified_citations:
            citation = MessageCitation(
                message_id=message_id,
                chunk_id=item.chunk_id,
                document_id=item.document_id,
                citation_index=item.citation_index,
                document_name=item.document_name,
                page_number=item.page_number,
                supporting_quote=item.supporting_quote,
                char_start=item.char_start,
                char_end=item.char_end,
                verification_status=item.verification_status,
            )
            self._session.add(citation)
            created.append(citation)
        if created:
            await self._session.flush()
            for c in created:
                await self._session.refresh(c)
        return created

    async def touch_conversation(
        self,
        conversation: Conversation,
        *,
        new_title: str | None = None,
    ) -> None:
        if new_title:
            conversation.title = new_title
        conversation.updated_at = datetime.now(UTC)
        self._session.add(conversation)
        await self._session.flush()

    async def delete(self, conversation: Conversation) -> None:
        await self._session.delete(conversation)
        await self._session.flush()
