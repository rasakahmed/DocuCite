"""Background task entrypoint opening a standalone AsyncSession for ingestion."""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.ai.embeddings.embedder import EmbeddingProvider, build_default_embedder
from app.core.config import Settings, get_settings
from app.core.database import AsyncSessionLocal
from app.services.ingestion_service import IngestionService
from app.services.storage_service import StorageService


async def run_document_ingestion_task(
    *,
    document_id: uuid.UUID,
    job_id: uuid.UUID,
    session_factory: async_sessionmaker[AsyncSession] = AsyncSessionLocal,
    settings: Settings | None = None,
    embedder: EmbeddingProvider | None = None,
    force_reembed: bool = False,
) -> None:
    """Execute document ingestion in an isolated DB session outside the HTTP request scope."""
    resolved_settings = settings or get_settings()
    resolved_embedder = embedder or build_default_embedder(resolved_settings)
    storage = StorageService(resolved_settings.storage_dir)

    async with session_factory() as session:
        service = IngestionService(
            session=session,
            settings=resolved_settings,
            storage=storage,
            embedder=resolved_embedder,
        )
        await service.process_document_job(
            document_id=document_id,
            job_id=job_id,
            force_reembed=force_reembed,
        )
