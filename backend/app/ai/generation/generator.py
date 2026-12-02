"""Grounded RAG generation pipeline combining sufficiency checks and citation verification."""

import time
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from pydantic import BaseModel, Field

from app.ai.citation_verification.verifier import (
    CitationVerifier,
    RawCitationCandidate,
    RejectedCitationDiagnostic,
    StoredChunkRecord,
    VerifiedCitationResult,
)
from app.ai.generation.llm_client import LLMProvider
from app.ai.generation.prompts import (
    GROUNDED_GENERATION_SYSTEM_PROMPT,
    REFUSAL_MESSAGE,
    build_grounded_user_prompt,
)
from app.ai.rrf.fusion import FusedChunk

# Pre-LLM floor: only triggers refusal when BOTH keyword matches == 0 AND max cosine < floor
DEFAULT_MIN_EVIDENCE_VECTOR_FLOOR = 0.12


class RawLLMCitationSchema(BaseModel):
    """Single citation object in the LLM's structured JSON output."""

    chunk_id: str
    document_id: str
    page_number: int
    supporting_quote: str


class GroundedLLMResponseSchema(BaseModel):
    """Structured JSON output contract for grounded question answering."""

    is_answerable: bool
    sufficiency_reason: str = ""
    answer: str
    citations: list[RawLLMCitationSchema] = Field(default_factory=list)


@dataclass(frozen=True)
class GroundedGenerationOutcome:
    """Verified outcome of grounded generation ready for persistence and streaming."""

    answer: str
    is_refusal: bool
    citations: list[VerifiedCitationResult]
    rejected_citations: list[RejectedCitationDiagnostic]
    generation_latency_ms: int


def has_minimum_retrieval_signal(
    chunks: Sequence[FusedChunk],
    *,
    min_vector_floor: float = DEFAULT_MIN_EVIDENCE_VECTOR_FLOOR,
) -> bool:
    """Rule-based pre-LLM check ensuring retrieved chunks are non-empty and above noise floor."""
    if not chunks:
        return False

    for chunk in chunks:
        if chunk.keyword_rank is not None:
            return True
        if chunk.vector_score is not None and chunk.vector_score >= min_vector_floor:
            return True
    return False


class GroundedGenerator:
    """Generates strictly grounded answers and verifies all citations against DB records."""

    def __init__(
        self,
        *,
        llm: LLMProvider,
        verifier: CitationVerifier | None = None,
        min_vector_floor: float = DEFAULT_MIN_EVIDENCE_VECTOR_FLOOR,
    ) -> None:
        self._llm = llm
        self._verifier = verifier or CitationVerifier()
        self._min_vector_floor = min_vector_floor

    async def generate_grounded_answer(
        self,
        *,
        user_id: uuid.UUID,
        original_question: str,
        standalone_query: str,
        retrieved_chunks: Sequence[FusedChunk],
        stored_chunks_by_id: Mapping[uuid.UUID, StoredChunkRecord],
    ) -> GroundedGenerationOutcome:
        """Run pre-LLM signal check, structured LLM sufficiency + answer, and DB verification."""
        if not has_minimum_retrieval_signal(
            retrieved_chunks,
            min_vector_floor=self._min_vector_floor,
        ):
            return GroundedGenerationOutcome(
                answer=REFUSAL_MESSAGE,
                is_refusal=True,
                citations=[],
                rejected_citations=[],
                generation_latency_ms=0,
            )

        started = time.perf_counter()
        user_prompt = build_grounded_user_prompt(
            original_question=original_question,
            standalone_query=standalone_query,
            chunks=retrieved_chunks,
        )
        llm_output = await self._llm.complete_structured(
            system_prompt=GROUNDED_GENERATION_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            response_model=GroundedLLMResponseSchema,
        )
        gen_ms = max(0, round((time.perf_counter() - started) * 1000))

        raw_candidates = [
            RawCitationCandidate(
                chunk_id=c.chunk_id,
                document_id=c.document_id,
                page_number=c.page_number,
                supporting_quote=c.supporting_quote,
            )
            for c in llm_output.citations
        ]
        retrieved_ids = [c.chunk_id for c in retrieved_chunks]

        summary = self._verifier.verify(
            user_id=user_id,
            raw_answer=llm_output.answer,
            is_answerable=llm_output.is_answerable,
            raw_citations=raw_candidates,
            retrieved_chunk_ids=retrieved_ids,
            stored_chunks_by_id=stored_chunks_by_id,
        )

        return GroundedGenerationOutcome(
            answer=summary.answer,
            is_refusal=summary.is_refusal,
            citations=summary.citations,
            rejected_citations=summary.rejected,
            generation_latency_ms=gen_ms,
        )
