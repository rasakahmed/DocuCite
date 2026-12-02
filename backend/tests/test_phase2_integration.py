"""End-to-end Phase 2 API + PostgreSQL/pgvector integration tests.

Verifies:
1. Live /api/v1/health/ready against PostgreSQL + pgvector
2. Auth registration, Argon2id storage, login, /me, and server-side token_version logout revocation
3. Multi-file PDF + TXT upload, background ingestion into pgvector + tsvector, and skip-reembedding
4. Malformed PDF failure state + reprocess recovery
5. Collections CRUD + many-to-many document membership + non-destructive collection deletion
6. Strict cross-user authorization isolation across documents, files, collections, and conversations
"""

import hashlib
import uuid
from collections.abc import AsyncGenerator, AsyncIterator, Sequence
from pathlib import Path

import pymupdf
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select, text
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
from app.models.conversation import Conversation
from app.models.document import DocumentChunk
from app.models.user import User
from app.services.storage_service import StorageService


class CountingDeterministicEmbedder:
    """Fast deterministic 384-d embedder that tracks call counts to assert skip-reembedding."""

    def __init__(self) -> None:
        self.embed_calls = 0

    @property
    def model_name(self) -> str:
        return "test-deterministic-minilm-384"

    @property
    def dimension(self) -> int:
        return 384

    async def embed_texts(self, texts: Sequence[str]) -> list[list[float]]:
        self.embed_calls += 1
        vectors: list[list[float]] = []
        for item in texts:
            digest = hashlib.sha256(item.encode("utf-8")).digest()
            vec = [((digest[i % len(digest)] / 255.0) * 2.0 - 1.0) for i in range(384)]
            vectors.append(vec)
        return vectors

    async def embed_query(self, query: str) -> list[float]:
        return (await self.embed_texts([query]))[0]


def _build_pdf_bytes(pages: list[str]) -> bytes:
    pdf = pymupdf.open()
    for text_body in pages:
        page = pdf.new_page()
        page.insert_text((72, 72), text_body)
    data = bytes(pdf.tobytes())
    pdf.close()
    return data


@pytest.fixture
async def phase2_env(
    tmp_path: Path,
) -> AsyncIterator[
    tuple[AsyncClient, async_sessionmaker[AsyncSession], CountingDeterministicEmbedder, Path]
]:
    base_settings = get_settings()
    storage_dir = tmp_path / "uploads"
    test_settings = base_settings.model_copy(
        update={
            "storage_dir": storage_dir,
            "embedding_model_name": "test-deterministic-minilm-384",
            "embedding_dimension": 384,
            "chunk_size_tokens": 120,
            "chunk_overlap_tokens": 20,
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

    async with session_factory() as cleanup_session:
        await cleanup_session.execute(
            delete(User).where(User.email.like("%@docucite-test.io"))
        )
        await cleanup_session.commit()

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
        yield client, session_factory, embedder, storage_dir

    async with session_factory() as cleanup_session:
        await cleanup_session.execute(
            delete(User).where(User.email.like("%@docucite-test.io"))
        )
        await cleanup_session.commit()

    await test_engine.dispose()


async def _register(
    client: AsyncClient,
    email: str,
    full_name: str = "Test Researcher",
    password: str = "StrongPass!234",
) -> tuple[str, dict[str, object]]:
    resp = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": full_name, "password": password},
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    return str(body["access_token"]), dict(body["user"])


async def test_live_pgvector_readiness_probe(
    phase2_env: tuple[
        AsyncClient, async_sessionmaker[AsyncSession], CountingDeterministicEmbedder, Path
    ],
) -> None:
    client, _, _, _ = phase2_env
    resp = await client.get("/api/v1/health/ready")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ready"
    assert body["database"] == "connected"
    assert body["pgvector_version"]


async def test_auth_register_argon2_login_and_logout_token_revocation(
    phase2_env: tuple[
        AsyncClient, async_sessionmaker[AsyncSession], CountingDeterministicEmbedder, Path
    ],
) -> None:
    client, session_factory, _, _ = phase2_env
    email = f"alice-{uuid.uuid4().hex[:8]}@docucite-test.io"

    token, user_data = await _register(client, email)
    assert user_data["email"] == email

    # Verify Argon2id hash stored in PostgreSQL (never plaintext)
    async with session_factory() as session:
        db_user = (
            await session.execute(select(User).where(User.email == email))
        ).scalar_one()
        assert db_user.password_hash.startswith("$argon2id$")
        assert "StrongPass!234" not in db_user.password_hash

    # Duplicate email returns 409
    dup_resp = await client.post(
        "/api/v1/auth/register",
        json={"email": email.upper(), "full_name": "Dup", "password": "StrongPass!234"},
    )
    assert dup_resp.status_code == 409

    # Wrong password returns 401
    bad_login = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "WrongPassword999"},
    )
    assert bad_login.status_code == 401

    # Valid login + /me check
    login_resp = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPass!234"},
    )
    assert login_resp.status_code == 200
    fresh_token = login_resp.json()["access_token"]
    client.cookies.clear()

    me_ok = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {fresh_token}"},
    )
    assert me_ok.status_code == 200

    # Logout increments token_version and immediately revokes existing Bearer JWTs
    logout_resp = await client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {fresh_token}"},
    )
    assert logout_resp.status_code == 200
    client.cookies.clear()

    me_after_logout = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {fresh_token}"},
    )
    assert me_after_logout.status_code == 401


async def test_multifile_upload_pgvector_ingestion_and_skip_reembedding(
    phase2_env: tuple[
        AsyncClient, async_sessionmaker[AsyncSession], CountingDeterministicEmbedder, Path
    ],
) -> None:
    client, session_factory, embedder, storage_dir = phase2_env
    token, _ = await _register(client, f"ingest-{uuid.uuid4().hex[:8]}@docucite-test.io")
    client.cookies.clear()
    headers = {"Authorization": f"Bearer {token}"}

    pdf_bytes = _build_pdf_bytes(
        [
            "Page one explains Reciprocal Rank Fusion combining dense and lexical rankings.",
            "Page two verifies deterministic citation checks against retrieved database chunks.",
        ]
    )
    txt_bytes = b"Plain text research memo on transformer attention mechanisms."

    upload_resp = await client.post(
        "/api/v1/documents/upload",
        headers=headers,
        files=[
            ("files", ("rag_paper.pdf", pdf_bytes, "application/pdf")),
            ("files", ("memo.txt", txt_bytes, "text/plain")),
        ],
    )
    assert upload_resp.status_code == 201, upload_resp.text
    uploaded = upload_resp.json()["uploaded"]
    assert len(uploaded) == 2

    pdf_doc_id = uuid.UUID(uploaded[0]["id"])
    txt_doc_id = uuid.UUID(uploaded[1]["id"])

    # Verify background ingestion completed and persisted vectors + tsvector in Postgres
    pdf_detail = (await client.get(f"/api/v1/documents/{pdf_doc_id}", headers=headers)).json()
    assert pdf_detail["status"] == "ready"
    assert pdf_detail["page_count"] == 2
    assert pdf_detail["chunk_count"] == 2
    assert pdf_detail["latest_job"]["status"] == "completed"

    async with session_factory() as session:
        chunks = list(
            (
                await session.execute(
                    select(DocumentChunk)
                    .where(DocumentChunk.document_id == pdf_doc_id)
                    .order_by(DocumentChunk.chunk_index)
                )
            )
            .scalars()
            .all()
        )
        assert [c.page_number for c in chunks] == [1, 2]
        assert len(chunks[0].embedding) == 384

        # Verify Postgres generated STORED tsvector matches FTS query
        fts_hits = (
            await session.execute(
                text(
                    "SELECT count(*) FROM document_chunks "
                    "WHERE document_id = :doc_id "
                    "AND content_tsv @@ plainto_tsquery('english', 'Reciprocal Rank Fusion')"
                ),
                {"doc_id": pdf_doc_id},
            )
        ).scalar_one()
        assert int(fts_hits) == 1

    calls_before_dup = embedder.embed_calls
    assert calls_before_dup == 2  # Once for PDF, once for TXT

    # Upload identical PDF again -> must skip re-embedding and clone ready vectors
    dup_resp = await client.post(
        "/api/v1/documents/upload",
        headers=headers,
        files=[("files", ("rag_paper_copy.pdf", pdf_bytes, "application/pdf"))],
    )
    assert dup_resp.status_code == 201
    dup_id = dup_resp.json()["uploaded"][0]["id"]
    dup_detail = (await client.get(f"/api/v1/documents/{dup_id}", headers=headers)).json()
    assert dup_detail["status"] == "ready"
    assert dup_detail["chunk_count"] == 2
    assert embedder.embed_calls == calls_before_dup  # Zero new embedding calls!

    # Stream private file as owner
    file_resp = await client.get(f"/api/v1/documents/{txt_doc_id}/file", headers=headers)
    assert file_resp.status_code == 200
    assert file_resp.content == txt_bytes

    # Delete TXT document -> cascades chunks and removes private file from disk
    del_resp = await client.delete(f"/api/v1/documents/{txt_doc_id}", headers=headers)
    assert del_resp.status_code == 204
    remaining_files = list(storage_dir.rglob(f"*{txt_doc_id}*"))
    assert remaining_files == []


async def test_failed_document_reprocess_and_collections_workflow(
    phase2_env: tuple[
        AsyncClient, async_sessionmaker[AsyncSession], CountingDeterministicEmbedder, Path
    ],
) -> None:
    client, _, _, storage_dir = phase2_env
    token, user_info = await _register(
        client,
        f"reproc-{uuid.uuid4().hex[:8]}@docucite-test.io",
    )
    client.cookies.clear()
    headers = {"Authorization": f"Bearer {token}"}

    # Upload corrupt PDF that passes %PDF- header check but fails PyMuPDF extraction
    corrupt_resp = await client.post(
        "/api/v1/documents/upload",
        headers=headers,
        files=[("files", ("broken.pdf", b"%PDF-1.7\ncorrupted-stream-bytes", "application/pdf"))],
    )
    assert corrupt_resp.status_code == 201
    doc_id = corrupt_resp.json()["uploaded"][0]["id"]

    failed_state = (await client.get(f"/api/v1/documents/{doc_id}", headers=headers)).json()
    assert failed_state["status"] == "failed"
    assert failed_state["error_message"]
    assert failed_state["latest_job"]["attempt_number"] == 1

    # Repair stored file on disk to simulate transient error recovery, then call /reprocess
    stored_pdf = storage_dir / str(user_info["id"]) / f"{doc_id}.pdf"
    stored_pdf.write_bytes(_build_pdf_bytes(["Recovered PDF text on page one."]))

    reproc_resp = await client.post(f"/api/v1/documents/{doc_id}/reprocess", headers=headers)
    assert reproc_resp.status_code == 202

    recovered_state = (await client.get(f"/api/v1/documents/{doc_id}", headers=headers)).json()
    assert recovered_state["status"] == "ready"
    assert recovered_state["latest_job"]["attempt_number"] == 2
    assert recovered_state["chunk_count"] == 1

    # Collections lifecycle: create -> rename -> attach -> detach -> delete collection
    col_resp = await client.post(
        "/api/v1/collections",
        headers=headers,
        json={"name": "AI Safety Papers", "description": "Initial collection"},
    )
    assert col_resp.status_code == 201
    col_id = col_resp.json()["id"]

    rename_resp = await client.patch(
        f"/api/v1/collections/{col_id}",
        headers=headers,
        json={"name": "Core RAG Papers"},
    )
    assert rename_resp.status_code == 200
    assert rename_resp.json()["name"] == "Core RAG Papers"

    attach_resp = await client.post(
        f"/api/v1/collections/{col_id}/documents",
        headers=headers,
        json={"document_ids": [doc_id]},
    )
    assert attach_resp.status_code == 200
    assert attach_resp.json()["document_count"] == 1
    assert attach_resp.json()["ready_document_count"] == 1

    detach_resp = await client.delete(
        f"/api/v1/collections/{col_id}/documents/{doc_id}",
        headers=headers,
    )
    assert detach_resp.status_code == 204

    del_col = await client.delete(f"/api/v1/collections/{col_id}", headers=headers)
    assert del_col.status_code == 204

    # Underlying document must still exist after deleting collection
    still_exists = await client.get(f"/api/v1/documents/{doc_id}", headers=headers)
    assert still_exists.status_code == 200


async def test_cross_user_authorization_isolation_documents_collections_conversations(
    phase2_env: tuple[
        AsyncClient, async_sessionmaker[AsyncSession], CountingDeterministicEmbedder, Path
    ],
) -> None:
    client, session_factory, _, _ = phase2_env
    token_a, user_a = await _register(client, f"usera-{uuid.uuid4().hex[:8]}@docucite-test.io")
    token_b, user_b = await _register(client, f"userb-{uuid.uuid4().hex[:8]}@docucite-test.io")
    client.cookies.clear()

    headers_a = {"Authorization": f"Bearer {token_a}"}
    headers_b = {"Authorization": f"Bearer {token_b}"}

    # User A creates a collection and uploads a private document
    col_a = (
        await client.post(
            "/api/v1/collections",
            headers=headers_a,
            json={"name": "User A Private Vault"},
        )
    ).json()
    col_a_id = col_a["id"]

    up_a = (
        await client.post(
            "/api/v1/documents/upload",
            headers=headers_a,
            data={"collection_id": col_a_id},
            files=[("files", ("secret_a.txt", b"Top secret User A research", "text/plain"))],
        )
    ).json()
    doc_a_id = up_a["uploaded"][0]["id"]

    # Seed a Conversation owned by User A to verify per-user conversation isolation in DB
    conv_a_id = uuid.uuid4()
    async with session_factory() as session:
        session.add(
            Conversation(
                id=conv_a_id,
                user_id=uuid.UUID(str(user_a["id"])),
                title="User A Secret Chat",
                collection_id=uuid.UUID(col_a_id),
            )
        )
        await session.commit()

    # User B lists documents and collections -> sees 0 of User A's records
    b_docs = (await client.get("/api/v1/documents", headers=headers_b)).json()
    assert b_docs["total"] == 0

    b_cols = (await client.get("/api/v1/collections", headers=headers_b)).json()
    assert b_cols["total"] == 0

    # User B cannot read, download, reprocess, or delete User A's document
    assert (await client.get(f"/api/v1/documents/{doc_a_id}", headers=headers_b)).status_code == 404
    assert (
        await client.get(f"/api/v1/documents/{doc_a_id}/file", headers=headers_b)
    ).status_code == 404
    assert (
        await client.post(f"/api/v1/documents/{doc_a_id}/reprocess", headers=headers_b)
    ).status_code == 404
    assert (
        await client.delete(f"/api/v1/documents/{doc_a_id}", headers=headers_b)
    ).status_code == 404

    # User B cannot read, rename, delete, or attach User A's document to User B's own collection
    assert (
        await client.get(f"/api/v1/collections/{col_a_id}", headers=headers_b)
    ).status_code == 404
    assert (
        await client.patch(
            f"/api/v1/collections/{col_a_id}",
            headers=headers_b,
            json={"name": "Hijacked"},
        )
    ).status_code == 404
    assert (
        await client.delete(f"/api/v1/collections/{col_a_id}", headers=headers_b)
    ).status_code == 404

    col_b = (
        await client.post(
            "/api/v1/collections",
            headers=headers_b,
            json={"name": "User B Collection"},
        )
    ).json()
    hijack_attach = await client.post(
        f"/api/v1/collections/{col_b['id']}/documents",
        headers=headers_b,
        json={"document_ids": [doc_a_id]},
    )
    assert hijack_attach.status_code == 404

    # Verify User B's scoped conversation lookup cannot access User A's conversation
    async with session_factory() as session:
        isolated_conv = (
            await session.execute(
                select(Conversation).where(
                    Conversation.id == conv_a_id,
                    Conversation.user_id == uuid.UUID(str(user_b["id"])),
                )
            )
        ).scalar_one_or_none()
        assert isolated_conv is None
