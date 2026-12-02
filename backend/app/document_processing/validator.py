"""File upload validation by magic bytes, UTF-8 content inspection, and byte limits."""

import hashlib
import re
from dataclasses import dataclass
from pathlib import PurePosixPath

from fastapi import status

from app.core.exceptions import AppError

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]")


@dataclass(frozen=True)
class ValidatedUpload:
    """Verified upload payload ready for private storage."""

    sanitized_filename: str
    extension: str
    mime_type: str
    size_bytes: int
    sha256_hash: str
    content: bytes


def sanitize_filename(raw_filename: str | None) -> str:
    """Strip directory components and control characters from a client-supplied filename."""
    if not raw_filename:
        return "untitled"
    normalized = raw_filename.replace("\\", "/")
    basename = PurePosixPath(normalized).name
    cleaned = _CONTROL_CHARS_RE.sub("", basename).strip()
    if not cleaned or cleaned in {".", ".."}:
        return "untitled"
    if len(cleaned) > 200:
        stem, dot, ext = cleaned.rpartition(".")
        cleaned = f"{stem[:180]}.{ext[:15]}" if dot else cleaned[:200]
    return cleaned


def validate_upload_bytes(
    filename: str | None,
    content: bytes,
    *,
    max_size_mb: int,
) -> ValidatedUpload:
    """Validate file size, extension, PDF magic header or UTF-8 text integrity, and SHA-256."""
    sanitized = sanitize_filename(filename)
    size_bytes = len(content)

    if size_bytes == 0:
        raise AppError(
            "Uploaded file is empty.",
            code="EMPTY_FILE",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    max_bytes = max_size_mb * 1024 * 1024
    if size_bytes > max_bytes:
        raise AppError(
            f"File '{sanitized}' exceeds the maximum upload size of {max_size_mb} MB.",
            code="FILE_TOO_LARGE",
            status_code=413,
        )

    _, dot, raw_ext = sanitized.rpartition(".")
    extension = raw_ext.lower() if dot else ""

    if extension == "pdf":
        # PDF specification requires '%PDF-' header within the first 1024 bytes
        if b"%PDF-" not in content[:1024]:
            raise AppError(
                f"File '{sanitized}' does not have a valid PDF header.",
                code="INVALID_FILE_CONTENT",
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            )
        mime_type = "application/pdf"
    elif extension == "txt":
        if b"\x00" in content[:8192]:
            raise AppError(
                f"File '{sanitized}' contains binary null bytes and is not plain text.",
                code="INVALID_FILE_CONTENT",
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            )
        try:
            content.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise AppError(
                f"File '{sanitized}' is not valid UTF-8 encoded text.",
                code="INVALID_FILE_CONTENT",
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            ) from exc
        mime_type = "text/plain"
    else:
        raise AppError(
            f"Unsupported file type for '{sanitized}'. Only .pdf and .txt files are allowed.",
            code="UNSUPPORTED_FILE_TYPE",
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
        )

    sha256_hash = hashlib.sha256(content).hexdigest()
    return ValidatedUpload(
        sanitized_filename=sanitized,
        extension=extension,
        mime_type=mime_type,
        size_bytes=size_bytes,
        sha256_hash=sha256_hash,
        content=content,
    )
