"""Page-preserving sliding-window token chunker with exact character offsets."""

import re
from collections.abc import Sequence
from dataclasses import dataclass

from app.document_processing.extractor import ExtractedPage

_TOKEN_RE = re.compile(r"\w+|[^\w\s]")
_SENTENCE_END_TOKENS = {".", "!", "?"}


@dataclass(frozen=True)
class _TokenSpan:
    text: str
    start: int
    end: int


@dataclass(frozen=True)
class ChunkPayload:
    """Single chunk emitted with exact 1-based page provenance and character offsets."""

    chunk_index: int
    page_number: int
    char_start: int
    char_end: int
    token_count: int
    content: str


class PageAwareChunker:
    """Splits per-page cleaned text into overlapping token windows without losing page metadata."""

    def __init__(self, chunk_size_tokens: int = 500, chunk_overlap_tokens: int = 80) -> None:
        if chunk_size_tokens < 1:
            raise ValueError("chunk_size_tokens must be >= 1")
        if chunk_overlap_tokens < 0 or chunk_overlap_tokens >= chunk_size_tokens:
            raise ValueError("chunk_overlap_tokens must satisfy 0 <= overlap < chunk_size_tokens")
        self.chunk_size_tokens = chunk_size_tokens
        self.chunk_overlap_tokens = chunk_overlap_tokens

    def chunk_pages(self, pages: Sequence[ExtractedPage]) -> list[ChunkPayload]:
        """Chunk an ordered sequence of ExtractedPage objects, preserving exact page numbers."""
        chunks: list[ChunkPayload] = []
        next_chunk_index = 0

        for page in pages:
            if page.page_number < 1:
                raise ValueError(
                    f"Invalid page_number {page.page_number}; pages must be 1-indexed."
                )
            tokens = [
                _TokenSpan(text=match.group(0), start=match.start(), end=match.end())
                for match in _TOKEN_RE.finditer(page.text)
            ]
            if not tokens:
                continue

            total_tokens = len(tokens)
            start_idx = 0

            while start_idx < total_tokens:
                raw_end_idx = min(start_idx + self.chunk_size_tokens, total_tokens)
                end_idx = self._snap_to_boundary(page.text, tokens, start_idx, raw_end_idx)

                char_start = tokens[start_idx].start
                char_end = tokens[end_idx - 1].end
                content = page.text[char_start:char_end]
                token_count = end_idx - start_idx

                chunks.append(
                    ChunkPayload(
                        chunk_index=next_chunk_index,
                        page_number=page.page_number,
                        char_start=char_start,
                        char_end=char_end,
                        token_count=token_count,
                        content=content,
                    )
                )
                next_chunk_index += 1

                if end_idx >= total_tokens:
                    break

                next_start = end_idx - self.chunk_overlap_tokens
                start_idx = max(start_idx + 1, next_start)

        return chunks

    def _snap_to_boundary(
        self,
        page_text: str,
        tokens: list[_TokenSpan],
        start_idx: int,
        raw_end_idx: int,
    ) -> int:
        """Prefer ending a chunk on a nearby paragraph or sentence break when available."""
        if raw_end_idx >= len(tokens):
            return raw_end_idx

        max_lookback = min(60, (raw_end_idx - start_idx) // 5)
        if max_lookback <= 0:
            return raw_end_idx

        min_candidate = raw_end_idx - max_lookback

        # First pass: look for a paragraph break (\n\n) between tokens
        for idx in range(raw_end_idx, min_candidate, -1):
            between = page_text[tokens[idx - 1].end : tokens[idx].start]
            if "\n\n" in between:
                return idx

        # Second pass: look for sentence-ending punctuation (. ! ?) followed by whitespace
        for idx in range(raw_end_idx, min_candidate, -1):
            if tokens[idx - 1].text in _SENTENCE_END_TOKENS:
                between = page_text[tokens[idx - 1].end : tokens[idx].start]
                if between:
                    return idx

        return raw_end_idx
