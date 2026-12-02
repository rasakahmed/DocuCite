"""Repository for database and pgvector extension readiness probes."""

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


class HealthRepository:
    """Executes low-cost PostgreSQL and pgvector extension probes."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def check_database_and_pgvector(self) -> tuple[bool, str | None]:
        """Verify database connectivity and inspect installed pgvector version."""
        await self._session.execute(text("SELECT 1"))
        result = await self._session.execute(
            text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
        )
        ext_version = result.scalar_one_or_none()
        return True, str(ext_version) if ext_version is not None else None
