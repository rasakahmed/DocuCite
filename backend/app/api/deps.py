"""Shared FastAPI dependencies for authentication, services, and AI providers."""

from typing import Annotated

from fastapi import Cookie, Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.ai.embeddings.embedder import EmbeddingProvider, build_default_embedder
from app.ai.generation.llm_client import LLMProvider, build_llm_provider
from app.core.config import Settings, get_settings
from app.core.database import AsyncSessionLocal, get_db
from app.core.exceptions import UnauthorizedError
from app.core.security import AUTH_COOKIE_NAME
from app.models.user import User
from app.services.auth_service import AuthService
from app.services.chat_service import ChatService
from app.services.collection_service import CollectionService
from app.services.document_service import DocumentService
from app.services.retrieval_service import RetrievalService
from app.services.storage_service import StorageService

bearer_scheme = HTTPBearer(auto_error=False)


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    """Provide session factory for background tasks (overridable in integration tests)."""
    return AsyncSessionLocal


def get_storage_service(
    settings: Annotated[Settings, Depends(get_settings)],
) -> StorageService:
    """Provide private file StorageService."""
    return StorageService(settings.storage_dir)


def get_embedding_provider(
    settings: Annotated[Settings, Depends(get_settings)],
) -> EmbeddingProvider:
    """Provide configured CPU Sentence Transformers embedding provider."""
    return build_default_embedder(settings)


def get_llm_provider(
    settings: Annotated[Settings, Depends(get_settings)],
) -> LLMProvider:
    """Provide configured hosted/local LLM generation provider."""
    return build_llm_provider(settings)


def get_auth_service(
    session: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthService:
    """Provide AuthService wired with request DB session and app settings."""
    return AuthService(session=session, settings=settings)


async def get_current_user(
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)] = None,
    cookie_token: Annotated[str | None, Cookie(alias=AUTH_COOKIE_NAME)] = None,
) -> User:
    """Resolve and verify the currently authenticated User from Bearer header or HttpOnly cookie."""
    raw_token: str | None = None
    if credentials is not None and credentials.scheme.lower() == "bearer":
        raw_token = credentials.credentials
    elif cookie_token:
        raw_token = cookie_token

    if not raw_token:
        raise UnauthorizedError("Authentication required.")

    return await auth_service.authenticate_token(raw_token)


CurrentUser = Annotated[User, Depends(get_current_user)]


def get_document_service(
    session: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    storage: Annotated[StorageService, Depends(get_storage_service)],
) -> DocumentService:
    """Provide DocumentService wired with request DB session, settings, and private storage."""
    return DocumentService(session=session, settings=settings, storage=storage)


def get_collection_service(
    session: Annotated[AsyncSession, Depends(get_db)],
) -> CollectionService:
    """Provide CollectionService wired with request DB session."""
    return CollectionService(session=session)


def get_retrieval_service(
    session: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    embedder: Annotated[EmbeddingProvider, Depends(get_embedding_provider)],
) -> RetrievalService:
    """Provide RetrievalService wired with DB session, settings, and embedding provider."""
    return RetrievalService(session=session, settings=settings, embedder=embedder)


def get_chat_service(
    session: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    embedder: Annotated[EmbeddingProvider, Depends(get_embedding_provider)],
    llm: Annotated[LLMProvider, Depends(get_llm_provider)],
) -> ChatService:
    """Provide ChatService wired with DB session, settings, embedder, and LLM provider."""
    return ChatService(
        session=session,
        settings=settings,
        embedder=embedder,
        llm=llm,
    )
