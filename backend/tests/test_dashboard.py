"""Integration tests for GET /api/v1/dashboard/summary."""

import uuid
from collections.abc import AsyncGenerator, AsyncIterator
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.api.deps import (
    get_embedding_provider,
    get_session_factory,
    get_storage_service,
)
from app.core.config import get_settings
from app.core.database import get_db
from app.main import create_app
from app.models.document import Document, DocumentStatus
from app.models.user import User
from app.services.storage_service import StorageService
from tests.test_phase2_integration import CountingDeterministicEmbedder


@pytest.fixture
async def dashboard_env(
    tmp_path: Path,
) -> AsyncIterator[tuple[AsyncClient, async_sessionmaker[AsyncSession]]]:
    base_settings = get_settings()
    storage_dir = tmp_path / "uploads"
    test_settings = base_settings.model_copy(
        update={
            "storage_dir": storage_dir,
            "embedding_model_name": "test-deterministic-minilm-384",
            "embedding_dimension": 384,
        }
    )
    test_engine = create_async_engine(test_settings.database_url, poolclass=NullPool)
    session_factory = async_sessionmaker(
        bind=test_engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )
    embedder = CountingDeterministicEmbedder()
    storage = StorageService(storage_dir)

    async with session_factory() as cleanup:
        await cleanup.execute(delete(User).where(User.email.like("%@docucite-dash.io")))
        await cleanup.commit()

    app = create_app()

    async def _override_get_db() -> AsyncGenerator[AsyncSession, None]:
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_session_factory] = lambda: session_factory
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_storage_service] = lambda: storage
    app.dependency_overrides[get_embedding_provider] = lambda: embedder

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        yield client, session_factory

    async with session_factory() as cleanup:
        await cleanup.execute(delete(User).where(User.email.like("%@docucite-dash.io")))
        await cleanup.commit()

    await test_engine.dispose()


async def _register_user(client: AsyncClient, prefix: str) -> tuple[dict[str, str], uuid.UUID]:
    email = f"{prefix}-{uuid.uuid4().hex[:8]}@docucite-dash.io"
    resp = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": "Dashboard User", "password": "StrongPass!234"},
    )
    assert resp.status_code == 201
    client.cookies.clear()
    data = resp.json()
    return {"Authorization": f"Bearer {data['access_token']}"}, uuid.UUID(data["user"]["id"])


async def test_dashboard_summary_empty_populated_and_isolated(
    dashboard_env: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
) -> None:
    client, session_factory = dashboard_env
    headers_a, user_a_id = await _register_user(client, "usera")
    headers_b, _ = await _register_user(client, "userb")

    # 1. Empty state for a brand-new user
    empty = (await client.get("/api/v1/dashboard/summary", headers=headers_a)).json()
    assert empty["counts"] == {
        "documents_total": 0,
        "documents_ready": 0,
        "documents_in_progress": 0,
        "documents_failed": 0,
        "chunks_total": 0,
        "collections_total": 0,
        "conversations_total": 0,
    }
    assert empty["recent_documents"] == []
    assert empty["recent_conversations"] == []
    assert empty["active_documents"] == []

    # 2. Populate collection, ready document, queued document, and conversation for User A
    col = (
        await client.post(
            "/api/v1/collections",
            headers=headers_a,
            json={"name": "Quarterly Filings"},
        )
    ).json()
    await client.post(
        "/api/v1/documents/upload",
        headers=headers_a,
        data={"collection_id": col["id"]},
        files=[("files", ("q1_notes.txt", b"Q1 revenue grew by 14 percent.", "text/plain"))],
    )
    await client.post(
        "/api/v1/conversations",
        headers=headers_a,
        json={"collection_id": col["id"], "title": "Q1 Review"},
    )

    queued_id = uuid.uuid4()
    async with session_factory() as session:
        session.add(
            Document(
                id=queued_id,
                user_id=user_a_id,
                original_filename="queued_scan.pdf",
                storage_path=f"{user_a_id}/{queued_id}.pdf",
                mime_type="application/pdf",
                file_size_bytes=512,
                sha256_hash="f" * 64,
                status=DocumentStatus.PROCESSING.value,
            )
        )
        await session.commit()

    populated = (await client.get("/api/v1/dashboard/summary", headers=headers_a)).json()
    assert populated["counts"]["documents_total"] == 2
    assert populated["counts"]["documents_ready"] == 1
    assert populated["counts"]["documents_in_progress"] == 1
    assert populated["counts"]["chunks_total"] >= 1
    assert populated["counts"]["collections_total"] == 1
    assert populated["counts"]["conversations_total"] == 1
    assert len(populated["recent_documents"]) == 2
    assert len(populated["active_documents"]) == 1
    assert populated["active_documents"][0]["id"] == str(queued_id)
    assert populated["recent_conversations"][0]["title"] == "Q1 Review"

    # 3. User B sees zero of User A's activity
    isolated_b = (await client.get("/api/v1/dashboard/summary", headers=headers_b)).json()
    assert isolated_b["counts"]["documents_total"] == 0
    assert isolated_b["counts"]["collections_total"] == 0
    assert isolated_b["counts"]["conversations_total"] == 0
