# API Documentation (v1)

Base prefix: `/api/v1`

---

## 1. API Design Conventions

- **Authentication (Phase 2+):** Bearer JWT in `Authorization: Bearer <token>` header (or HTTP-only cookie adapter). Every resource endpoint enforces per-user ownership (`user_id`).
- **Consistent Error Envelope:** All `4xx`/`5xx` responses follow a uniform JSON schema:
  ```json
  {
    "error": {
      "code": "RESOURCE_NOT_FOUND",
      "message": "Document not found.",
      "details": null
    }
  }
  ```
  Stack traces and internal SQL errors are logged server-side and never leaked to clients.

---

## 2. Implemented Endpoints (Phases 1–5 — Complete MVP API)

| Method | Path | Auth | Purpose |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/health` | Public | Fast liveness check returning service name, environment, and version. |
| `GET` | `/api/v1/health/ready` | Public | Readiness check verifying live PostgreSQL connectivity and `pgvector` extension installation (`503` if degraded). |
| `POST` | `/api/v1/auth/register` | Public | Register user account (Argon2id hash) and issue JWT + `HttpOnly` cookie. |
| `POST` | `/api/v1/auth/login` | Public | Authenticate user and issue JWT + `HttpOnly` cookie. |
| `POST` | `/api/v1/auth/logout` | User | Increment `users.token_version` (revoking active JWTs) and clear cookie. |
| `GET` | `/api/v1/auth/me` | User | Return current authenticated user profile. |
| `GET` | `/api/v1/dashboard/summary` | User | Workspace counts, recent documents, recent conversations, and active ingestion jobs. |
| `POST` | `/api/v1/documents/upload` | User | Multi-file PDF/TXT upload (magic-byte + UTF-8 check) + enqueue `BackgroundTasks` ingestion. |
| `GET` | `/api/v1/documents` | User | List user's documents (filterable by `status` and `collection_id`). |
| `GET` | `/api/v1/documents/{document_id}` | User | Document details, chunk count, and latest processing job status. |
| `GET` | `/api/v1/documents/{document_id}/file` | User | Stream private stored PDF/TXT file (`X-Content-Type-Options: nosniff`). |
| `POST` | `/api/v1/documents/{document_id}/reprocess` | User | Re-run background ingestion on a `failed` document. |
| `DELETE` | `/api/v1/documents/{document_id}` | User | Delete document, cascaded `pgvector` chunks, and private stored file. |
| `POST` | `/api/v1/collections` | User | Create collection (`409` on duplicate name per user). |
| `GET` | `/api/v1/collections` | User | List collections with `document_count` and `ready_document_count`. |
| `GET` | `/api/v1/collections/{collection_id}` | User | Collection details + member documents. |
| `PATCH` | `/api/v1/collections/{collection_id}` | User | Rename or update description of a collection. |
| `DELETE` | `/api/v1/collections/{collection_id}` | User | Delete collection without deleting underlying documents. |
| `POST` | `/api/v1/collections/{collection_id}/documents` | User | Attach one or more owned documents to a collection. |
| `DELETE` | `/api/v1/collections/{collection_id}/documents/{document_id}` | User | Detach a document from a collection. |
| `POST` | `/api/v1/retrieval/search` | User | Search ready chunks in a collection or single document via `vector`, `keyword`, or `hybrid` RRF (`top_k`, `candidate_k`, `rrf_k`). |
| `POST` | `/api/v1/conversations` | User | Start conversation scoped to `collection_id` or `document_id`. |
| `GET` | `/api/v1/conversations` | User | List user conversations with message counts. |
| `GET` | `/api/v1/conversations/{conversation_id}` | User | Full conversation history with ordered messages and verified citations. |
| `PATCH` | `/api/v1/conversations/{conversation_id}` | User | Rename conversation. |
| `DELETE` | `/api/v1/conversations/{conversation_id}` | User | Delete conversation and cascaded messages/citations. |
| `POST` | `/api/v1/conversations/{conversation_id}/messages` | User | Ask grounded question; returns persisted answer + verified citations (or exact refusal). |
| `POST` | `/api/v1/conversations/{conversation_id}/messages/stream` | User | Ask grounded question via Server-Sent Events (`status`, `metadata`, `delta`, `citations`, `done`). |

---

## 3. Rate Limiting & HTTP Security Headers

- **In-Memory Sliding Window Rate Limiter (`app/core/rate_limit.py`):**
  - `auth` (`/auth/register`, `/auth/login`): default `20` requests / minute / IP (`RATE_LIMIT_AUTH_PER_MINUTE`)
  - `upload` (`/documents/upload`, `/documents/{id}/reprocess`): default `30` requests / minute / IP (`RATE_LIMIT_UPLOAD_PER_MINUTE`)
  - `chat` (`/conversations/{id}/messages`, `/conversations/{id}/messages/stream`, `/retrieval/search`): default `30` requests / minute / IP (`RATE_LIMIT_CHAT_PER_MINUTE`)
  - Exceeding a bucket returns `HTTP 429 Too Many Requests` (`code: "RATE_LIMIT_EXCEEDED"`) with a standard `Retry-After: <seconds>` response header.
- **Security Headers Middleware (`app/main.py`):**
  - `X-Content-Type-Options: nosniff`
  - `X-Frame-Options: SAMEORIGIN`
  - `Referrer-Policy: strict-origin-when-cross-origin`
  - `Permissions-Policy: geolocation=(), microphone=(), camera=()`
