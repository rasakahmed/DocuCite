"""Health check response schemas."""

from typing import Literal

from pydantic import BaseModel


class LivenessResponse(BaseModel):
    """Fast process liveness response."""

    status: Literal["ok"]
    service: str
    environment: str
    version: str


class ReadinessResponse(BaseModel):
    """Infrastructure readiness response verifying Postgres and pgvector."""

    status: Literal["ready"]
    service: str
    database: Literal["connected"]
    pgvector_version: str
