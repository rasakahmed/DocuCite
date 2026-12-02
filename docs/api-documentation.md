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

## 2. Implemented Endpoints (Phase 1)

| Method | Path | Auth | Purpose |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/health` | Public | Fast liveness check returning service name, environment, and version. |
| `GET` | `/api/v1/health/ready` | Public | Readiness check verifying live PostgreSQL connectivity and `pgvector` extension installation (`503` if degraded). |

---

## 3. Planned MVP Endpoint Map (Phases 2–5)

### Authentication (`Phase 2`)
- `POST /api/v1/auth/register` — Create user account
- `POST /api/v1/auth/login` — Authenticate and issue token
- `POST /api/v1/auth/logout` — Revoke/clear session
- `GET /api/v1/auth/me` — Current authenticated user profile

### Documents (`Phase 2`)
- `POST /api/v1/documents/upload` — Multi-file PDF/TXT upload + enqueue background ingestion
- `GET /api/v1/documents` — Paginated user documents with processing status
- `GET /api/v1/documents/{document_id}` — Document metadata + latest job status
- `GET /api/v1/documents/{document_id}/file` — Authenticated private file stream for PDF/TXT viewer
- `POST /api/v1/documents/{document_id}/reprocess` — Re-run ingestion on a failed document
- `DELETE /api/v1/documents/{document_id}` — Delete document, private file, and cascaded vectors

### Collections (`Phase 2`)
- `POST /api/v1/collections` — Create collection
- `GET /api/v1/collections` — List user collections with document counts
- `GET /api/v1/collections/{collection_id}` — Collection details + member documents
- `PATCH /api/v1/collections/{collection_id}` — Rename / update description
- `DELETE /api/v1/collections/{collection_id}` — Delete collection
- `POST /api/v1/collections/{collection_id}/documents` — Add documents to collection
- `DELETE /api/v1/collections/{collection_id}/documents/{document_id}` — Remove document from collection

### Retrieval & Grounded Chat (`Phases 3–4`)
- `POST /api/v1/conversations` — Start conversation (scoped to `collection_id` or `document_id`)
- `GET /api/v1/conversations` — List conversations
- `GET /api/v1/conversations/{conversation_id}` — Conversation + ordered messages + verified citations
- `PATCH /api/v1/conversations/{conversation_id}` — Rename conversation
- `DELETE /api/v1/conversations/{conversation_id}` — Delete conversation
- `POST /api/v1/conversations/{conversation_id}/messages` — Ask question (SSE streaming + verified citations / refusal)

### Dashboard (`Phase 5`)
- `GET /api/v1/dashboard/summary` — Document/collection/conversation counts, recent uploads, recent chats, active ingestion jobs
