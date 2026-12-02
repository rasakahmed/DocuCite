"""Unit tests for deterministic 4-check CitationVerifier, quote offset mapping, and refusal."""

import uuid

from app.ai.citation_verification import (
    CitationVerifier,
    RawCitationCandidate,
    StoredChunkRecord,
)
from app.ai.generation.prompts import REFUSAL_MESSAGE


def _make_record(
    *,
    user_id: uuid.UUID,
    chunk_id: uuid.UUID | None = None,
    document_id: uuid.UUID | None = None,
    document_name: str = "annual_report.pdf",
    page_number: int = 4,
    content: str = "Operating margin in Q3\nreached   18.4% across North America.",
) -> StoredChunkRecord:
    return StoredChunkRecord(
        chunk_id=chunk_id or uuid.uuid4(),
        document_id=document_id or uuid.uuid4(),
        user_id=user_id,
        document_name=document_name,
        page_number=page_number,
        content=content,
    )


def test_verifier_accepts_valid_citation_and_maps_exact_chunk_offsets() -> None:
    user_id = uuid.uuid4()
    record = _make_record(user_id=user_id)
    verifier = CitationVerifier()

    # LLM normalized newline/spaces inside quote; verifier maps back to exact verbatim slice
    summary = verifier.verify(
        user_id=user_id,
        raw_answer="North American Q3 operating margin reached 18.4% [1].",
        is_answerable=True,
        raw_citations=[
            RawCitationCandidate(
                chunk_id=str(record.chunk_id),
                document_id=str(record.document_id),
                page_number=4,
                supporting_quote="Operating margin in Q3 reached 18.4%",
            )
        ],
        retrieved_chunk_ids=[record.chunk_id],
        stored_chunks_by_id={record.chunk_id: record},
    )

    assert not summary.is_refusal
    assert summary.rejected == []
    assert len(summary.citations) == 1
    cited = summary.citations[0]
    assert cited.citation_index == 1
    assert cited.document_name == "annual_report.pdf"
    assert cited.page_number == 4
    assert cited.supporting_quote == "Operating margin in Q3\nreached   18.4%"
    assert record.content[cited.char_start : cited.char_end] == cited.supporting_quote


def test_verifier_rejects_forged_chunk_not_in_retrieved_set() -> None:
    user_id = uuid.uuid4()
    retrieved_record = _make_record(user_id=user_id)
    unretrieved_record = _make_record(
        user_id=user_id,
        content="Secret figure 42% from an unretrieved chunk.",
    )
    verifier = CitationVerifier()

    summary = verifier.verify(
        user_id=user_id,
        raw_answer="The figure was 42% [1].",
        is_answerable=True,
        raw_citations=[
            RawCitationCandidate(
                chunk_id=str(unretrieved_record.chunk_id),
                document_id=str(unretrieved_record.document_id),
                page_number=unretrieved_record.page_number,
                supporting_quote="Secret figure 42%",
            )
        ],
        retrieved_chunk_ids=[retrieved_record.chunk_id],
        stored_chunks_by_id={
            retrieved_record.chunk_id: retrieved_record,
            unretrieved_record.chunk_id: unretrieved_record,
        },
    )

    assert summary.is_refusal
    assert summary.answer == REFUSAL_MESSAGE
    assert summary.citations == []
    assert summary.rejected[0].reason == "chunk_not_in_retrieved_set"


def test_verifier_rejects_wrong_document_wrong_page_and_fabricated_quote() -> None:
    user_id = uuid.uuid4()
    record = _make_record(user_id=user_id, page_number=7)
    other_doc_id = uuid.uuid4()
    verifier = CitationVerifier()

    summary = verifier.verify(
        user_id=user_id,
        raw_answer="Claim A [1], Claim B [2], Claim C [3].",
        is_answerable=True,
        raw_citations=[
            # 1. Wrong document_id
            RawCitationCandidate(
                chunk_id=str(record.chunk_id),
                document_id=str(other_doc_id),
                page_number=7,
                supporting_quote="Operating margin in Q3",
            ),
            # 2. Wrong page_number (claims page 99 instead of 7)
            RawCitationCandidate(
                chunk_id=str(record.chunk_id),
                document_id=str(record.document_id),
                page_number=99,
                supporting_quote="Operating margin in Q3",
            ),
            # 3. Fabricated quote not in chunk.content
            RawCitationCandidate(
                chunk_id=str(record.chunk_id),
                document_id=str(record.document_id),
                page_number=7,
                supporting_quote="Revenue grew 300% year-over-year",
            ),
        ],
        retrieved_chunk_ids=[record.chunk_id],
        stored_chunks_by_id={record.chunk_id: record},
    )

    assert summary.is_refusal
    assert summary.answer == REFUSAL_MESSAGE
    assert summary.citations == []
    assert [r.reason for r in summary.rejected] == [
        "document_mismatch",
        "page_number_mismatch",
        "quote_not_in_chunk",
    ]


def test_verifier_renumbers_surviving_markers_when_partial_citation_rejected() -> None:
    user_id = uuid.uuid4()
    valid_record = _make_record(
        user_id=user_id,
        page_number=2,
        content="Encryption keys rotate every 90 days using FIPS modules.",
    )
    verifier = CitationVerifier()

    summary = verifier.verify(
        user_id=user_id,
        raw_answer="Keys rotate every 90 days [1] [2].",
        is_answerable=True,
        raw_citations=[
            # [1] has forged page 55 -> rejected
            RawCitationCandidate(
                chunk_id=str(valid_record.chunk_id),
                document_id=str(valid_record.document_id),
                page_number=55,
                supporting_quote="Encryption keys rotate every 90 days",
            ),
            # [2] is valid -> renumbered to [1]
            RawCitationCandidate(
                chunk_id=str(valid_record.chunk_id),
                document_id=str(valid_record.document_id),
                page_number=2,
                supporting_quote="Encryption keys rotate every 90 days",
            ),
        ],
        retrieved_chunk_ids=[valid_record.chunk_id],
        stored_chunks_by_id={valid_record.chunk_id: valid_record},
    )

    assert not summary.is_refusal
    assert summary.answer == "Keys rotate every 90 days [1]."
    assert len(summary.citations) == 1
    assert summary.citations[0].citation_index == 1
    assert len(summary.rejected) == 1
