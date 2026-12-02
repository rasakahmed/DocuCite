"""Domain service enforcing ownership checks and executing configurable retrieval."""

from dataclasses import asdict

from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.embeddings.embedder import EmbeddingProvider
from app.ai.retrieval.engine import RetrievalConfig, RetrievalEngine, RetrievalOutput
from app.core.config import Settings
from app.core.exceptions import NotFoundError
from app.models.user import User
from app.repositories.collection_repository import CollectionRepository
from app.repositories.document_repository import DocumentRepository
from app.repositories.retrieval_repository import RetrievalRepository
from app.schemas.retrieval import (
    RetrievalSearchRequest,
    RetrievalSearchResponse,
    RetrievedChunkResponse,
)


class RetrievalService:
    """Validates collection/document ownership and delegates to RetrievalEngine."""

    def __init__(
        self,
        *,
        session: AsyncSession,
        settings: Settings,
        embedder: EmbeddingProvider,
    ) -> None:
        self._settings = settings
        self._collections = CollectionRepository(session)
        self._documents = DocumentRepository(session)
        self._engine = RetrievalEngine(
            repository=RetrievalRepository(session),
            embedder=embedder,
        )

    async def search(
        self,
        *,
        user: User,
        payload: RetrievalSearchRequest,
    ) -> RetrievalSearchResponse:
        if payload.collection_id is not None:
            collection = await self._collections.get_by_id_and_user(
                payload.collection_id,
                user.id,
            )
            if collection is None:
                raise NotFoundError("Collection not found.")
        elif payload.document_id is not None:
            document = await self._documents.get_user_document(
                payload.document_id,
                user.id,
            )
            if document is None:
                raise NotFoundError("Document not found.")

        config = RetrievalConfig(
            mode=payload.mode or self._settings.retrieval_default_mode,
            top_k=payload.top_k or self._settings.retrieval_top_k,
            candidate_k=payload.candidate_k or self._settings.retrieval_candidate_k,
            rrf_k=payload.rrf_k or self._settings.rrf_k,
            min_vector_similarity=payload.min_vector_similarity,
        )

        output: RetrievalOutput = await self._engine.retrieve(
            user_id=user.id,
            query=payload.query,
            config=config,
            collection_id=payload.collection_id,
            document_id=payload.document_id,
        )

        items = [RetrievedChunkResponse(**asdict(chunk)) for chunk in output.chunks]
        return RetrievalSearchResponse(
            query=output.query,
            mode=output.mode,
            top_k=output.top_k,
            candidate_k=output.candidate_k,
            rrf_k=output.rrf_k,
            latency_ms=output.latency_ms,
            total=len(items),
            results=items,
        )
