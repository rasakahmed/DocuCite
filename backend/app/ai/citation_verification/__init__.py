"""Deterministic database-backed citation and quote verification."""

from app.ai.citation_verification.verifier import (
    CitationVerifier,
    RawCitationCandidate,
    RejectedCitationDiagnostic,
    StoredChunkRecord,
    VerificationSummary,
    VerifiedCitationResult,
    locate_quote_in_chunk,
)

__all__ = [
    "CitationVerifier",
    "RawCitationCandidate",
    "RejectedCitationDiagnostic",
    "StoredChunkRecord",
    "VerificationSummary",
    "VerifiedCitationResult",
    "locate_quote_in_chunk",
]
