"""End-to-end Phase 3 integration tests against live PostgreSQL + pgvector + all-MiniLM-L6-v2.

Verifies:
1. Semantic paraphrase retrieval (vector & hybrid find passage that keyword misses)
2. Exact lexical identifier retrieval (keyword & hybrid rank exact code ZXQ-9941-BETA #1)
3. Hybrid RRF score calculation, configurable top_k / rrf_k, and collection vs single-doc scoping
4. Stopword-only query safety in Postgres FTS
5. Non-ready document exclusion and strict cross-user 404 isolation
"""

import math
import uuid
from collections.abc import AsyncGenerator, AsyncIterator
from pathlib import Path

import pymupdf
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.ai.embeddings.embedder import SentenceTransformerEmbedder
from app.api.deps import (
    get_embedding_provider,
    get_session_factory,
    get_storage_service,
)
from app.core.config import get_settings
from app.core.database import get_db
from app.main import create_app
from app.models.document import Document, DocumentChunk, DocumentStatus
from app.models.user import User
from app.services.storage_service import StorageService


def _make_pdf(pages: list[str]) -> bytes:
    pdf = pymupdf.open()
    for body in pages:
        page = pdf.new_page()
        page.insert_text((72, 72), body)
    raw = bytes(pdf.tobytes())
    pdf.close()
    return raw


@pytest.fixture
async def retrieval_env(
    tmp_path: Path,
) -> AsyncIterator[tuple[AsyncClient, async_sessionmaker[AsyncSession]]]:
    base_settings = get_settings()
    storage_dir = tmp_path / "uploads"
    test_settings = base_settings.model_copy(
        update={
            "storage_dir": storage_dir,
            "embedding_model_name": "sentence-transformers/all-MiniLM-L6-v2",
            "embedding_dimension": 384,
            "chunk_size_tokens": 250,
            "chunk_overlap_tokens": 40,
        }
    )

    test_engine = create_async_engine(test_settings.database_url, poolclass=NullPool)
    session_factory = async_sessionmaker(
        bind=test_engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )
    real_embedder = SentenceTransformerEmbedder(
        model_name="sentence-transformers/all-MiniLM-L6-v2",
        dimension=384,
        batch_size=16,
    )
    storage = StorageService(storage_dir)

    async with session_factory() as cleanup_session:
        await cleanup_session.execute(
            delete(User).where(User.email.like("%@docucite-p3test.io"))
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
    app.dependency_overrides[get_embedding_provider] = lambda: real_embedder

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        yield client, session_factory

    async with session_factory() as cleanup_session:
        await cleanup_session.execute(
            delete(User).where(User.email.like("%@docucite-p3test.io"))
        )
        await cleanup_session.commit()

    await test_engine.dispose()


async def _register_headers(client: AsyncClient, prefix: str) -> tuple[dict[str, str], uuid.UUID]:
    email = f"{prefix}-{uuid.uuid4().hex[:8]}@docucite-p3test.io"
    resp = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": "RAG Tester", "password": "StrongPass!234"},
    )
    assert resp.status_code == 201, resp.text
    client.cookies.clear()
    body = resp.json()
    return {"Authorization": f"Bearer {body['access_token']}"}, uuid.UUID(body["user"]["id"])


async def test_vector_keyword_and_hybrid_rrf_complementarity_and_scoping(
    retrieval_env: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
) -> None:
    client, _ = retrieval_env
    headers, _ = await _register_headers(client, "hybrid")

    col = (
        await client.post(
            "/api/v1/collections",
            headers=headers,
            json={"name": "Engineering Corpus"},
        )
    ).json()
    col_id = col["id"]

    ev_pdf = _make_pdf(
        [
            "Automobile battery endurance drops substantially during freezing winter temperatures.",
        ]
    )
    sec_pdf = _make_pdf(
        [
            "General enterprise handbook for cloud identity and access administration.",
            (
                "Compliance control ZXQ-9941-BETA mandates hardware security module "
                "key rotation every 90 days."
            ),
        ]
    )

    upload_resp = await client.post(
        "/api/v1/documents/upload",
        headers=headers,
        data={"collection_id": col_id},
        files=[
            ("files", ("ev_winter.pdf", ev_pdf, "application/pdf")),
            ("files", ("security_controls.pdf", sec_pdf, "application/pdf")),
        ],
    )
    assert upload_resp.status_code == 201, upload_resp.text
    ev_doc_id = upload_resp.json()["uploaded"][0]["id"]
    sec_doc_id = upload_resp.json()["uploaded"][1]["id"]

    # 1. Paraphrase query with zero shared content words -> keyword misses, vector & hybrid hit #1
    paraphrase_q = "How does cold weather affect electric car driving range?"

    kw_paraphrase = (
        await client.post(
            "/api/v1/retrieval/search",
            headers=headers,
            json={"query": paraphrase_q, "collection_id": col_id, "mode": "keyword", "top_k": 3},
        )
    ).json()
    assert all(r["document_id"] != ev_doc_id for r in kw_paraphrase["results"])

    vec_paraphrase = (
        await client.post(
            "/api/v1/retrieval/search",
            headers=headers,
            json={"query": paraphrase_q, "collection_id": col_id, "mode": "vector", "top_k": 3},
        )
    ).json()
    assert vec_paraphrase["results"][0]["document_id"] == ev_doc_id
    assert vec_paraphrase["results"][0]["page_number"] == 1

    hyb_paraphrase = (
        await client.post(
            "/api/v1/retrieval/search",
            headers=headers,
            json={"query": paraphrase_q, "collection_id": col_id, "mode": "hybrid", "top_k": 3},
        )
    ).json()
    assert hyb_paraphrase["results"][0]["document_id"] == ev_doc_id

    # 2. Exact identifier code ZXQ-9941-BETA -> keyword and hybrid surface sec_pdf Page 2 at Rank #1
    kw_exact = (
        await client.post(
            "/api/v1/retrieval/search",
            headers=headers,
            json={
                "query": "ZXQ-9941-BETA",
                "collection_id": col_id,
                "mode": "keyword",
                "top_k": 2,
            },
        )
    ).json()
    assert kw_exact["total"] == 1
    assert kw_exact["results"][0]["document_id"] == sec_doc_id
    assert kw_exact["results"][0]["page_number"] == 2
    assert kw_exact["results"][0]["keyword_rank"] == 1
    assert kw_exact["results"][0]["vector_rank"] is None

    hyb_exact = (
        await client.post(
            "/api/v1/retrieval/search",
            headers=headers,
            json={
                "query": "ZXQ-9941-BETA key rotation",
                "collection_id": col_id,
                "mode": "hybrid",
                "top_k": 1,
                "rrf_k": 10,
            },
        )
    ).json()
    assert hyb_exact["total"] == 1
    top_hyb = hyb_exact["results"][0]
    assert top_hyb["document_id"] == sec_doc_id
    assert top_hyb["page_number"] == 2
    assert top_hyb["vector_rank"] == 1
    assert top_hyb["keyword_rank"] == 1
    assert math.isclose(top_hyb["score"], 2.0 / 11.0, rel_tol=1e-6)

    # 3. Single-document scope restricts search strictly to that document
    scoped_ev_only = (
        await client.post(
            "/api/v1/retrieval/search",
            headers=headers,
            json={
                "query": "ZXQ-9941-BETA",
                "document_id": ev_doc_id,
                "mode": "keyword",
                "top_k": 5,
            },
        )
    ).json()
    assert scoped_ev_only["total"] == 0

    # 4. Stopword-only query in keyword mode returns empty results cleanly
    stopwords_only = (
        await client.post(
            "/api/v1/retrieval/search",
            headers=headers,
            json={
                "query": "the and or is?",
                "collection_id": col_id,
                "mode": "keyword",
                "top_k": 5,
            },
        )
    ).json()
    assert stopwords_only["total"] == 0


async def test_retrieval_excludes_non_ready_docs_and_enforces_cross_user_isolation(
    retrieval_env: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
) -> None:
    client, session_factory = retrieval_env
    headers_a, user_a_id = await _register_headers(client, "ownera")
    headers_b, _ = await _register_headers(client, "ownerb")

    col_a = (
        await client.post(
            "/api/v1/collections",
            headers=headers_a,
            json={"name": "Owner A Vault"},
        )
    ).json()
    col_a_id = uuid.UUID(col_a["id"])

    # Insert a QUEUED document directly to verify non-ready documents never leak into retrieval
    queued_doc_id = uuid.uuid4()
    async with session_factory() as session:
        queued_doc = Document(
            id=queued_doc_id,
            user_id=user_a_id,
            original_filename="unprocessed.txt",
            storage_path=f"{user_a_id}/{queued_doc_id}.txt",
            mime_type="text/plain",
            file_size_bytes=64,
            sha256_hash="0" * 64,
            status=DocumentStatus.QUEUED.value,
        )
        session.add(queued_doc)
        await session.flush()
        session.add(
            DocumentChunk(
                document_id=queued_doc_id,
                user_id=user_a_id,
                chunk_index=0,
                page_number=1,
                page_end=1,
                char_start=0,
                char_end=35,
                token_count=5,
                content="Unprocessed secret token OMEGA-7777",
                embedding=[0.01] * 384,
                embedding_model="sentence-transformers/all-MiniLM-L6-v2",
            )
        )
        await session.commit()

    non_ready_search = await client.post(
        "/api/v1/retrieval/search",
        headers=headers_a,
        json={
            "query": "OMEGA-7777",
            "document_id": str(queued_doc_id),
            "mode": "hybrid",
        },
    )
    assert non_ready_search.status_code == 200
    assert non_ready_search.json()["total"] == 0

    # Cross-user isolation: User B receives 404 for both User A's collection and document
    cross_col = await client.post(
        "/api/v1/retrieval/search",
        headers=headers_b,
        json={"query": "anything", "collection_id": str(col_a_id), "mode": "hybrid"},
    )
    assert cross_col.status_code == 404

    cross_doc = await client.post(
        "/api/v1/retrieval/search",
        headers=headers_b,
        json={"query": "anything", "document_id": str(queued_doc_id), "mode": "vector"},
    )
    assert cross_doc.status_code == 404

    # Invalid scope (neither collection_id nor document_id) returns 422 validation envelope
    invalid_scope = await client.post(
        "/api/v1/retrieval/search",
        headers=headers_a,
        json={"query": "missing scope", "mode": "hybrid"},
    )
    assert invalid_scope.status_code == 422
    assert invalid_scope.json()["error"]["code"] == "VALIDATION_ERROR"
