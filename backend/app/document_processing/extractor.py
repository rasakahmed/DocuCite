"""Per-page text extraction for PDF (PyMuPDF) and UTF-8 plain text files."""

from dataclasses import dataclass
from pathlib import Path

import pymupdf

from app.document_processing.cleaner import clean_page_text


class DocumentExtractionError(Exception):
    """Safe, user-presentable error raised when a document cannot yield readable text."""


@dataclass(frozen=True)
class ExtractedPage:
    """Cleaned text content associated with a 1-based source page number."""

    page_number: int
    text: str


@dataclass(frozen=True)
class ExtractionResult:
    """Total document page count and non-empty extracted pages."""

    page_count: int
    pages: list[ExtractedPage]


def extract_pages_from_file(file_path: Path, mime_type: str) -> ExtractionResult:
    """Extract cleaned text per 1-based page from a stored PDF or TXT file."""
    if not file_path.is_file():
        raise DocumentExtractionError("Stored document file could not be found.")

    if mime_type == "application/pdf":
        return _extract_pdf(file_path)
    if mime_type == "text/plain":
        return _extract_txt(file_path)
    raise DocumentExtractionError(f"Unsupported document MIME type: {mime_type}")


def _extract_pdf(file_path: Path) -> ExtractionResult:
    try:
        pdf_doc = pymupdf.open(file_path)
    except Exception as exc:
        raise DocumentExtractionError("Malformed or unreadable PDF document.") from exc

    try:
        if pdf_doc.is_encrypted and not pdf_doc.authenticate(""):
            raise DocumentExtractionError("Password-protected PDF files cannot be processed.")

        total_pages = int(pdf_doc.page_count)
        if total_pages <= 0:
            raise DocumentExtractionError("PDF document contains zero pages.")

        extracted_pages: list[ExtractedPage] = []
        for idx in range(total_pages):
            raw_page_text = str(pdf_doc[idx].get_text("text"))
            cleaned = clean_page_text(raw_page_text)
            if cleaned:
                extracted_pages.append(ExtractedPage(page_number=idx + 1, text=cleaned))
    except DocumentExtractionError:
        raise
    except Exception as exc:
        raise DocumentExtractionError("Failed while extracting text from PDF pages.") from exc
    finally:
        pdf_doc.close()

    if not extracted_pages:
        raise DocumentExtractionError(
            "No extractable text found in PDF (scanned image-only PDFs require OCR)."
        )

    return ExtractionResult(page_count=total_pages, pages=extracted_pages)


def _extract_txt(file_path: Path) -> ExtractionResult:
    try:
        raw_bytes = file_path.read_bytes()
        decoded = raw_bytes.decode("utf-8-sig")
    except Exception as exc:
        raise DocumentExtractionError("Unable to decode plain-text file as UTF-8.") from exc

    raw_pages = decoded.split("\f") if "\f" in decoded else [decoded]
    extracted_pages: list[ExtractedPage] = []
    for idx, raw_page in enumerate(raw_pages, start=1):
        cleaned = clean_page_text(raw_page)
        if cleaned:
            extracted_pages.append(ExtractedPage(page_number=idx, text=cleaned))

    if not extracted_pages:
        raise DocumentExtractionError("Text document contains no readable content.")

    return ExtractionResult(page_count=len(raw_pages), pages=extracted_pages)
