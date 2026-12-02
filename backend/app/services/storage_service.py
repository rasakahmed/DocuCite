"""Private local filesystem storage service with strict path-traversal guards."""

import asyncio
import uuid
from pathlib import Path

from app.core.exceptions import AppError, NotFoundError


class StorageService:
    """Manages private per-user document files outside any static web root."""

    def __init__(self, base_dir: Path) -> None:
        self._base_dir = base_dir.resolve()

    def _resolve_safe_path(self, relative_key: str) -> Path:
        if not relative_key or relative_key.startswith(("/", "\\")) or ".." in relative_key:
            raise AppError("Invalid storage path.", code="INVALID_STORAGE_PATH", status_code=400)
        candidate = (self._base_dir / relative_key).resolve()
        if not candidate.is_relative_to(self._base_dir):
            raise AppError(
                "Storage path traversal blocked.",
                code="INVALID_STORAGE_PATH",
                status_code=400,
            )
        return candidate

    async def save_private_file(
        self,
        *,
        user_id: uuid.UUID,
        document_id: uuid.UUID,
        extension: str,
        content: bytes,
    ) -> str:
        """Persist validated bytes under <user_id>/<document_id>.<ext> and return relative key."""
        safe_ext = "".join(ch for ch in extension.lower() if ch.isalnum())
        relative_key = f"{user_id}/{document_id}.{safe_ext}"
        target_path = self._resolve_safe_path(relative_key)

        def _write() -> None:
            target_path.parent.mkdir(parents=True, exist_ok=True)
            target_path.write_bytes(content)

        await asyncio.to_thread(_write)
        return relative_key

    def resolve_existing_file(self, relative_key: str) -> Path:
        """Resolve and verify existence of a stored private file."""
        target_path = self._resolve_safe_path(relative_key)
        if not target_path.is_file():
            raise NotFoundError("Stored document file is missing.")
        return target_path

    async def delete_private_file(self, relative_key: str) -> None:
        """Best-effort deletion of a private file from storage."""
        target_path = self._resolve_safe_path(relative_key)

        def _unlink() -> None:
            if target_path.is_file():
                target_path.unlink(missing_ok=True)

        await asyncio.to_thread(_unlink)
