"""PostgreSQL retrieval repository for pgvector cosine search and GIN full-text search."""

import uuid
from collections.abc import Sequence

from sqlalchemy import Select, Text, cast, func, select
from sqlalchemy.dialects.postgresql import TSQUERY
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.rrf.fusion import RetrieverCandidate
from app.models.collection import CollectionDocument
from app.models.document import Document, DocumentChunk, DocumentStatus


class RetrievalRepository:
    """Executes tenant-isolated, ready-only vector and keyword retrieval queries."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def _apply_scope_and_ownership(
        self,
        stmt: Select[DocumentChunk, str, float],
        *,
        user_id: uuid.UUID,
        collection_id: uuid.UUID | None,
        document_id: uuid.UUID | None,
    ) -> Select[DocumentChunk, str, float]:
        if (collection_id is None) == (document_id is None):
            raise ValueError("Exactly one of collection_id or document_id must be provided.")

        scoped = stmt.where(
            DocumentChunk.user_id == user_id,
            Document.user_id == user_id,
            Document.status == DocumentStatus.READY.value,
        )
        if collection_id is not None:
            scoped = scoped.join(
                CollectionDocument,
                CollectionDocument.document_id == Document.id,
            ).where(CollectionDocument.collection_id == collection_id)
        else:
            scoped = scoped.where(DocumentChunk.document_id == document_id)
        return scoped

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
        """Retrieve top chunks ordered by pgvector cosine distance using the HNSW index."""
        if limit < 1:
            return []

        distance_expr = DocumentChunk.embedding.cosine_distance(list(query_embedding))
        similarity_expr = (1.0 - distance_expr).label("vector_similarity")

        base_stmt: Select[DocumentChunk, str, float] = select(
            DocumentChunk,
            Document.original_filename,
            similarity_expr,
        ).join(Document, Document.id == DocumentChunk.document_id)

        stmt = self._apply_scope_and_ownership(
            base_stmt,
            user_id=user_id,
            collection_id=collection_id,
            document_id=document_id,
        )

        if min_similarity is not None:
            max_distance = 1.0 - min_similarity
            stmt = stmt.where(distance_expr <= max_distance)

        # ORDER BY cosine_distance ASC directly so PostgreSQL uses ix_document_chunks_embedding_hnsw
        stmt = stmt.order_by(distance_expr.asc(), DocumentChunk.id.asc()).limit(limit)

        rows = (await self._session.execute(stmt)).all()
        return [
            self._row_to_candidate(chunk=row[0], doc_name=str(row[1]), score=float(row[2]))
            for row in rows
        ]

    async def search_keyword(
        self,
        *,
        user_id: uuid.UUID,
        query_text: str,
        limit: int,
        collection_id: uuid.UUID | None = None,
        document_id: uuid.UUID | None = None,
    ) -> list[RetrieverCandidate]:
        """Retrieve top chunks via PostgreSQL FTS GIN index and cover-density ranking."""
        cleaned_query = query_text.strip()
        if limit < 1 or not cleaned_query:
            return []

        plain_tsq = func.plainto_tsquery("english", cleaned_query)
        lexeme_count_result = await self._session.execute(select(func.numnode(plain_tsq)))
        if int(lexeme_count_result.scalar_one() or 0) == 0:
            return []

        # Disjunctive stem recall (GIN '|') + 2x boost for full/phrase websearch matches
        or_tsq = cast(func.replace(cast(plain_tsq, Text), " & ", " | "), TSQUERY)
        strict_tsq = func.websearch_to_tsquery("english", cleaned_query)

        kw_score_expr = (
            func.ts_rank_cd(DocumentChunk.content_tsv, strict_tsq, 1) * 2.0
            + func.ts_rank_cd(DocumentChunk.content_tsv, or_tsq, 1)
        ).label("keyword_score")

        base_stmt: Select[DocumentChunk, str, float] = select(
            DocumentChunk,
            Document.original_filename,
            kw_score_expr,
        ).join(Document, Document.id == DocumentChunk.document_id)

        stmt = self._apply_scope_and_ownership(
            base_stmt,
            user_id=user_id,
            collection_id=collection_id,
            document_id=document_id,
        )
        stmt = (
            stmt.where(DocumentChunk.content_tsv.op("@@")(or_tsq))
            .order_by(kw_score_expr.desc(), DocumentChunk.id.asc())
            .limit(limit)
        )

        rows = (await self._session.execute(stmt)).all()
        return [
            self._row_to_candidate(chunk=row[0], doc_name=str(row[1]), score=float(row[2]))
            for row in rows
        ]

    @staticmethod
    def _row_to_candidate(
        *,
        chunk: DocumentChunk,
        doc_name: str,
        score: float,
    ) -> RetrieverCandidate:
        return RetrieverCandidate(
            chunk_id=chunk.id,
            document_id=chunk.document_id,
            document_name=doc_name,
            chunk_index=chunk.chunk_index,
            page_number=chunk.page_number,
            page_end=chunk.page_end,
            char_start=chunk.char_start,
            char_end=chunk.char_end,
            token_count=chunk.token_count,
            content=chunk.content,
            raw_score=score,
        )
