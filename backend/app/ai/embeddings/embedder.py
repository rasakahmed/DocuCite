"""Configurable CPU-friendly Sentence Transformers embedding provider."""

import asyncio
import logging
import threading
from collections.abc import Sequence
from functools import lru_cache
from typing import Protocol

from sentence_transformers import SentenceTransformer

from app.core.config import Settings

logger = logging.getLogger(__name__)

_MODEL_LOAD_LOCK = threading.Lock()


class EmbeddingProvider(Protocol):
    """Protocol implemented by real SentenceTransformer and deterministic test embedders."""

    @property
    def model_name(self) -> str: ...

    @property
    def dimension(self) -> int: ...

    async def embed_texts(self, texts: Sequence[str]) -> list[list[float]]: ...

    async def embed_query(self, query: str) -> list[float]: ...


@lru_cache(maxsize=2)
def _load_sentence_transformer(model_name: str) -> SentenceTransformer:
    logger.info("Loading SentenceTransformer model '%s' on CPU...", model_name)
    return SentenceTransformer(model_name, device="cpu")


def get_cached_model(model_name: str) -> SentenceTransformer:
    """Thread-safe lazy loader ensuring weights are loaded once per process."""
    with _MODEL_LOAD_LOCK:
        return _load_sentence_transformer(model_name)


class SentenceTransformerEmbedder:
    """Batched CPU embedding provider offloading inference via asyncio.to_thread."""

    def __init__(
        self,
        model_name: str = "sentence-transformers/all-MiniLM-L6-v2",
        dimension: int = 384,
        batch_size: int = 32,
    ) -> None:
        self._model_name = model_name
        self._dimension = dimension
        self._batch_size = batch_size

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def dimension(self) -> int:
        return self._dimension

    def _encode_sync(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        model = get_cached_model(self._model_name)
        matrix = model.encode(
            texts,
            batch_size=self._batch_size,
            normalize_embeddings=True,
            show_progress_bar=False,
            convert_to_numpy=True,
        )
        vectors: list[list[float]] = matrix.tolist()
        if vectors and len(vectors[0]) != self._dimension:
            raise ValueError(
                f"Embedding dimension mismatch: expected {self._dimension}, "
                f"got {len(vectors[0])} from '{self._model_name}'."
            )
        return vectors

    async def embed_texts(self, texts: Sequence[str]) -> list[list[float]]:
        """Encode a batch of text chunks asynchronously without blocking the event loop."""
        return await asyncio.to_thread(self._encode_sync, list(texts))

    async def embed_query(self, query: str) -> list[float]:
        """Encode a single search query asynchronously."""
        vectors = await self.embed_texts([query])
        return vectors[0]


def build_default_embedder(settings: Settings) -> SentenceTransformerEmbedder:
    """Construct SentenceTransformerEmbedder from application settings."""
    return SentenceTransformerEmbedder(
        model_name=settings.embedding_model_name,
        dimension=settings.embedding_dimension,
        batch_size=settings.embedding_batch_size,
    )
