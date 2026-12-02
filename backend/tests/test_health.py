"""API tests for health liveness, readiness, and structured error envelope."""

from httpx import ASGITransport, AsyncClient

from app.api.v1.health import get_readiness_service
from app.core.config import get_settings
from app.main import create_app
from app.repositories.health_repository import HealthRepository
from app.services.health_service import HealthService


class StubHealthyRepo(HealthRepository):
    """Test double simulating a healthy Postgres + pgvector instance."""

    def __init__(self) -> None:
        pass

    async def check_database_and_pgvector(self) -> tuple[bool, str | None]:
        return True, "0.8.0"


class StubMissingPgvectorRepo(HealthRepository):
    """Test double simulating Postgres reachable without pgvector installed."""

    def __init__(self) -> None:
        pass

    async def check_database_and_pgvector(self) -> tuple[bool, str | None]:
        return True, None


class StubUnreachableDbRepo(HealthRepository):
    """Test double simulating a database connection failure."""

    def __init__(self) -> None:
        pass

    async def check_database_and_pgvector(self) -> tuple[bool, str | None]:
        raise ConnectionError("connection refused")


async def test_liveness_endpoint_returns_ok(async_client: AsyncClient) -> None:
    response = await async_client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "DocuCite"
    assert "version" in body


async def test_readiness_endpoint_returns_ready_when_db_and_pgvector_ok() -> None:
    app = create_app()
    app.dependency_overrides[get_readiness_service] = lambda: HealthService(
        settings=get_settings(),
        repository=StubHealthyRepo(),
    )
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        response = await client.get("/api/v1/health/ready")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "service": "DocuCite",
        "database": "connected",
        "pgvector_version": "0.8.0",
    }


async def test_readiness_endpoint_returns_503_when_pgvector_missing() -> None:
    app = create_app()
    app.dependency_overrides[get_readiness_service] = lambda: HealthService(
        settings=get_settings(),
        repository=StubMissingPgvectorRepo(),
    )
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        response = await client.get("/api/v1/health/ready")

    assert response.status_code == 503
    body = response.json()
    assert body["error"]["code"] == "SERVICE_UNAVAILABLE"
    assert body["error"]["details"] == {"database": "connected", "pgvector": "missing"}


async def test_readiness_endpoint_returns_503_when_db_unreachable() -> None:
    app = create_app()
    app.dependency_overrides[get_readiness_service] = lambda: HealthService(
        settings=get_settings(),
        repository=StubUnreachableDbRepo(),
    )
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        response = await client.get("/api/v1/health/ready")

    assert response.status_code == 503
    body = response.json()
    assert body["error"]["code"] == "SERVICE_UNAVAILABLE"
    assert body["error"]["details"] == {"database": "unreachable"}


async def test_unknown_route_returns_standard_error_envelope(async_client: AsyncClient) -> None:
    response = await async_client.get("/api/v1/non-existent-route")
    assert response.status_code == 404
    body = response.json()
    assert "error" in body
    assert body["error"]["code"] == "HTTP_404"
