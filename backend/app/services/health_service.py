"""Health and readiness domain service."""

import logging

from app import __version__
from app.core.config import Settings
from app.core.exceptions import ServiceUnavailableError
from app.repositories.health_repository import HealthRepository
from app.schemas.health import LivenessResponse, ReadinessResponse

logger = logging.getLogger(__name__)


class HealthService:
    """Coordinates liveness and infrastructure readiness checks."""

    def __init__(self, settings: Settings, repository: HealthRepository | None = None) -> None:
        self._settings = settings
        self._repository = repository

    def get_liveness(self) -> LivenessResponse:
        """Return immediate process liveness metadata."""
        return LivenessResponse(
            status="ok",
            service=self._settings.app_name,
            environment=self._settings.app_env,
            version=__version__,
        )

    async def get_readiness(self) -> ReadinessResponse:
        """Verify live PostgreSQL connection and active pgvector extension."""
        if self._repository is None:
            raise ServiceUnavailableError("Health repository was not provided.")

        try:
            _, pgvector_version = await self._repository.check_database_and_pgvector()
        except Exception as exc:
            logger.warning("Database readiness check failed: %s", exc)
            raise ServiceUnavailableError(
                "Database connection is unavailable.",
                details={"database": "unreachable"},
            ) from exc

        if not pgvector_version:
            raise ServiceUnavailableError(
                "PostgreSQL is reachable, but the pgvector extension is not installed.",
                details={"database": "connected", "pgvector": "missing"},
            )

        return ReadinessResponse(
            status="ready",
            service=self._settings.app_name,
            database="connected",
            pgvector_version=pgvector_version,
        )
