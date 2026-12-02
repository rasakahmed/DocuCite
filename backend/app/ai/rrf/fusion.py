"""Reciprocal Rank Fusion (RRF) for merging dense vector and lexical keyword rankings."""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class RetrieverCandidate:
    """Single chunk candidate returned by either the vector or keyword retriever."""

    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_name: str
    chunk_index: int
    page_number: int
    page_end: int | None
    char_start: int
    char_end: int
    token_count: int
    content: str
    raw_score: float


@dataclass(frozen=True)
class FusedChunk:
    """Ranked chunk produced after retrieval or Reciprocal Rank Fusion."""

    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_name: str
    chunk_index: int
    page_number: int
    page_end: int | None
    char_start: int
    char_end: int
    token_count: int
    content: str
    rank: int
    score: float
    vector_rank: int | None = None
    vector_score: float | None = None
    keyword_rank: int | None = None
    keyword_score: float | None = None


def compute_rrf_score(ranks: Sequence[int], *, rrf_k: int = 60) -> float:
    """Compute Reciprocal Rank Fusion score sum(1 / (rrf_k + rank)) for 1-based ranks."""
    if rrf_k < 1:
        raise ValueError("rrf_k must be >= 1.")
    total = 0.0
    for rank in ranks:
        if rank < 1:
            raise ValueError(f"Ranks must be 1-based positive integers; got {rank}.")
        total += 1.0 / (rrf_k + rank)
    return total


def fuse_vector_and_keyword(
    vector_candidates: Sequence[RetrieverCandidate],
    keyword_candidates: Sequence[RetrieverCandidate],
    *,
    rrf_k: int = 60,
    top_k: int = 6,
) -> list[FusedChunk]:
    """Merge ordered vector and keyword candidate lists via RRF and return top_k chunks.

    Input lists are assumed to be ordered best-first; 1-based ranks are assigned by
    their position (duplicate chunk_ids within a single list keep their best/first rank).
    """
    if rrf_k < 1:
        raise ValueError("rrf_k must be >= 1.")
    if top_k < 1:
        raise ValueError("top_k must be >= 1.")

    by_id: dict[uuid.UUID, RetrieverCandidate] = {}
    vec_info: dict[uuid.UUID, tuple[int, float]] = {}
    kw_info: dict[uuid.UUID, tuple[int, float]] = {}

    next_vec_rank = 1
    for candidate in vector_candidates:
        if candidate.chunk_id in vec_info:
            continue
        by_id[candidate.chunk_id] = candidate
        vec_info[candidate.chunk_id] = (next_vec_rank, candidate.raw_score)
        next_vec_rank += 1

    next_kw_rank = 1
    for candidate in keyword_candidates:
        if candidate.chunk_id in kw_info:
            continue
        by_id.setdefault(candidate.chunk_id, candidate)
        kw_info[candidate.chunk_id] = (next_kw_rank, candidate.raw_score)
        next_kw_rank += 1

    scored_entries: list[
        tuple[
            tuple[float, int, int, int, str],
            RetrieverCandidate,
            float,
            tuple[int, float] | None,
            tuple[int, float] | None,
        ]
    ] = []

    for chunk_id, candidate in by_id.items():
        v_entry = vec_info.get(chunk_id)
        k_entry = kw_info.get(chunk_id)

        present_ranks: list[int] = []
        if v_entry is not None:
            present_ranks.append(v_entry[0])
        if k_entry is not None:
            present_ranks.append(k_entry[0])

        rrf_score = compute_rrf_score(present_ranks, rrf_k=rrf_k)
        matched_arms = len(present_ranks)
        best_single_rank = min(present_ranks)
        has_vector = 1 if v_entry is not None else 0

        # Sort key: negate score & matched_arms, then smaller rank, vector tie-break, UUID
        sort_key = (
            -round(rrf_score, 12),
            -matched_arms,
            best_single_rank,
            -has_vector,
            str(chunk_id),
        )
        scored_entries.append((sort_key, candidate, rrf_score, v_entry, k_entry))

    scored_entries.sort(key=lambda item: item[0])

    results: list[FusedChunk] = []
    for final_rank, (_, candidate, rrf_score, v_entry, k_entry) in enumerate(
        scored_entries[:top_k], start=1
    ):
        results.append(
            FusedChunk(
                chunk_id=candidate.chunk_id,
                document_id=candidate.document_id,
                document_name=candidate.document_name,
                chunk_index=candidate.chunk_index,
                page_number=candidate.page_number,
                page_end=candidate.page_end,
                char_start=candidate.char_start,
                char_end=candidate.char_end,
                token_count=candidate.token_count,
                content=candidate.content,
                rank=final_rank,
                score=rrf_score,
                vector_rank=v_entry[0] if v_entry is not None else None,
                vector_score=v_entry[1] if v_entry is not None else None,
                keyword_rank=k_entry[0] if k_entry is not None else None,
                keyword_score=k_entry[1] if k_entry is not None else None,
            )
        )

    return results
