"""Configurable retrieval engine supporting vector-only, keyword-only, and hybrid RRF modes."""

import time
import uuid
from dataclasses import dataclass
from typing import Literal

from app.ai.embeddings.embedder import EmbeddingProvider
from app.ai.rrf.fusion import FusedChunk, RetrieverCandidate, fuse_vector_and_keyword
from app.repositories.retrieval_repository import RetrievalRepository

RetrievalMode = Literal["vector", "keyword", "hybrid"]


@dataclass(frozen=True)
class RetrievalConfig:
    """Runtime parameters controlling retrieval mode, pool sizes, and RRF smoothing."""

    mode: RetrievalMode = "hybrid"
    top_k: int = 6
    candidate_k: int = 20
    rrf_k: int = 60
    min_vector_similarity: float | None = None


@dataclass(frozen=True)
class RetrievalOutput:
    """Ranked chunks and timing diagnostics produced by a retrieval execution."""

    query: str
    mode: RetrievalMode
    top_k: int
    candidate_k: int
    rrf_k: int
    latency_ms: int
    chunks: list[FusedChunk]


class RetrievalEngine:
    """Orchestrates dense pgvector search, lexical Postgres FTS, and RRF fusion."""

    def __init__(
        self,
        *,
        repository: RetrievalRepository,
        embedder: EmbeddingProvider,
    ) -> None:
        self._repo = repository
        self._embedder = embedder

    async def retrieve(
        self,
        *,
        user_id: uuid.UUID,
        query: str,
        config: RetrievalConfig,
        collection_id: uuid.UUID | None = None,
        document_id: uuid.UUID | None = None,
    ) -> RetrievalOutput:
        cleaned_query = query.strip()
        if not cleaned_query:
            raise ValueError("Retrieval query must not be empty.")
        if (collection_id is None) == (document_id is None):
            raise ValueError("Exactly one of collection_id or document_id must be specified.")
        if config.top_k < 1:
            raise ValueError("top_k must be >= 1.")
        if config.rrf_k < 1:
            raise ValueError("rrf_k must be >= 1.")

        effective_candidate_k = max(config.candidate_k, config.top_k)
        started = time.perf_counter()

        if config.mode == "vector":
            query_vec = await self._embedder.embed_query(cleaned_query)
            vec_candidates = await self._repo.search_vector(
                user_id=user_id,
                query_embedding=query_vec,
                limit=config.top_k,
                collection_id=collection_id,
                document_id=document_id,
                min_similarity=config.min_vector_similarity,
            )
            ranked = self._wrap_single_arm(vec_candidates, arm="vector")

        elif config.mode == "keyword":
            kw_candidates = await self._repo.search_keyword(
                user_id=user_id,
                query_text=cleaned_query,
                limit=config.top_k,
                collection_id=collection_id,
                document_id=document_id,
            )
            ranked = self._wrap_single_arm(kw_candidates, arm="keyword")

        elif config.mode == "hybrid":
            query_vec = await self._embedder.embed_query(cleaned_query)
            vec_candidates = await self._repo.search_vector(
                user_id=user_id,
                query_embedding=query_vec,
                limit=effective_candidate_k,
                collection_id=collection_id,
                document_id=document_id,
                min_similarity=config.min_vector_similarity,
            )
            kw_candidates = await self._repo.search_keyword(
                user_id=user_id,
                query_text=cleaned_query,
                limit=effective_candidate_k,
                collection_id=collection_id,
                document_id=document_id,
            )
            ranked = fuse_vector_and_keyword(
                vec_candidates,
                kw_candidates,
                rrf_k=config.rrf_k,
                top_k=config.top_k,
            )
        else:
            raise ValueError(f"Unsupported retrieval mode: {config.mode}")

        elapsed_ms = max(0, round((time.perf_counter() - started) * 1000))
        return RetrievalOutput(
            query=cleaned_query,
            mode=config.mode,
            top_k=config.top_k,
            candidate_k=effective_candidate_k,
            rrf_k=config.rrf_k,
            latency_ms=elapsed_ms,
            chunks=ranked,
        )

    @staticmethod
    def _wrap_single_arm(
        candidates: list[RetrieverCandidate],
        *,
        arm: Literal["vector", "keyword"],
    ) -> list[FusedChunk]:
        results: list[FusedChunk] = []
        for rank, c in enumerate(candidates, start=1):
            results.append(
                FusedChunk(
                    chunk_id=c.chunk_id,
                    document_id=c.document_id,
                    document_name=c.document_name,
                    chunk_index=c.chunk_index,
                    page_number=c.page_number,
                    page_end=c.page_end,
                    char_start=c.char_start,
                    char_end=c.char_end,
                    token_count=c.token_count,
                    content=c.content,
                    rank=rank,
                    score=c.raw_score,
                    vector_rank=rank if arm == "vector" else None,
                    vector_score=c.raw_score if arm == "vector" else None,
                    keyword_rank=rank if arm == "keyword" else None,
                    keyword_score=c.raw_score if arm == "keyword" else None,
                )
            )
        return results
