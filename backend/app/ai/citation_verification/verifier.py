"""Deterministic database-backed citation verification.

Enforces all four DocuCite zero-trust citation invariants:
1. Cited chunk_id exists and was in this turn's retrieved chunk set.
2. Cited document_id matches the stored chunk's document_id (and owner user_id).
3. Cited page_number matches the stored chunk's 1-based page_number.
4. Cited supporting_quote actually appears as a substring of the stored chunk text.
"""

import re
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

from app.ai.generation.prompts import REFUSAL_MESSAGE

_CITATION_MARKER_RE = re.compile(r"\[(\d+)\]")
_MULTI_SPACE_RE = re.compile(r"[ \t]+")
_SPACE_BEFORE_PUNCT_RE = re.compile(r"\s+([,.;:!?])")

_QUOTE_TRANSLATION = str.maketrans(
    {
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2013": "-",
        "\u2014": "-",
        "\u00a0": " ",
    }
)

MIN_SUPPORTING_QUOTE_CHARS = 6


@dataclass(frozen=True)
class RawCitationCandidate:
    """Untrusted citation emitted by the LLM prior to database verification."""

    chunk_id: str
    document_id: str
    page_number: int
    supporting_quote: str


@dataclass(frozen=True)
class StoredChunkRecord:
    """Authoritative database record for a retrieved DocumentChunk + Document."""

    chunk_id: uuid.UUID
    document_id: uuid.UUID
    user_id: uuid.UUID
    document_name: str
    page_number: int
    content: str


@dataclass(frozen=True)
class VerifiedCitationResult:
    """Citation resolved and verified strictly against PostgreSQL records."""

    citation_index: int
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_name: str
    page_number: int
    supporting_quote: str
    char_start: int
    char_end: int
    verification_status: Literal["verified"] = "verified"


@dataclass(frozen=True)
class RejectedCitationDiagnostic:
    """Audit diagnostic explaining why an untrusted LLM citation was rejected."""

    raw_index: int
    reason: str


@dataclass(frozen=True)
class VerificationSummary:
    """Final verified answer, refusal flag, verified citations, and rejection diagnostics."""

    answer: str
    is_refusal: bool
    citations: list[VerifiedCitationResult]
    rejected: list[RejectedCitationDiagnostic]


def _normalize_with_index_map(text: str) -> tuple[str, list[int]]:
    """Collapse whitespace runs to single spaces while mapping each char back to source index."""
    translated = text.translate(_QUOTE_TRANSLATION)
    out_chars: list[str] = []
    index_map: list[int] = []
    prev_was_space = True  # Trim leading whitespace

    for orig_idx, ch in enumerate(translated):
        if ch.isspace():
            if not prev_was_space:
                out_chars.append(" ")
                index_map.append(orig_idx)
                prev_was_space = True
        else:
            out_chars.append(ch)
            index_map.append(orig_idx)
            prev_was_space = False

    if out_chars and out_chars[-1] == " ":
        out_chars.pop()
        index_map.pop()

    return "".join(out_chars), index_map


def locate_quote_in_chunk(chunk_content: str, candidate_quote: str) -> tuple[int, int] | None:
    """Return exact (char_start, char_end) in chunk_content if candidate_quote appears in it."""
    stripped_quote = candidate_quote.strip().strip('"').strip("'").strip()
    if len(stripped_quote) < MIN_SUPPORTING_QUOTE_CHARS:
        return None

    # 1. Exact verbatim match
    exact_pos = chunk_content.find(stripped_quote)
    if exact_pos != -1:
        return exact_pos, exact_pos + len(stripped_quote)

    # 2. Whitespace- and typography-normalized substring match mapped back to exact chunk offsets
    norm_chunk, chunk_map = _normalize_with_index_map(chunk_content)
    norm_quote, _ = _normalize_with_index_map(stripped_quote)
    if len(norm_quote) < MIN_SUPPORTING_QUOTE_CHARS or not norm_chunk:
        return None

    norm_pos = norm_chunk.find(norm_quote)
    if norm_pos == -1:
        norm_pos = norm_chunk.lower().find(norm_quote.lower())
    if norm_pos == -1:
        return None

    orig_start = chunk_map[norm_pos]
    orig_end = chunk_map[norm_pos + len(norm_quote) - 1] + 1
    return orig_start, orig_end


def _rewrite_inline_markers(
    answer_text: str,
    raw_to_verified_index: Mapping[int, int],
    total_verified: int,
) -> str:
    """Renumber surviving [n] markers sequentially and strip rejected [n] markers."""

    def _replace_marker(match: re.Match[str]) -> str:
        old_idx = int(match.group(1))
        new_idx = raw_to_verified_index.get(old_idx)
        if new_idx is None:
            return ""
        return f"[{new_idx}]"

    rewritten = _CITATION_MARKER_RE.sub(_replace_marker, answer_text)
    rewritten = _MULTI_SPACE_RE.sub(" ", rewritten)
    rewritten = _SPACE_BEFORE_PUNCT_RE.sub(r"\1", rewritten).strip()

    # Ensure every verified citation index is referenced at least once in the answer
    missing_markers = [
        f"[{idx}]" for idx in range(1, total_verified + 1) if f"[{idx}]" not in rewritten
    ]
    if missing_markers:
        suffix = "".join(missing_markers)
        rewritten = f"{rewritten} {suffix}".strip()

    return rewritten


class CitationVerifier:
    """Resolves untrusted LLM citations against retrieved database records."""

    def verify(
        self,
        *,
        user_id: uuid.UUID,
        raw_answer: str,
        is_answerable: bool,
        raw_citations: Sequence[RawCitationCandidate],
        retrieved_chunk_ids: Sequence[uuid.UUID],
        stored_chunks_by_id: Mapping[uuid.UUID, StoredChunkRecord],
    ) -> VerificationSummary:
        """Verify citations and return either a verified answer or deterministic refusal."""
        if not is_answerable or not raw_answer.strip() or raw_answer.strip() == REFUSAL_MESSAGE:
            return VerificationSummary(
                answer=REFUSAL_MESSAGE,
                is_refusal=True,
                citations=[],
                rejected=[],
            )

        retrieved_set = set(retrieved_chunk_ids)
        verified_list: list[VerifiedCitationResult] = []
        rejected_list: list[RejectedCitationDiagnostic] = []
        raw_to_new_idx: dict[int, int] = {}
        seen_chunk_span: dict[tuple[uuid.UUID, int, int], int] = {}

        for raw_idx, candidate in enumerate(raw_citations, start=1):
            # Check 1: Valid UUID + present in retrieved set + exists in DB
            try:
                parsed_chunk_id = uuid.UUID(str(candidate.chunk_id).strip())
            except ValueError:
                rejected_list.append(
                    RejectedCitationDiagnostic(raw_idx, "invalid_chunk_uuid")
                )
                continue

            if parsed_chunk_id not in retrieved_set:
                rejected_list.append(
                    RejectedCitationDiagnostic(raw_idx, "chunk_not_in_retrieved_set")
                )
                continue

            db_record = stored_chunks_by_id.get(parsed_chunk_id)
            if db_record is None or db_record.user_id != user_id:
                rejected_list.append(
                    RejectedCitationDiagnostic(raw_idx, "chunk_record_missing_or_unauthorized")
                )
                continue

            # Check 2: Referenced document_id matches stored chunk's document_id
            try:
                parsed_doc_id = uuid.UUID(str(candidate.document_id).strip())
            except ValueError:
                rejected_list.append(
                    RejectedCitationDiagnostic(raw_idx, "invalid_document_uuid")
                )
                continue

            if parsed_doc_id != db_record.document_id:
                rejected_list.append(
                    RejectedCitationDiagnostic(raw_idx, "document_mismatch")
                )
                continue

            # Check 3: Cited page_number matches stored DB page_number
            if candidate.page_number != db_record.page_number:
                rejected_list.append(
                    RejectedCitationDiagnostic(raw_idx, "page_number_mismatch")
                )
                continue

            # Check 4: Supporting quote actually appears in the cited DB chunk
            span = locate_quote_in_chunk(db_record.content, candidate.supporting_quote)
            if span is None:
                rejected_list.append(
                    RejectedCitationDiagnostic(raw_idx, "quote_not_in_chunk")
                )
                continue

            char_start, char_end = span
            dedup_key = (db_record.chunk_id, char_start, char_end)
            if dedup_key in seen_chunk_span:
                raw_to_new_idx[raw_idx] = seen_chunk_span[dedup_key]
                continue

            new_index = len(verified_list) + 1
            seen_chunk_span[dedup_key] = new_index
            raw_to_new_idx[raw_idx] = new_index

            # Overwrite all metadata strictly from authoritative PostgreSQL records
            verified_list.append(
                VerifiedCitationResult(
                    citation_index=new_index,
                    chunk_id=db_record.chunk_id,
                    document_id=db_record.document_id,
                    document_name=db_record.document_name,
                    page_number=db_record.page_number,
                    supporting_quote=db_record.content[char_start:char_end],
                    char_start=char_start,
                    char_end=char_end,
                    verification_status="verified",
                )
            )

        # If zero valid citations survive verification, never return an unverified factual answer
        if not verified_list:
            return VerificationSummary(
                answer=REFUSAL_MESSAGE,
                is_refusal=True,
                citations=[],
                rejected=rejected_list,
            )

        cleaned_answer = _rewrite_inline_markers(
            raw_answer,
            raw_to_verified_index=raw_to_new_idx,
            total_verified=len(verified_list),
        )
        return VerificationSummary(
            answer=cleaned_answer,
            is_refusal=False,
            citations=verified_list,
            rejected=rejected_list,
        )
