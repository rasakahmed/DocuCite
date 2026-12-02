"""Unit tests for RetrievalEngine mode routing, candidate sizing, and scope invariants."""

import uuid
from collections.abc import Sequence

import pytest

from app.ai.retrieval import RetrievalConfig, RetrievalEngine
from app.ai.rrf import RetrieverCandidate
from app.repositories.retrieval_repository import RetrievalRepository


class SpyEmbedder:
    """Stub embedder tracking whether query embedding was invoked."""

    def __init__(self) -> None:
        self.query_calls = 0

    @property
    def model_name(self) -> str:
        return "spy-embedder"

    @property
    def dimension(self) -> int:
        return 4

    async def embed_texts(self, texts: Sequence[str]) -> list[list[float]]:
        return [[0.5, 0.5, 0.5, 0.5] for _ in texts]

    async def embed_query(self, query: str) -> list[float]:
        self.query_calls += 1
        return [0.5, 0.5, 0.5, 0.5]


class StubRetrievalRepo(RetrievalRepository):
    """In-memory stub repository recording limits passed to vector and keyword queries."""

    def __init__(self) -> None:
        self.last_vector_limit: int | None = None
        self.last_keyword_limit: int | None = None
        self._doc_id = uuid.UUID("00000000-0000-0000-0000-000000000101")
        self._chunk_a = uuid.UUID("00000000-0000-0000-0000-000000000201")
        self._chunk_b = uuid.UUID("00000000-0000-0000-0000-000000000202")

    async def search_vector(
        self,
        *,
        user_id: uuid.UUID,
        query_embedding: Sequence[float],
        limit: int,
        collection_id: uuid.UUID | None = None,
        document_id: uuid.UUID | None = None,
        min_similarity: float | None = None,
    ) -> list[RetrieverCandidate]:
        self.last_vector_limit = limit
        return [
            RetrieverCandidate(
                chunk_id=self._chunk_a,
                document_id=self._doc_id,
                document_name="doc.pdf",
                chunk_index=0,
                page_number=1,
                page_end=1,
                char_start=0,
                char_end=10,
                token_count=3,
                content="vector hit",
                raw_score=0.88,
            )
        ][:limit]

    async def search_keyword(
        self,
        *,
        user_id: uuid.UUID,
        query_text: str,
        limit: int,
        collection_id: uuid.UUID | None = None,
        document_id: uuid.UUID | None = None,
    ) -> list[RetrieverCandidate]:
        self.last_keyword_limit = limit
        return [
            RetrieverCandidate(
                chunk_id=self._chunk_b,
                document_id=self._doc_id,
                document_name="doc.pdf",
                chunk_index=1,
                page_number=2,
                page_end=2,
                char_start=0,
                char_end=11,
                token_count=3,
                content="keyword hit",
                raw_score=2.45,
            )
        ][:limit]


async def test_keyword_mode_skips_query_embedding() -> None:
    repo = StubRetrievalRepo()
    embedder = SpyEmbedder()
    engine = RetrievalEngine(repository=repo, embedder=embedder)

    output = await engine.retrieve(
        user_id=uuid.uuid4(),
        query="exact term",
        config=RetrievalConfig(mode="keyword", top_k=5),
        collection_id=uuid.uuid4(),
    )

    assert embedder.query_calls == 0
    assert repo.last_vector_limit is None
    assert repo.last_keyword_limit == 5
    assert len(output.chunks) == 1
    assert output.chunks[0].keyword_rank == 1
    assert output.chunks[0].vector_rank is None


async def test_hybrid_mode_raises_candidate_k_to_at_least_top_k() -> None:
    repo = StubRetrievalRepo()
    embedder = SpyEmbedder()
    engine = RetrievalEngine(repository=repo, embedder=embedder)

    output = await engine.retrieve(
        user_id=uuid.uuid4(),
        query="hybrid search",
        config=RetrievalConfig(mode="hybrid", top_k=8, candidate_k=3, rrf_k=40),
        document_id=uuid.uuid4(),
    )

    assert embedder.query_calls == 1
    assert output.candidate_k == 8
    assert repo.last_vector_limit == 8
    assert repo.last_keyword_limit == 8
    assert len(output.chunks) == 2


async def test_engine_enforces_xor_scope_and_non_empty_query() -> None:
    engine = RetrievalEngine(repository=StubRetrievalRepo(), embedder=SpyEmbedder())
    uid = uuid.uuid4()

    with pytest.raises(ValueError, match="not be empty"):
        await engine.retrieve(
            user_id=uid,
            query="   ",
            config=RetrievalConfig(),
            collection_id=uuid.uuid4(),
        )

    with pytest.raises(ValueError, match="Exactly one"):
        await engine.retrieve(user_id=uid, query="valid", config=RetrievalConfig())

    with pytest.raises(ValueError, match="Exactly one"):
        await engine.retrieve(
            user_id=uid,
            query="valid",
            config=RetrievalConfig(),
            collection_id=uuid.uuid4(),
            document_id=uuid.uuid4(),
        )
