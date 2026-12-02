"""Liveness and readiness HTTP endpoints (thin router delegating to HealthService)."""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.repositories.health_repository import HealthRepository
from app.schemas.common import ErrorResponse
from app.schemas.health import LivenessResponse, ReadinessResponse
from app.services.health_service import HealthService

router = APIRouter(prefix="/health", tags=["health"])


def get_liveness_service(
    settings: Annotated[Settings, Depends(get_settings)],
) -> HealthService:
    """Provide HealthService for DB-free liveness checks."""
    return HealthService(settings=settings)


def get_readiness_service(
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> HealthService:
    """Provide HealthService wired with an async HealthRepository."""
    return HealthService(settings=settings, repository=HealthRepository(session))


@router.get("", response_model=LivenessResponse, summary="Service liveness probe")
async def liveness_check(
    service: Annotated[HealthService, Depends(get_liveness_service)],
) -> LivenessResponse:
    """Return 200 OK if the API process is responsive."""
    return service.get_liveness()


@router.get(
    "/ready",
    response_model=ReadinessResponse,
    responses={503: {"model": ErrorResponse}},
    summary="Database and pgvector readiness probe",
)
async def readiness_check(
    service: Annotated[HealthService, Depends(get_readiness_service)],
) -> ReadinessResponse:
    """Return 200 Ready only when PostgreSQL and pgvector are operational."""
    return await service.get_readiness()
