"""Unit tests for PageAwareChunker: token windows, overlap, page preservation, and char offsets."""

import pytest

from app.ai.chunking.chunker import PageAwareChunker
from app.document_processing.extractor import ExtractedPage


def test_chunker_preserves_exact_char_offsets_and_overlap() -> None:
    sentences = [
        f"Sentence number {i} discusses retrieval augmented generation metrics in detail."
        for i in range(1, 35)
    ]
    page_text = " ".join(sentences)
    chunker = PageAwareChunker(chunk_size_tokens=80, chunk_overlap_tokens=20)

    chunks = chunker.chunk_pages([ExtractedPage(page_number=1, text=page_text)])

    assert len(chunks) >= 4
    for idx, chunk in enumerate(chunks):
        assert chunk.chunk_index == idx
        assert chunk.page_number == 1
        assert 1 <= chunk.token_count <= 80
        # Strict invariant: slicing cleaned page text by [char_start:char_end] equals chunk.content
        assert page_text[chunk.char_start : chunk.char_end] == chunk.content

    # Verify sliding window overlap: adjacent chunks on the same page overlap in character range
    assert chunks[1].char_start < chunks[0].char_end


def test_chunker_never_loses_source_page_numbers_across_multiple_pages() -> None:
    pages = [
        ExtractedPage(page_number=1, text="First page introduction to transformers."),
        ExtractedPage(page_number=4, text="Fourth page after blank diagrams on pages 2-3."),
        ExtractedPage(page_number=7, text="Seventh page appendix table notes."),
    ]
    chunker = PageAwareChunker(chunk_size_tokens=500, chunk_overlap_tokens=80)

    chunks = chunker.chunk_pages(pages)

    assert [c.page_number for c in chunks] == [1, 4, 7]
    assert [c.chunk_index for c in chunks] == [0, 1, 2]


def test_chunker_rejects_invalid_overlap_or_zero_page() -> None:
    with pytest.raises(ValueError, match="chunk_overlap_tokens"):
        PageAwareChunker(chunk_size_tokens=100, chunk_overlap_tokens=100)

    chunker = PageAwareChunker(chunk_size_tokens=100, chunk_overlap_tokens=20)
    with pytest.raises(ValueError, match="1-indexed"):
        chunker.chunk_pages([ExtractedPage(page_number=0, text="Invalid zero page.")])
