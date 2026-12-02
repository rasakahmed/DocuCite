"""Unit tests for upload validation, path traversal defense, and PDF/TXT extraction."""

import uuid
from pathlib import Path

import pymupdf
import pytest

from app.core.exceptions import AppError
from app.document_processing.extractor import DocumentExtractionError, extract_pages_from_file
from app.document_processing.validator import sanitize_filename, validate_upload_bytes
from app.services.storage_service import StorageService


def _make_pdf_bytes(pages: list[str]) -> bytes:
    doc = pymupdf.open()
    for page_text in pages:
        page = doc.new_page()
        if page_text:
            page.insert_text((72, 72), page_text)
    raw = bytes(doc.tobytes())
    doc.close()
    return raw


def test_sanitize_filename_strips_path_traversal_and_control_chars() -> None:
    assert sanitize_filename("../../etc/passwd") == "passwd"
    assert sanitize_filename(r"..\..\Windows\System32\cmd.exe") == "cmd.exe"
    assert sanitize_filename("report\x00\x1f.pdf") == "report.pdf"


async def test_storage_service_blocks_traversal_and_stores_privately(tmp_path: Path) -> None:
    storage = StorageService(tmp_path / "private_uploads")
    user_id = uuid.uuid4()
    doc_id = uuid.uuid4()

    key = await storage.save_private_file(
        user_id=user_id,
        document_id=doc_id,
        extension="txt",
        content=b"confidential research notes",
    )
    resolved = storage.resolve_existing_file(key)
    assert resolved.read_bytes() == b"confidential research notes"

    with pytest.raises(AppError, match="Invalid storage path"):
        storage.resolve_existing_file("../outside.txt")


def test_validator_rejects_spoofed_pdf_binary_txt_empty_and_oversized() -> None:
    with pytest.raises(AppError) as empty_exc:
        validate_upload_bytes("empty.pdf", b"", max_size_mb=5)
    assert empty_exc.value.code == "EMPTY_FILE"

    with pytest.raises(AppError) as big_exc:
        validate_upload_bytes("huge.txt", b"a" * (2 * 1024 * 1024), max_size_mb=1)
    assert big_exc.value.status_code == 413

    with pytest.raises(AppError) as spoof_pdf_exc:
        validate_upload_bytes("malware.pdf", b"MZ\x90\x00not_a_pdf", max_size_mb=5)
    assert spoof_pdf_exc.value.status_code == 415

    with pytest.raises(AppError) as binary_txt_exc:
        validate_upload_bytes("spoofed.txt", b"hello\x00binary", max_size_mb=5)
    assert binary_txt_exc.value.status_code == 415

    with pytest.raises(AppError) as ext_exc:
        validate_upload_bytes("script.sh", b"#!/bin/bash\necho hi", max_size_mb=5)
    assert ext_exc.value.status_code == 415


def test_extractor_reads_multipage_pdf_and_handles_corrupt_pdf(tmp_path: Path) -> None:
    valid_pdf = tmp_path / "sample.pdf"
    valid_pdf.write_bytes(_make_pdf_bytes(["Page one findings.", "", "Page three conclusion."]))

    result = extract_pages_from_file(valid_pdf, "application/pdf")
    assert result.page_count == 3
    assert [(p.page_number, p.text) for p in result.pages] == [
        (1, "Page one findings."),
        (3, "Page three conclusion."),
    ]

    corrupt_pdf = tmp_path / "corrupt.pdf"
    corrupt_pdf.write_bytes(b"%PDF-1.7\nthis is corrupted pdf content")
    with pytest.raises(DocumentExtractionError):
        extract_pages_from_file(corrupt_pdf, "application/pdf")
