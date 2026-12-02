"""Grounded chat orchestration service: conversations, RAG turn execution, and SSE streaming."""

import json
import time
import uuid
from collections.abc import AsyncIterator, Sequence

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.ai.embeddings.embedder import EmbeddingProvider
from app.ai.generation.generator import GroundedGenerator
from app.ai.generation.llm_client import LLMProvider
from app.ai.generation.query_rewriter import QueryRewriter
from app.ai.retrieval.engine import RetrievalConfig, RetrievalEngine
from app.core.config import Settings
from app.core.exceptions import AppError, NotFoundError
from app.models.conversation import Conversation, Message, MessageCitation
from app.models.user import User
from app.repositories.collection_repository import CollectionRepository
from app.repositories.conversation_repository import ConversationRepository
from app.repositories.document_repository import DocumentRepository
from app.repositories.retrieval_repository import RetrievalRepository
from app.schemas.conversation import (
    ChatTurnResponse,
    CitationResponse,
    ConversationCreateRequest,
    ConversationDetailResponse,
    ConversationListResponse,
    ConversationSummaryResponse,
    ConversationUpdateRequest,
    MessageCreateRequest,
    MessageResponse,
)


def _derive_auto_title(question: str) -> str:
    compact = " ".join(question.strip().split())
    if len(compact) <= 72:
        return compact
    return f"{compact[:69].rstrip()}..."


def _format_sse(event: str, data: dict[str, object]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, default=str)}\n\n"


def _chunk_text_for_stream(text: str, words_per_chunk: int = 5) -> list[str]:
    """Split verified answer text into smooth word-preserving slices for SSE streaming."""
    if not text:
        return []
    tokens = text.split(" ")
    slices: list[str] = []
    for idx in range(0, len(tokens), words_per_chunk):
        part = " ".join(tokens[idx : idx + words_per_chunk])
        if idx + words_per_chunk < len(tokens):
            part += " "
        slices.append(part)
    return slices


def _to_message_response(
    msg: Message,
    citations: Sequence[MessageCitation] | None = None,
) -> MessageResponse:
    resolved_citations = citations if citations is not None else msg.citations
    role_literal = "user" if msg.role == "user" else "assistant"
    return MessageResponse(
        id=msg.id,
        conversation_id=msg.conversation_id,
        role=role_literal,
        content=msg.content,
        rewritten_query=msg.rewritten_query,
        retrieval_mode=msg.retrieval_mode,
        is_refusal=msg.is_refusal,
        latency_ms=msg.latency_ms,
        citations=[CitationResponse.model_validate(c) for c in resolved_citations],
        created_at=msg.created_at,
    )


def _to_summary_response(conv: Conversation, message_count: int) -> ConversationSummaryResponse:
    return ConversationSummaryResponse(
        id=conv.id,
        title=conv.title,
        collection_id=conv.collection_id,
        document_id=conv.document_id,
        message_count=message_count,
        created_at=conv.created_at,
        updated_at=conv.updated_at,
    )


class ChatService:
    """Coordinates conversation CRUD, grounded RAG execution, and SSE streaming."""

    def __init__(
        self,
        *,
        session: AsyncSession,
        settings: Settings,
        embedder: EmbeddingProvider,
        llm: LLMProvider,
    ) -> None:
        self._session = session
        self._settings = settings
        self._embedder = embedder
        self._llm = llm
        self._conversations = ConversationRepository(session)
        self._collections = CollectionRepository(session)
        self._documents = DocumentRepository(session)

    async def create_conversation(
        self,
        *,
        user: User,
        payload: ConversationCreateRequest,
    ) -> ConversationSummaryResponse:
        if payload.collection_id is not None:
            collection = await self._collections.get_by_id_and_user(payload.collection_id, user.id)
            if collection is None:
                raise NotFoundError("Collection not found.")
        elif payload.document_id is not None:
            document = await self._documents.get_user_document(payload.document_id, user.id)
            if document is None:
                raise NotFoundError("Document not found.")

        conv = await self._conversations.create_conversation(
            user_id=user.id,
            title=payload.title or "New Conversation",
            collection_id=payload.collection_id,
            document_id=payload.document_id,
        )
        await self._session.commit()
        return _to_summary_response(conv, 0)

    async def list_conversations(
        self,
        *,
        user: User,
        collection_id: uuid.UUID | None = None,
        document_id: uuid.UUID | None = None,
    ) -> ConversationListResponse:
        rows = await self._conversations.list_for_user(
            user.id,
            collection_id=collection_id,
            document_id=document_id,
        )
        items = [_to_summary_response(conv, count) for conv, count in rows]
        return ConversationListResponse(items=items, total=len(items))

    async def get_conversation(
        self,
        *,
        user: User,
        conversation_id: uuid.UUID,
    ) -> ConversationDetailResponse:
        conv = await self._conversations.get_detail_by_id_and_user(conversation_id, user.id)
        if conv is None:
            raise NotFoundError("Conversation not found.")
        messages = [_to_message_response(m) for m in conv.messages]
        return ConversationDetailResponse(
            id=conv.id,
            title=conv.title,
            collection_id=conv.collection_id,
            document_id=conv.document_id,
            message_count=len(messages),
            messages=messages,
            created_at=conv.created_at,
            updated_at=conv.updated_at,
        )

    async def rename_conversation(
        self,
        *,
        user: User,
        conversation_id: uuid.UUID,
        payload: ConversationUpdateRequest,
    ) -> ConversationSummaryResponse:
        conv = await self._conversations.get_by_id_and_user(conversation_id, user.id)
        if conv is None:
            raise NotFoundError("Conversation not found.")
        await self._conversations.touch_conversation(conv, new_title=payload.title)
        await self._session.commit()
        await self._session.refresh(conv)
        msg_count = await self._conversations.count_messages(conv.id)
        return _to_summary_response(conv, msg_count)

    async def delete_conversation(
        self,
        *,
        user: User,
        conversation_id: uuid.UUID,
    ) -> None:
        conv = await self._conversations.get_by_id_and_user(conversation_id, user.id)
        if conv is None:
            raise NotFoundError("Conversation not found.")
        await self._conversations.delete(conv)
        await self._session.commit()

    async def ensure_conversation_owned(
        self,
        *,
        user: User,
        conversation_id: uuid.UUID,
    ) -> Conversation:
        conv = await self._conversations.get_by_id_and_user(conversation_id, user.id)
        if conv is None:
            raise NotFoundError("Conversation not found.")
        return conv

    async def ask_question(
        self,
        *,
        user: User,
        conversation_id: uuid.UUID,
        payload: MessageCreateRequest,
    ) -> ChatTurnResponse:
        turn_started = time.perf_counter()
        conv = await self.ensure_conversation_owned(user=user, conversation_id=conversation_id)

        # Fetch prior turns before inserting current user question
        recent_turns = await self._conversations.get_recent_turns(conv.id, limit=6)
        should_auto_title = conv.title == "New Conversation" and not recent_turns

        user_msg = await self._conversations.create_message(
            conversation_id=conv.id,
            role="user",
            content=payload.question,
        )

        # 1. Rewrite follow-up into standalone retrieval query (skips LLM on Turn 1)
        rewriter = QueryRewriter(self._llm)
        standalone_query = await rewriter.rewrite(
            latest_question=payload.question,
            recent_turns=recent_turns,
        )

        # 2. Retrieve candidate chunks via vector, keyword, or hybrid RRF
        retrieval_config = RetrievalConfig(
            mode=payload.retrieval_mode or self._settings.retrieval_default_mode,
            top_k=payload.top_k or self._settings.retrieval_top_k,
            candidate_k=payload.candidate_k or self._settings.retrieval_candidate_k,
            rrf_k=payload.rrf_k or self._settings.rrf_k,
        )
        retrieval_engine = RetrievalEngine(
            repository=RetrievalRepository(self._session),
            embedder=self._embedder,
        )
        retrieval_output = await retrieval_engine.retrieve(
            user_id=user.id,
            query=standalone_query,
            config=retrieval_config,
            collection_id=conv.collection_id,
            document_id=conv.document_id,
        )

        # 3. Load authoritative DB chunk records for deterministic citation verification
        retrieved_uuids = [c.chunk_id for c in retrieval_output.chunks]
        stored_records = await self._conversations.fetch_stored_chunk_records(
            retrieved_uuids,
            user.id,
        )

        # 4. Generate grounded answer + enforce sufficiency & 4-check citation verification
        generator = GroundedGenerator(llm=self._llm)
        outcome = await generator.generate_grounded_answer(
            user_id=user.id,
            original_question=payload.question,
            standalone_query=standalone_query,
            retrieved_chunks=retrieval_output.chunks,
            stored_chunks_by_id=stored_records,
        )

        total_ms = max(0, round((time.perf_counter() - turn_started) * 1000))
        assistant_msg = await self._conversations.create_message(
            conversation_id=conv.id,
            role="assistant",
            content=outcome.answer,
            rewritten_query=standalone_query,
            retrieval_mode=retrieval_config.mode,
            is_refusal=outcome.is_refusal,
            latency_ms=total_ms,
            retrieved_chunk_ids=[str(cid) for cid in retrieved_uuids],
        )
        saved_citations = await self._conversations.create_message_citations(
            message_id=assistant_msg.id,
            verified_citations=outcome.citations,
        )
        await self._conversations.touch_conversation(
            conv,
            new_title=_derive_auto_title(payload.question) if should_auto_title else None,
        )
        await self._session.commit()

        return ChatTurnResponse(
            conversation_id=conv.id,
            user_message=_to_message_response(user_msg, citations=[]),
            assistant_message=_to_message_response(assistant_msg, citations=saved_citations),
            retrieval_latency_ms=retrieval_output.latency_ms,
            generation_latency_ms=outcome.generation_latency_ms,
            total_latency_ms=total_ms,
        )


async def stream_chat_turn_events(
    *,
    user_id: uuid.UUID,
    conversation_id: uuid.UUID,
    payload: MessageCreateRequest,
    session_factory: async_sessionmaker[AsyncSession],
    settings: Settings,
    embedder: EmbeddingProvider,
    llm: LLMProvider,
) -> AsyncIterator[str]:
    """Execute a chat turn in an isolated session and emit verified SSE events."""
    yield _format_sse("status", {"stage": "processing"})
    try:
        async with session_factory() as session:
            user = await session.get(User, user_id)
            if user is None:
                yield _format_sse("error", {"code": "UNAUTHORIZED", "message": "User not found."})
                return

            service = ChatService(
                session=session,
                settings=settings,
                embedder=embedder,
                llm=llm,
            )
            turn = await service.ask_question(
                user=user,
                conversation_id=conversation_id,
                payload=payload,
            )

        yield _format_sse(
            "metadata",
            {
                "conversation_id": str(turn.conversation_id),
                "user_message_id": str(turn.user_message.id),
                "assistant_message_id": str(turn.assistant_message.id),
                "rewritten_query": turn.assistant_message.rewritten_query,
                "retrieval_mode": turn.assistant_message.retrieval_mode,
                "is_refusal": turn.assistant_message.is_refusal,
            },
        )

        for chunk_text in _chunk_text_for_stream(turn.assistant_message.content):
            yield _format_sse("delta", {"content": chunk_text})

        yield _format_sse(
            "citations",
            {
                "citations": [
                    c.model_dump(mode="json") for c in turn.assistant_message.citations
                ]
            },
        )
        yield _format_sse("done", turn.model_dump(mode="json"))

    except AppError as exc:
        yield _format_sse("error", {"code": exc.code, "message": exc.message})
    except Exception:
        yield _format_sse(
            "error",
            {
                "code": "INTERNAL_SERVER_ERROR",
                "message": "An unexpected error occurred while generating the answer.",
            },
        )
