"""Shared pytest fixtures for FastAPI HTTP client testing."""

from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import create_app


@pytest.fixture
async def async_client() -> AsyncIterator[AsyncClient]:
    """Provide an in-process httpx AsyncClient against a fresh FastAPI instance."""
    test_app = create_app()
    transport = ASGITransport(app=test_app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield client
