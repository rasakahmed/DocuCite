"""Unit tests for Reciprocal Rank Fusion (RRF) math, consensus boosting, and edge cases."""

import math
import uuid

import pytest

from app.ai.rrf import RetrieverCandidate, compute_rrf_score, fuse_vector_and_keyword


def _candidate(
    chunk_id: uuid.UUID,
    raw_score: float,
    content: str = "sample chunk",
    page_number: int = 1,
) -> RetrieverCandidate:
    return RetrieverCandidate(
        chunk_id=chunk_id,
        document_id=uuid.UUID("00000000-0000-0000-0000-000000000099"),
        document_name="paper.pdf",
        chunk_index=0,
        page_number=page_number,
        page_end=page_number,
        char_start=0,
        char_end=len(content),
        token_count=5,
        content=content,
        raw_score=raw_score,
    )


def test_rrf_consensus_chunk_beats_single_list_rank_one_outlier() -> None:
    vec_only_top = uuid.UUID("00000000-0000-0000-0000-000000000001")
    kw_only_top = uuid.UUID("00000000-0000-0000-0000-000000000002")
    consensus = uuid.UUID("00000000-0000-0000-0000-000000000003")

    # `consensus` is #2 in both vector and keyword; others are #1 in only one arm
    vector_list = [
        _candidate(vec_only_top, 0.92, "semantic paraphrase only"),
        _candidate(consensus, 0.87, "exact term plus semantic match", page_number=4),
    ]
    keyword_list = [
        _candidate(kw_only_top, 4.50, "keyword boilerplate only"),
        _candidate(consensus, 3.10, "exact term plus semantic match", page_number=4),
    ]

    fused = fuse_vector_and_keyword(vector_list, keyword_list, rrf_k=60, top_k=3)

    assert [item.chunk_id for item in fused] == [consensus, vec_only_top, kw_only_top]
    assert [item.rank for item in fused] == [1, 2, 3]

    top = fused[0]
    expected_consensus_score = 1.0 / (60 + 2) + 1.0 / (60 + 2)
    assert math.isclose(top.score, expected_consensus_score, rel_tol=1e-9)
    assert top.vector_rank == 2
    assert top.vector_score == 0.87
    assert top.keyword_rank == 2
    assert top.keyword_score == 3.10
    assert top.page_number == 4

    # Single-arm items carry None for the missing retriever's rank/score
    assert fused[1].vector_rank == 1
    assert fused[1].keyword_rank is None
    assert fused[2].vector_rank is None
    assert fused[2].keyword_rank == 1


def test_rrf_handles_empty_arms_and_respects_top_k() -> None:
    c1 = uuid.UUID("00000000-0000-0000-0000-000000000011")
    c2 = uuid.UUID("00000000-0000-0000-0000-000000000012")
    c3 = uuid.UUID("00000000-0000-0000-0000-000000000013")

    assert fuse_vector_and_keyword([], [], rrf_k=60, top_k=5) == []

    only_vec = fuse_vector_and_keyword(
        [_candidate(c1, 0.8), _candidate(c2, 0.7), _candidate(c3, 0.6)],
        [],
        rrf_k=60,
        top_k=2,
    )
    assert [x.chunk_id for x in only_vec] == [c1, c2]


def test_rrf_deduplicates_repeated_ids_within_same_list_and_validates_params() -> None:
    c1 = uuid.UUID("00000000-0000-0000-0000-000000000021")
    fused = fuse_vector_and_keyword(
        [_candidate(c1, 0.9), _candidate(c1, 0.5)],
        [],
        rrf_k=10,
        top_k=5,
    )
    assert len(fused) == 1
    assert math.isclose(fused[0].score, 1.0 / 11.0, rel_tol=1e-9)

    with pytest.raises(ValueError, match="rrf_k"):
        compute_rrf_score([1], rrf_k=0)

    with pytest.raises(ValueError, match="1-based"):
        compute_rrf_score([0], rrf_k=60)

    with pytest.raises(ValueError, match="top_k"):
        fuse_vector_and_keyword([], [], rrf_k=60, top_k=0)
