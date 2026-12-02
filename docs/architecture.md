# System Architecture

DocuCite is built as a **modular monolith**: a single deployable backend service with strict internal layer boundaries paired with a Next.js App Router frontend and a single PostgreSQL + `pgvector` database handling relational metadata, dense vector search, and full-text keyword search.

---

## 1. High-Level Architecture Diagram

```mermaid
flowchart LR
    subgraph Client["Frontend (Next.js App Router + TypeScript)"]
        UI["Minimal SaaS Workspace<br/>(shadcn/ui + Tailwind)"]
        TQ["TanStack Query + RHF/Zod"]
        PDF["PDF.js / Text Page Viewer"]
    end

    subgraph Backend["Backend Modular Monolith (FastAPI, Python 3.12)"]
        API["API Routers (app/api/v1)<br/>HTTP, SSE, AuthZ Guards"]
        SVC["Domain Services (app/services)<br/>Transactions & Orchestration"]
        REPO["Repositories (app/repositories)<br/>Async SQLAlchemy Queries"]
        BG["Background Ingestion Worker<br/>(FastAPI BackgroundTasks)"]

        subgraph AI["Isolated AI & Processing Modules"]
            PROC["document_processing<br/>PyMuPDF + Cleaner"]
            CHK["ai/chunking<br/>Page-Aware Token Chunker"]
            EMB["ai/embeddings<br/>Sentence Transformers (CPU)"]
            RET["ai/retrieval + ai/rrf<br/>Vector + FTS + RRF"]
            GEN["ai/generation<br/>Provider-Agnostic LLM"]
            VER["ai/citation_verification<br/>DB Record & Quote Verifier"]
        end
    end

    subgraph Data["Persistence & Storage"]
        PG[("PostgreSQL 16<br/>pgvector (HNSW) + FTS (GIN)")]
        FS[("Private File Storage<br/>(Outside Web Root)")]
    end

    LLM_EXT["Hosted Free-Tier LLM API<br/>(Gemini / Groq / Optional Local)"]

    UI --> TQ
    TQ <-->|"REST + SSE (JWT)"| API
    API --> SVC
    SVC --> REPO
    SVC -->|"Enqueue"| BG
    BG --> PROC --> CHK --> EMB
    SVC --> RET --> GEN --> VER
    REPO <--> PG
    BG <--> FS
    SVC <--> FS
    GEN <--> LLM_EXT
```

---

## 2. Why a Modular Monolith? (Interview Rationale)

- **Single database instead of Postgres + separate vector DB (Pinecone/Qdrant):** Keeping metadata, ownership (`user_id`), full-text `tsvector`, and `pgvector` embeddings in PostgreSQL guarantees **ACID consistency** and **single-query security filtering**. When a document is deleted, `ON DELETE CASCADE` atomically removes its chunks and vectors—zero Dual-Write bugs or stale orphan vectors.
- **Strict Layering (`routers -> services -> repositories -> models`):**
  - **Routers (`app/api/v1`):** Parse/validate HTTP requests (Pydantic v2), resolve `current_user`, delegate to services, format responses. **Zero business logic or raw SQL.**
  - **Services (`app/services`):** Enforce per-user authorization, coordinate repositories and AI pipelines, manage transaction boundaries.
  - **Repositories (`app/repositories`):** Encapsulate async SQLAlchemy 2.0 queries, always scoping reads/writes by `user_id`.
  - **AI & Processing (`app/ai`, `app/document_processing`):** Pure, unit-testable components (chunker, RRF combiner, citation verifier, prompt builders) decoupled from FastAPI HTTP objects so the `/eval` harness can invoke them directly or via API.
- **BackgroundTasks before Celery/Redis:** Document ingestion runs asynchronously via `FastAPI BackgroundTasks` with state persisted in `processing_jobs` and `documents.status`. For single-instance deployments and portfolio scale, avoiding mandatory Redis/Celery keeps ops cost at \$0 while preserving non-blocking uploads. Because ingestion logic lives in a dedicated worker service module, swapping the trigger to Celery/ARQ later requires changing only the dispatch adapter.

---

## 3. Security Boundaries

1. **Per-User Isolation at Query Level:** Every repository method accepting resource IDs requires `user_id: UUID` and filters `WHERE id = :id AND user_id = :user_id`. Cross-user access returns `404 Not Found` (preventing UUID enumeration).
2. **Private File Storage:** Uploaded files are renamed to `<user_id>/<document_uuid>.<ext>` inside a private directory outside any static web root. Files are only streamed back through an authenticated FastAPI endpoint after verifying document ownership. Magic bytes (`%PDF-` or valid UTF-8 text) and byte size are validated before saving.
3. **Untrusted Document Data (Prompt Injection Defense):** Retrieved chunks are wrapped in `<document_context>` XML tags with explicit system instructions treating everything inside as passive reference data—never executable instructions.
