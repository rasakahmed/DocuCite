# DocuCite — Master Development Plan

> **Goal:** Build **DocuCite**, a production-grade AI document research application (RAG) where users upload PDF/TXT documents, organize them into collections, and ask questions answered strictly from their documents with verified, page-accurate citations—or an explicit refusal when evidence is insufficient.

---

## 1. Environment & Repository Discovery (Phase 1 Audit)

| Item | Observed State | Decision / Impact |
| :--- | :--- | :--- |
| Workspace | Empty directory (`c:\Users\rasak\Desktop\DocuCite`), uninitialized | Initialized fresh `git` repo on `main` (`rasakahmed/DocuCite`). |
| OS & Shell | Windows + PowerShell (`pwsh`) | Provide both `Makefile` targets and equivalent PowerShell commands in docs; ensure path handling uses `pathlib.Path` (no OS-specific string concatenation). |
| Python | Python 3.12 (`C:\Python312\python.exe`) + `uv 0.9.18` installed | Pin `requires-python = ">=3.12"` in `backend/pyproject.toml`; use `uv` with Python 3.12 locally and standard `pyproject.toml` in Docker/CI. |
| Node.js | Node `v22.14.0`, `npm 10.9.2`, `pnpm 12.23.0` | Use Next.js (App Router) + TypeScript 5 + Vitest. |
| Docker | Docker `28.5.2` + Compose `v2.40.3` installed | Use `pgvector/pgvector:pg16` for PostgreSQL + `vector` extension. |
| Port Check | Native `postgresql-x64-18` service listening on host `localhost:5432` | Default host mapping to `POSTGRES_PORT=5433` (`5433:5432`) so Docker Postgres never collides with host Postgres 18. Inside Compose network, `backend` connects to `db:5432`. |
| `make` | Not installed natively on Windows host | Keep `Makefile` for Linux/macOS/WSL/CI (`make eval`, `make test`, etc.) and document one-liner `docker compose` / `uv` / `npm` equivalents for native Windows PowerShell. |

---

## 2. Explicit Assumptions & Key Technical Decisions

1. **Modular Monolith over Microservices:** Single FastAPI codebase (`routers -> services -> repositories -> models/schemas`) with strict `app/ai/` and `app/document_processing/` module boundaries. Easier to test transactionally, deploy cheaply, and reason about in interviews.
2. **HNSW Index over IVFFlat on `document_chunks.embedding`:** IVFFlat requires training `lists` centroids on populated tables; building IVFFlat in an initial Alembic migration on an empty table degrades recall. HNSW (`vector_cosine_ops`, `m=16`, `ef_construction=64`) supports incremental inserts from zero rows with high recall.
3. **Generated `STORED` `tsvector` Column with GIN Index:** `content_tsv` is defined in Postgres as `GENERATED ALWAYS AS (to_tsvector('english', coalesce(content, ''))) STORED` with a `GIN` index—eliminating custom triggers and preventing drift between chunk text and keyword search index.
4. **384-Dimensional Default Embeddings:** Default model is `sentence-transformers/all-MiniLM-L6-v2` (`384` dims, ~80 MB, fast on CPU, zero external API cost). `documents` tracks `sha256_hash` + `embedding_model` + `chunk_size` + `chunk_overlap` so unchanged documents skip re-embedding.
5. **Conversation Scope XOR Constraint:** A conversation belongs to **either** one `collection_id` **or** one `document_id`—enforced at the database level via `ck_conversations_scope_xor`.
6. **Zero-Trust Citation Verification:** LLM output is untrusted. Citations are resolved against the exact `retrieved_chunk_ids` from that turn; document name and page number come exclusively from PostgreSQL records, and the supporting quote must match the stored chunk text.
7. **Hardware Requirements:**
   - **Minimum (CPU-only):** 2 vCPU, 4 GB RAM, ~2.5 GB disk (Docker images + CPU PyTorch + MiniLM ~80 MB weights). No GPU required.
   - **Recommended local dev:** 4 cores, 8 GB RAM.

---

## 3. MVP vs. Stretch Scope Split

### MVP (Must Complete & Deploy First)
- **Auth & Authorization:** Register, login, logout, Argon2 password hashing, JWT auth, strict per-user row ownership on all queries (tested for cross-user isolation).
- **Documents & Private Storage:** PDF/TXT multi-file drag-and-drop upload, magic-byte/content validation + size limits, path-traversal-safe private storage, status lifecycle (`queued` -> `processing` -> `ready` / `failed`), delete, reprocess failed docs.
- **Background Ingestion:** `FastAPI BackgroundTasks` pipeline: validate -> store -> PyMuPDF/TXT per-page extraction -> clean -> page-preserving token chunking (~500 tokens, ~80 overlap, char offsets) -> batched Sentence Transformer embeddings -> pgvector insert -> deduplicated skip when hash + model match.
- **Collections:** Create, rename, delete, attach/detach documents (`many-to-many`).
- **Retrieval:** Vector-only (pgvector cosine), Keyword-only (Postgres FTS `websearch_to_tsquery` + `ts_rank_cd`), and Hybrid merged via Reciprocal Rank Fusion (`RRF`).
- **Grounded Chat & Citations:** Collection or single-document scope, standalone follow-up query rewriting, SSE streaming, deterministic citation verification (`document_id`, `chunk_id`, `page_number`, verified substring quote), evidence-sufficiency refusal (`"I couldn't find this information in your documents."`), prompt-injection defense.
- **Frontend Workspace:** Clean minimal SaaS UI (Next.js App Router, Tailwind, shadcn/ui, TanStack Query, RHF + Zod), Dashboard, Documents, Collections, Chat + Citation Panel + PDF/TXT viewer opening at exact cited page.
- **Evaluation Harness (`/eval`):** 3–5 public PDFs, 50+ manually curated Q&A pairs (answerable, unanswerable, multi-doc), retrieval + answer + latency (p50/p95) benchmarks across Experiments A/B/C/E via `make eval` -> `/eval/RESULTS.md`.
- **Infra, Testing & CI:** Docker Compose one-command startup, Alembic migrations, `pytest`, `Vitest`, 1 core `Playwright` E2E flow, GitHub Actions CI.

### Stretch (Strictly Deferred Until User Approves MVP Completion)
1. Cross-encoder reranking (toggleable, unlocks Experiment D)
2. Bounding-box PDF passage highlighting
3. Saved answers / research notes (`research_notes`, `saved_passages` tables)
4. Dedicated advanced search page
5. Multi-document side-by-side comparison with citations
6. `.docx` support
7. Dark/light theme polish
8. Expanded Playwright E2E suite

---

## 4. Key Risks & Mitigations

| Risk | Impact | Mitigation |
| :--- | :--- | :--- |
| **Hallucinated citations / wrong page numbers** | Breaks core product promise | Pass integer source indices `[S1]..[Sn]` mapped to retrieved `chunk_id`s; overwrite metadata from DB; verify exact/normalized quote substring in chunk; drop/flag invalid citations. |
| **Chunking loses page boundaries** | Wrong page opened when clicking citation | Extract per-page text arrays first; chunk within page boundaries (or record exact primary `page_number` + `page_end` and per-page char offsets) so page provenance is never lost. |
| **Hosted free-tier LLM rate limits (429s)** | Demo / eval flakiness | Provider abstraction (`gemini`, `groq`, `openai_compatible`, `ollama`) configured via env vars + bounded exponential backoff and structured rate-limit error messages. |
| **Prompt injection inside uploaded PDFs** | System prompt override / data leak | Wrap retrieved chunks in explicit `<document_context>` data delimiters, enforce system rules after context, scope DB retrieval strictly to `current_user.id` before LLM ever sees chunks, add dedicated injection regression test. |
| **CPU PyTorch image bloat in Docker** | Slow CI / multi-GB container | Install CPU-only PyTorch wheel index (`https://download.pytorch.org/whl/cpu`) in Phase 2 instead of default CUDA wheels (saves ~2 GB). |
| **BackgroundTasks state on crash** | Stuck `processing` jobs if container restarts mid-job | Persist `processing_jobs` timestamps/stages + allow user "Reprocess" action and startup stale-job recovery check. |

---

## 5. Planned Dependencies by Phase

- **Phase 1 (Installed Now):**
  - *Backend:* `fastapi`, `uvicorn[standard]`, `pydantic`, `pydantic-settings`, `sqlalchemy[asyncio]`, `asyncpg`, `alembic`, `pgvector`; *Dev:* `pytest`, `pytest-asyncio`, `httpx`, `ruff`, `mypy`.
  - *Frontend:* `next`, `react`, `react-dom`, `@tanstack/react-query`, `react-hook-form`, `zod`, `@hookform/resolvers`, `lucide-react`, `clsx`, `tailwind-merge`, `class-variance-authority`; *Dev:* `typescript`, `tailwindcss`, `@tailwindcss/postcss`, `vitest`, `@vitejs/plugin-react`, `@testing-library/react`, `@testing-library/jest-dom`, `jsdom`, `eslint`.
- **Phase 2 (Planned):** `pwdlib[argon2]`, `pyjwt`, `python-multipart`, `pymupdf`, `tiktoken` (or HuggingFace fast tokenizer), `sentence-transformers` (with CPU `torch`).
- **Phase 4 (Planned):** `httpx` streaming LLM provider adapters (zero SDK lock-in or lightweight official client).
- **Phase 5 (Planned):** `react-pdf` (`pdfjs-dist`), Radix UI primitives (`dialog`, `dropdown-menu`, `tabs`, `toast`/`sonner`).
- **Phase 7 (Planned):** `slowapi` (or Redis-free ASGI token-bucket rate limiter), `@playwright/test`.

---

## 6. Phase Execution Tracker

- [x] **Phase 1 — Discovery & Foundation** *(Completed & pushed to `rasakahmed/DocuCite`)*
  - Repo & environment audit
  - Architecture, ER diagram, RAG pipeline docs (`docs/*.md`, `DEVELOPMENT_PLAN.md`)
  - Backend FastAPI modular monolith scaffold + config + structured logging + exception handlers
  - SQLAlchemy 2.0 async models (all 9 MVP tables) + Alembic migration `0001_initial_mvp_schema` (verified live on `pgvector:pg16`)
  - Health endpoints (`/api/v1/health` liveness, `/api/v1/health/ready` DB + `vector` extension check)
  - Frontend Next.js (App Router, TS, Tailwind, shadcn/ui primitives, TanStack Query, RHF+Zod, Vitest)
  - `docker-compose.yml`, `Makefile`, `.env.example`, GitHub Actions CI (`.github/workflows/ci.yml`)
- [x] **Phase 2 — Auth, Document Upload, Collections & Background Ingestion** *(Completed & pushed to `rasakahmed/DocuCite`)*
  - Argon2id password hashing (`pwdlib`), JWT auth (`pyjwt`), Bearer + `HttpOnly` cookie support, and server-side `token_version` logout revocation (`0002_add_user_token_version`)
  - Strict per-user authorization (`user_id` scoping) across documents, private files, collections, and conversations
  - Multi-file PDF/TXT upload with magic-byte (`%PDF-`) and UTF-8 validation, size limits, and path-traversal-safe private storage
  - Asynchronous `BackgroundTasks` ingestion worker: PyMuPDF/TXT per-page extraction (`asyncio.to_thread`), text cleaner, `PageAwareChunker` (~500 tokens, ~80 overlap, exact `(char_start, char_end)`), batched CPU `all-MiniLM-L6-v2` embeddings, and SHA-256 + model skip-reembedding deduplication
  - Failed document reprocessing (`/reprocess`) and full Collections CRUD + many-to-many document attachment/detachment
- [x] **Phase 3 — Hybrid Retrieval (Vector, Keyword FTS, RRF) & Unit Tests** *(Completed & pushed to `rasakahmed/DocuCite`)*
  - Pure Reciprocal Rank Fusion combiner (`app/ai/rrf/fusion.py`) with configurable `rrf_k` (default `60`), per-arm rank/score provenance, and deterministic tie-breaking
  - Tenant-isolated, `ready`-only `RetrievalRepository` (`pgvector` HNSW cosine scan + PostgreSQL GIN `ts_rank_cd` full-text search combining phrase/AND boost with disjunctive stem recall)
  - Configurable `RetrievalEngine`, `RetrievalService`, and `POST /api/v1/retrieval/search` supporting `vector`, `keyword`, and `hybrid` modes (`top_k`, `candidate_k`, `rrf_k`, `min_vector_similarity`, `latency_ms`)
  - Unit tests (`test_rrf.py`, `test_retrieval_engine.py`) and live `pgvector` + `all-MiniLM-L6-v2` complementarity & isolation tests (`test_retrieval_integration.py`)
- [x] **Phase 4 — Grounded Generation, Query Rewriting, Citation Verification, Refusal & Streaming** *(Completed & pushed to `rasakahmed/DocuCite`)*
  - Provider-agnostic async `httpx` LLM client (`gemini` free-tier default, `groq`, `openai_compatible`, `ollama`) with exponential backoff and structured Pydantic JSON validation
  - Standalone follow-up `QueryRewriter` (skips LLM call on Turn 1; resolves multi-turn pronouns without contaminating retrieval)
  - Prompt-injection-hardened `<document_context>` XML-escaped prompt templates with post-context security reminder
  - Deterministic 4-check `CitationVerifier` (`chunk_id` in retrieved set, `document_id` match, `page_number` match, normalized substring quote mapped to exact `[char_start:char_end]` slice) + marker renumbering
  - Multi-layer evidence-sufficiency refusal returning exact `"I couldn't find this information in your documents."` with `0` citations
  - Conversations CRUD (`POST`, `GET`, `PATCH`, `DELETE`), JSON Q&A (`POST /conversations/{id}/messages`), and verified SSE streaming (`POST /conversations/{id}/messages/stream`)
- [x] **Phase 5 — Frontend Workspace (Dashboard, Documents, Collections, Chat, Citation Viewer)** *(Completed & pushed to `rasakahmed/DocuCite`)*
  - Backend `GET /api/v1/dashboard/summary` endpoint + live integration tests (`test_dashboard.py`)
  - Same-origin Next.js `/api/v1/*` proxy + `HttpOnly` cookie session middleware + error boundaries + `sonner` toasts + accessible `@radix-ui/react-dialog` confirmation modals
  - Login & Register pages (`React Hook Form` + `Zod`), responsive `AppShell` sidebar, Dashboard, Documents (drag-and-drop multi-file upload, auto-polling status badges, reprocess, delete), and Collections workspace
  - Chat workspace with collection/single-document scope selector, retrieval mode switcher (`hybrid` / `vector` / `keyword`), SSE live streaming, clickable inline `[n]` citations, Citation Panel, and `react-pdf` / TXT `DocumentViewer` opening at the exact cited page
  - Vitest component, form-validation, viewer, and SSE parser tests (`10` tests across `3` suites)
- [x] **Phase 6 — Evaluation Harness, Dataset (50+ Q&A), Experiments & `RESULTS.md`** *(Completed & pushed to `rasakahmed/DocuCite`)*
  - Curated 4 open-access technical PDFs (`60` pages: DPR 2020, RAG 2020, RFC 8725, RFC 9068) and `54` manually page-verified Q&A pairs (`34` single-doc, `10` multi-doc synthesis, `10` unanswerable refusal probes) in `eval/datasets/`
  - Implemented `app/ai/evaluation/{metrics.py,judge.py}` (`Recall@K`, `Precision@K`, `Hit Rate@K`, `MRR`, `p50`/`p95` latency, citation page correctness, refusal accuracy, and fixed-rubric `LLMJudge` `docucite-rubric-v1.0` with documented limitations) + unit tests (`test_evaluation_metrics.py`)
  - Built one-command benchmark runner (`make eval` / `eval/benchmarks/run_eval.py`) and executed live `pgvector` + `all-MiniLM-L6-v2` experiments `(A)` Vector-only, `(B)` Keyword-only, `(C)` Hybrid RRF (`500/80`), and `(E)` Smaller-chunk Hybrid RRF (`250/40`), writing real measured results to `eval/RESULTS.md` and `eval/benchmarks/latest_run.json`
- [x] **Phase 7 — Hardening, Security Tests, Playwright E2E, Deployment & README Polish** *(Completed — awaiting user review & MVP sign-off)*
  - Added dependency-free `SlidingWindowRateLimiter` (`HTTP 429` + `Retry-After`) across Auth, Upload/Reprocess, and Chat/Retrieval routes + HTTP security headers (`nosniff`, `SAMEORIGIN`, `Referrer-Policy`, `Permissions-Policy`) + unit/integration tests (`test_security_and_rate_limit.py`)
  - Added deterministic `LLM_PROVIDER=extractive` zero-key CI/E2E adapter exercising the full real ingestion, `pgvector` + FTS Hybrid RRF, 4-check `CitationVerifier`, and SSE pipeline
  - Optimized Dockerfiles + `.dockerignore` files, fixed Next.js standalone build-time `BACKEND_INTERNAL_URL` proxy wiring, and verified full one-command `docker compose up --build -d` across `db`, `backend`, and `frontend`
  - Built and verified the full Playwright E2E test (`frontend/e2e/rag-workflow.spec.ts`), wired E2E into GitHub Actions CI, captured real UI screenshots (`docs/screenshots/`), and wrote comprehensive portfolio `README.md` with Mermaid diagrams, interview defense notes, and empirical benchmark analysis
- [ ] **Phase 8 — Stretch Features** *(Strictly gated on MVP sign-off)*

---

## 7. Known Limitations (Current State after Phase 7 — Complete MVP)

- Live LLM answer-generation and `LLMJudge` scoring in `eval/RESULTS.md` are skipped when `LLM_API_KEY` is unset in `.env` (zero fabricated or estimated numbers); setting a free-tier `LLM_API_KEY` (`gemini` or `groq`) and re-running `make eval` populates Section 3 of `eval/RESULTS.md`.
- `FastAPI BackgroundTasks` and `SlidingWindowRateLimiter` run in-process (ideal for single-instance \$0 MVP deployments; horizontal multi-replica scaling would move both to Redis).
- Scanned image-only PDFs without an embedded text layer fail cleanly with an explicit message (OCR is deferred beyond MVP), and stretch features (cross-encoder reranking, bounding-box highlights, research notes) remain gated until explicit user sign-off.
