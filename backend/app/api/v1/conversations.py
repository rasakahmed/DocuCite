"""Conversation history CRUD, grounded Q&A, and SSE streaming HTTP routes."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.ai.embeddings.embedder import EmbeddingProvider
from app.ai.generation.llm_client import LLMProvider
from app.api.deps import (
    CurrentUser,
    get_chat_service,
    get_embedding_provider,
    get_llm_provider,
    get_session_factory,
)
from app.core.config import Settings, get_settings
from app.core.rate_limit import enforce_chat_rate_limit
from app.schemas.conversation import (
    ChatTurnResponse,
    ConversationCreateRequest,
    ConversationDetailResponse,
    ConversationListResponse,
    ConversationSummaryResponse,
    ConversationUpdateRequest,
    MessageCreateRequest,
)
from app.services.chat_service import ChatService, stream_chat_turn_events

router = APIRouter(prefix="/conversations", tags=["conversations"])


@router.post(
    "",
    response_model=ConversationSummaryResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Start a new conversation scoped to a collection or single document",
)
async def create_conversation(
    payload: ConversationCreateRequest,
    current_user: CurrentUser,
    service: Annotated[ChatService, Depends(get_chat_service)],
) -> ConversationSummaryResponse:
    return await service.create_conversation(user=current_user, payload=payload)


@router.get(
    "",
    response_model=ConversationListResponse,
    summary="List conversations owned by the authenticated user",
)
async def list_conversations(
    current_user: CurrentUser,
    service: Annotated[ChatService, Depends(get_chat_service)],
    collection_id: Annotated[uuid.UUID | None, Query()] = None,
    document_id: Annotated[uuid.UUID | None, Query()] = None,
) -> ConversationListResponse:
    return await service.list_conversations(
        user=current_user,
        collection_id=collection_id,
        document_id=document_id,
    )


@router.get(
    "/{conversation_id}",
    response_model=ConversationDetailResponse,
    summary="Get full conversation history including messages and verified citations",
)
async def get_conversation(
    conversation_id: uuid.UUID,
    current_user: CurrentUser,
    service: Annotated[ChatService, Depends(get_chat_service)],
) -> ConversationDetailResponse:
    return await service.get_conversation(user=current_user, conversation_id=conversation_id)


@router.patch(
    "/{conversation_id}",
    response_model=ConversationSummaryResponse,
    summary="Rename a conversation",
)
async def rename_conversation(
    conversation_id: uuid.UUID,
    payload: ConversationUpdateRequest,
    current_user: CurrentUser,
    service: Annotated[ChatService, Depends(get_chat_service)],
) -> ConversationSummaryResponse:
    return await service.rename_conversation(
        user=current_user,
        conversation_id=conversation_id,
        payload=payload,
    )


@router.delete(
    "/{conversation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a conversation and all its messages and citations",
)
async def delete_conversation(
    conversation_id: uuid.UUID,
    current_user: CurrentUser,
    service: Annotated[ChatService, Depends(get_chat_service)],
) -> Response:
    await service.delete_conversation(user=current_user, conversation_id=conversation_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{conversation_id}/messages",
    response_model=ChatTurnResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_chat_rate_limit)],
    summary="Ask a grounded question and return persisted answer + verified citations",
)
async def ask_conversation_question(
    conversation_id: uuid.UUID,
    payload: MessageCreateRequest,
    current_user: CurrentUser,
    service: Annotated[ChatService, Depends(get_chat_service)],
) -> ChatTurnResponse:
    return await service.ask_question(
        user=current_user,
        conversation_id=conversation_id,
        payload=payload,
    )


@router.post(
    "/{conversation_id}/messages/stream",
    dependencies=[Depends(enforce_chat_rate_limit)],
    summary="Ask a grounded question and stream verified SSE events",
)
async def stream_conversation_question(
    conversation_id: uuid.UUID,
    payload: MessageCreateRequest,
    current_user: CurrentUser,
    service: Annotated[ChatService, Depends(get_chat_service)],
    settings: Annotated[Settings, Depends(get_settings)],
    embedder: Annotated[EmbeddingProvider, Depends(get_embedding_provider)],
    llm: Annotated[LLMProvider, Depends(get_llm_provider)],
    session_factory: Annotated[async_sessionmaker[AsyncSession], Depends(get_session_factory)],
) -> StreamingResponse:
    # Eagerly verify ownership so unauthorized/missing IDs return HTTP 404 before opening SSE stream
    await service.ensure_conversation_owned(user=current_user, conversation_id=conversation_id)

    event_generator = stream_chat_turn_events(
        user_id=current_user.id,
        conversation_id=conversation_id,
        payload=payload,
        session_factory=session_factory,
        settings=settings,
        embedder=embedder,
        llm=llm,
    )
    return StreamingResponse(
        event_generator,
        media_type="text/event-stream",
        headers={
            # no-transform stops proxies / Next.js compression from buffering the stream
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
