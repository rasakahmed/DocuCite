# DocuCite

**DocuCite** is a full-stack AI document research application (Retrieval-Augmented Generation) where users upload PDF and plain-text documents, organize them into independent collections, and ask questions answered **exclusively** from their documents—with deterministic, database-verified citations to the exact document, page number, and verbatim source excerpt.

When uploaded documents lack sufficient evidence to answer a question, DocuCite deterministically refuses with zero fabricated citations:
> `"I couldn't find this information in your documents."`

---

## Table of Contents
1. [Problem Statement & Core Guarantees](#1-problem-statement--core-guarantees)
2. [Key Features](#2-key-features)
3. [Workspace Screenshots](#3-workspace-screenshots)
4. [Tech Stack & Hardware Requirements](#4-tech-stack--hardware-requirements)
5. [Architecture, RAG Pipeline & Database ER Diagrams](#5-architecture-rag-pipeline--database-er-diagrams)
6. [How Core Algorithms Work (Interview Notes)](#6-how-core-algorithms-work-interview-notes)
7. [Evaluation Methodology & Real Benchmark Results](#7-evaluation-methodology--real-benchmark-results)
8. [Key Engineering Decisions & Trade-Offs](#8-key-engineering-decisions--trade-offs)
9. [Quick Start (Docker Compose & Local Dev)](#9-quick-start-docker-compose--local-dev)
10. [Environment Variables Reference](#10-environment-variables-reference)
11. [Testing & Continuous Integration](#11-testing--continuous-integration)
12. [Current Limitations & Future Improvements](#12-current-limitations--future-improvements)

---

## 1. Problem Statement & Core Guarantees

Standard LLM chat interfaces struggle on dense research papers, technical specifications, and policy manuals in three ways:
1. **Unverifiable claims:** Models blend parametric pretraining memory with uploaded text, making it impossible to audit whether a claim actually came from the user's corpus.
2. **Hallucinated citations & broken page numbers:** Naive RAG pipelines concatenate PDF pages before chunking (losing page boundaries) and trust LLM-generated document IDs, page numbers, or paraphrased quotes.
3. **Confident guessing when evidence is absent:** Similarity search returns top-`k` chunks even for completely unrelated questions, tempting the generator to speculate.

**DocuCite solves this with end-to-end retrieval and verification engineering:**
- **Page-preserving ingestion:** Every chunk preserves its 1-based `page_number` and exact `(char_start, char_end)` slice on that page.
- **Hybrid retrieval (`pgvector` + Postgres FTS + RRF):** Combines dense semantic vectors with lexical stem/phrase search in a single ACID PostgreSQL database.
- **Zero-trust 4-check citation verification:** Every citation emitted by the LLM is resolved against PostgreSQL records retrieved in that turn (`chunk_id` membership, `document_id` + tenant match, `page_number` match, and verbatim normalized substring match). Invalid citations are rejected before reaching the UI.
- **Two-stage refusal gate:** Combines a pre-LLM retrieval signal floor with structured evidence-sufficiency checking so unanswerable questions deterministically return `"I couldn't find this information in your documents."` with `0` citations.

---

## 2. Key Features

- **Authentication & Per-User Data Isolation:** Argon2id password hashing (`pwdlib`), JWT access tokens (`HttpOnly` cookie + `Bearer` header), O(1) server-side logout revocation (`users.token_version`), and strict `WHERE user_id = :current_user_id` scoping across every repository query.
- **Secure Document Upload & Lifecycle:** Drag-and-drop multi-file `.pdf` and `.txt` upload, magic-byte (`%PDF-`) and UTF-8 content validation, configurable size limits, path-traversal-safe private storage outside any public web root, live status polling (`queued` -> `processing` -> `ready` / `failed`), failed-job reprocessing, and cascading deletion.
- **Non-Blocking Background Ingestion:** Asynchronous `FastAPI BackgroundTasks` worker running off-thread `PyMuPDF` page extraction, text normalization, sliding-window token chunking, batched CPU `all-MiniLM-L6-v2` embeddings, and SHA-256 + model + chunk-spec deduplication to skip redundant re-embedding.
- **Collections Knowledge Bases:** Create, rename, and delete independent collections; attach or detach documents (`many-to-many`) without duplicating underlying files or embeddings.
- **Grounded Multi-Turn Chat & SSE Streaming:** Ask questions over a collection or single document, switch live between `Hybrid (RRF)`, `Vector (pgvector)`, and `Keyword (FTS)`, rewrite multi-turn follow-up pronouns into standalone retrieval queries, stream tokens and verified citations over Server-Sent Events (SSE), and rename/delete persisted conversations.
- **Interactive Citation Panel & Exact-Page PDF/TXT Viewer:** Clicking any inline `[n]` citation opens the right-hand verification drawer displaying the verified quote alongside `react-pdf` (`PDF.js`) opened directly at the cited page number.
- **Security Hardening:** XML-escaped `<document_context>` prompt-injection defense (verified by dedicated injection tests), in-memory sliding-window rate limiting (`HTTP 429` + `Retry-After`), uniform sanitized JSON error envelopes, and HTTP security headers (`nosniff`, `SAMEORIGIN`, `Referrer-Policy`).
- **Reproducible Evaluation Harness (`/eval`):** 4 open-access technical PDFs (`60` pages) and `54` manually page-verified Q&A pairs (`make eval` -> [eval/RESULTS.md](./eval/RESULTS.md)).

---

## 3. Workspace Screenshots

### Grounded Notebook Studio, Inline `[n]` Citations & Exact-Page PDF Viewer (Light Mode)
![Chat Workspace and Verified Citation PDF Viewer](./docs/screenshots/03-chat-citation-viewer.png)

### Grounded Notebook Studio & Citation Inspector (Dark Mode)
![Dark Mode Chat Studio](./docs/screenshots/04-chat-studio-dark.png)

### Workspace Overview Dashboard
![Workspace Dashboard](./docs/screenshots/01-dashboard-overview.png)

### Sources Library & Background Ingestion Status
![Documents Library](./docs/screenshots/02-documents-library.png)

---

## 4. Tech Stack & Hardware Requirements

| Layer | Technologies |
| :--- | :--- |
| **Frontend** | Next.js 15.5 (App Router), React 19, TypeScript (`strict`), Tailwind CSS, `shadcn/ui` + Radix UI Dialog, TanStack Query v5, React Hook Form + Zod, `react-pdf` (`pdfjs-dist`), `sonner` |
| **Backend** | Python 3.12, FastAPI, Pydantic v2 (`pydantic-settings`), SQLAlchemy 2.0 (async `asyncpg`), Alembic, `pwdlib[argon2]`, `pyjwt`, `httpx` |
| **Database & Search** | PostgreSQL 16 + `pgvector` (`HNSW` cosine index) + PostgreSQL Full-Text Search (generated `STORED` `tsvector` + `GIN` index) |
| **AI / RAG** | `PyMuPDF` (`pymupdf`), `sentence-transformers` (`all-MiniLM-L6-v2`, 384d CPU), Reciprocal Rank Fusion (`RRF`), provider-agnostic LLM adapter (`gemini` free-tier default, `groq`, `openai_compatible`, `ollama`, plus `extractive` for zero-key CI/E2E) |
| **Infra & Testing** | Docker, Docker Compose, GitHub Actions CI, `pytest` (54 tests), `Vitest` (10 tests), `Playwright` E2E |

### Hardware Needs (Free-First & CPU-Friendly)
- **GPU required:** None (`torch` CPU wheel index + 80 MB `all-MiniLM-L6-v2` runs fast on laptop/CI CPUs).
- **Minimum:** 2 vCPU, 4 GB RAM, ~2.5 GB free disk space.
- **Recommended local dev:** 4 CPU cores, 8 GB RAM.
- **Mandatory paid services:** \$0 (uses local Docker Postgres + CPU embeddings + free-tier Google AI Studio Gemini or Groq API key).

---

## 5. Architecture, RAG Pipeline & Database ER Diagrams

### A. Modular Monolith Architecture
Strict layered architecture (`routers -> services -> repositories -> models`) with isolated `app/ai/*` and `app/document_processing/*` packages:

```mermaid
flowchart LR
    subgraph Client["Frontend (Next.js 15 App Router + TypeScript)"]
        UI["Workspace UI<br/>(Dashboard, Docs, Collections, Chat)"]
        TQ["TanStack Query + SSE Client"]
        PDF["react-pdf / TXT Page Viewer"]
    end

    subgraph Backend["Backend Modular Monolith (FastAPI, Python 3.12)"]
        RL["Security Headers +<br/>Sliding-Window Rate Limiter"]
        API["API Routers (app/api/v1)<br/>Pydantic Schemas & Auth Dependencies"]
        SVC["Services (app/services)<br/>AuthZ, Transactions & Orchestration"]
        REPO["Repositories (app/repositories)<br/>Tenant-Scoped Async SQLAlchemy"]
        BG["Background Worker<br/>(FastAPI BackgroundTasks)"]

        subgraph AI["AI & Document Processing (app/ai, app/document_processing)"]
            PROC["Validator + PyMuPDF Extractor + Cleaner"]
            CHK["PageAwareChunker (~500 tok, ~80 overlap)"]
            EMB["SentenceTransformerEmbedder (CPU 384d)"]
            RET["Hybrid Retrieval Engine + RRF (k=60)"]
            GEN["QueryRewriter + GroundedGenerator"]
            VER["4-Check CitationVerifier"]
        end
    end

    subgraph Data["Persistence & Private Storage"]
        PG[("PostgreSQL 16<br/>pgvector (HNSW) + FTS (GIN)")]
        FS[("Private Upload Storage<br/>(Outside Web Root)")]
    end

    LLM["Hosted Free-Tier LLM API<br/>(Gemini / Groq / Ollama)"]

    UI --> TQ
    UI --> PDF
    TQ <-->|"Same-Origin /api/v1 (JSON + SSE)"| RL
    RL --> API --> SVC --> REPO
    SVC -->|"Enqueue"| BG
    BG --> PROC --> CHK --> EMB
    SVC --> RET --> GEN --> VER
    REPO <--> PG
    BG <--> FS
    SVC <--> FS
    GEN <--> LLM
```

### B. End-to-End Ingestion & Grounded RAG Pipeline

```mermaid
flowchart TD
    subgraph Ingestion["1. Non-Blocking Ingestion Pipeline"]
        UP["Upload PDF / TXT"] --> VAL["Validate Magic Bytes (%PDF- / UTF-8), Size & SHA-256"]
        VAL --> DEDUP{"Same SHA-256 + Model +<br/>Chunk Spec Already Ready?"}
        DEDUP -->|"Yes"| SKIP["Copy Existing Chunks/Vectors -> Ready"]
        DEDUP -->|"No"| EXT["Extract Text Per Page (1-Indexed)"]
        EXT --> CHK["Page-Aware Sliding Token Chunker<br/>(Keep page_number + char_start/char_end)"]
        CHK --> EMB["Batched CPU Embedding (all-MiniLM-L6-v2)"]
        EMB --> STORE["Insert into document_chunks<br/>(HNSW vector + STORED tsvector GIN)"]
    end

    subgraph Query["2. Hybrid Retrieval, Sufficiency Gate & Citation Verification"]
        Q["User Question + History"] --> RW["Standalone Follow-up Query Rewriter"]
        RW --> VEC["pgvector Cosine Top-N<br/>(user_id + ready scoped)"]
        RW --> FTS["Postgres FTS GIN Top-N<br/>(Phrase Boost + Stem Recall)"]
        VEC --> RRF["Reciprocal Rank Fusion (k=60)"]
        FTS --> RRF
        RRF --> GATE{"Retrieval Floor &<br/>LLM Sufficiency Gate"}
        GATE -->|"Insufficient Evidence"| REF["Exact Refusal:<br/>'I couldn't find this information in your documents.'"]
        GATE -->|"Sufficient Context"| GEN["Grounded Generation<br/>(XML-Escaped <document_context>)"]
        GEN --> VER["4-Check DB Citation Verifier<br/>1. Chunk in Retrieved Set<br/>2. Doc & Tenant Match<br/>3. Exact Page Match<br/>4. Verbatim Normalized Substring"]
        VER --> STREAM["SSE Stream + Persisted Citations"]
    end
```

### C. PostgreSQL + `pgvector` Entity-Relationship Diagram (9 MVP Tables)

All schema changes are managed exclusively via Alembic migrations (`0001_initial_mvp_schema`, `0002_add_user_token_version`).

```mermaid
erDiagram
    users ||--o{ documents : "owns"
    users ||--o{ collections : "owns"
    users ||--o{ conversations : "owns"
    users ||--o{ processing_jobs : "initiates"
    users ||--o{ document_chunks : "owns"

    documents ||--o{ document_chunks : "contains"
    documents ||--o{ processing_jobs : "tracked by"
    documents ||--o{ collection_documents : "attached via"
    documents ||--o{ conversations : "scoped to (XOR)"
    documents ||--o{ message_citations : "cited as"

    collections ||--o{ collection_documents : "groups"
    collections ||--o{ conversations : "scoped to (XOR)"

    conversations ||--o{ messages : "contains"
    messages ||--o{ message_citations : "emits"
    document_chunks ||--o{ message_citations : "backs"

    users {
        uuid id PK
        varchar email UK
        varchar full_name
        varchar password_hash
        int token_version
        timestamptz created_at
    }
    documents {
        uuid id PK
        uuid user_id FK
        varchar original_filename
        varchar storage_path UK
        varchar sha256_hash
        int page_count
        varchar status
        varchar embedding_model
        int chunk_size
        int chunk_overlap
    }
    document_chunks {
        uuid id PK
        uuid document_id FK
        uuid user_id FK
        int chunk_index
        int page_number
        int char_start
        int char_end
        int token_count
        text content
        tsvector content_tsv
        vector_384 embedding
    }
    collections {
        uuid id PK
        uuid user_id FK
        varchar name
        text description
    }
    collection_documents {
        uuid collection_id PK,FK
        uuid document_id PK,FK
        timestamptz added_at
    }
    processing_jobs {
        uuid id PK
        uuid document_id FK
        uuid user_id FK
        varchar status
        varchar stage
        int chunks_created
    }
    conversations {
        uuid id PK
        uuid user_id FK
        varchar title
        uuid collection_id FK
        uuid document_id FK
    }
    messages {
        uuid id PK
        uuid conversation_id FK
        varchar role
        text content
        boolean is_refusal
        varchar rewritten_query
    }
    message_citations {
        uuid id PK
        uuid message_id FK
        uuid document_id FK
        uuid chunk_id FK
        int citation_index
        int page_number
        text supporting_quote
    }
```

**Key Relational & Index Invariants:**
- **Scope XOR Constraint (`ck_conversations_scope_xor`):** Enforces at the PostgreSQL level that every conversation scopes to *either* `collection_id` *or* `document_id` (never both, never neither).
- **Atomic Cascading Deletes (`ON DELETE CASCADE`):** Deleting a document atomically purges its `document_chunks`, `processing_jobs`, `collection_documents` links, and citations—eliminating stale orphan vectors that plague dual-database setups.
- **Search Indexes:** `ix_document_chunks_embedding_hnsw` (`HNSW` with `vector_cosine_ops`, `m=16`, `ef_construction=64`) + `ix_document_chunks_content_tsv_gin` (`GIN` on `GENERATED ALWAYS AS (to_tsvector('english', coalesce(content, ''))) STORED`).

---

## 6. How Core Algorithms Work (Interview Notes)

### 1. Page-Preserving Sliding Token Chunking (`backend/app/ai/chunking/chunker.py`)
- **Why naive chunkers break citations:** Concatenating an entire PDF into one string before splitting loses page boundaries, producing off-by-one or missing page numbers.
- **How `PageAwareChunker` works:** `PyMuPDF` extracts an ordered list of 1-indexed `ExtractedPage` objects. `PageAwareChunker` slides a configurable window (`500` tokens default, `80` token overlap) strictly within each page, snapping backward to natural paragraph or sentence boundaries (`\n\n`, `. `, `\n`) in the trailing 25% of the window so claims aren't cut mid-sentence. Every chunk stores exact `(char_start, char_end)` offsets verified to slice back `page_text[char_start:char_end] == chunk.content`.

### 2. Hybrid Retrieval & Reciprocal Rank Fusion (`backend/app/ai/rrf/fusion.py`)
- **Why combine vector and keyword search:** Dense embeddings capture semantic paraphrases (*"token expiration lifetime"* <-> `exp` claim), while PostgreSQL FTS captures exact protocol identifiers, section numbers, and CVE codes (`CVE-2015-9235`, `application/at+jwt`).
- **Why RRF instead of weighted score averaging:** Cosine similarity (`[-1, 1]`) and PostgreSQL `ts_rank_cd` (`[0, +inf)`) live on incompatible, query-dependent scales. Reciprocal Rank Fusion merges **rank positions** without score calibration:
  $$\text{RRF}(d) = \sum_{r \in \{\text{vector}, \text{keyword}\}} \frac{1}{k + \text{rank}_r(d)}, \quad k = 60$$
  With $k = 60$, a consensus chunk ranked `#3` by *both* arms (`1/63 + 1/63 = 0.0317`) outranks a noisy outlier ranked `#1` by only *one* arm (`1/61 = 0.0164`).

### 3. Zero-Trust Citation Verification (`backend/app/ai/citation_verification/verifier.py`)
- **Never trusting LLM metadata:** Even at `temperature = 0.0`, LLMs can hallucinate UUIDs, swap page numbers across chunks, or paraphrase quotes.
- **Four deterministic checks against PostgreSQL:**
  1. `chunk_id` parses as a valid UUID and is present in `retrieved_chunk_ids` for this turn.
  2. `document_id` matches `stored_chunk.document_id` and `stored_chunk.user_id == current_user.id`.
  3. `page_number` equals `stored_chunk.page_number` (authoritative `document_name` is copied from DB).
  4. After typography and PDF soft-newline normalization (maintaining a character index map back to raw text), `supporting_quote` is verified as a true substring of `stored_chunk.content` and sliced to exact `(char_start, char_end)`.
- Any citation failing any check is stripped, surviving `[n]` inline markers are renumbered sequentially (`[1]..[m]`), and if all citations fail on an answerable claim, the turn falls back to the deterministic refusal message.

---

## 7. Evaluation Methodology & Real Benchmark Results

Full details, per-question breakdowns, and reproducible scripts live in [`/eval`](./eval/README.md) and [`eval/RESULTS.md`](./eval/RESULTS.md).

- **Corpus (`eval/datasets/pdfs/` — 4 Open-Access Technical PDFs, 60 Total Pages):**
  1. *Dense Passage Retrieval for Open-Domain Question Answering* (Karpukhin et al., EMNLP 2020, 13p)
  2. *Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks* (Lewis et al., NeurIPS 2020, 19p)
  3. *IETF RFC 8725: JSON Web Token Best Current Practices* (BCP 225, 13p)
  4. *IETF RFC 9068: JSON Web Token Profile for OAuth 2.0 Access Tokens* (15p)
- **Dataset (`eval/datasets/qa_dataset.jsonl`):** **54 manually reviewed, page-verified Q&A pairs** (`34` single-document, `10` multi-document synthesis across 2 PDFs, `10` unanswerable refusal probes).

### Live Measured Retrieval & Chunk-Size Results (`K = 6`, `candidate_k = 20`, `rrf_k = 60`)

| Exp | Configuration | Chunk / Overlap | Indexed Chunks (Cold CPU Time) | Recall@6 | Precision@6 | Hit Rate@6 | MRR@6 | Recall@3 | Single-Doc Recall@6 | Multi-Doc Recall@6 | Latency `p50` / `p95` |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **A** | Vector-Only (`pgvector` Cosine) | `500 / 80` | `120` (`4.39 s`) | `0.636` | `0.163` | `0.705` | `0.505` | `0.591` | `0.647` | `0.600` | `15.2 ms` / `17.4 ms` |
| **B** | Keyword-Only (`Postgres FTS`) | `500 / 80` | `120` (`4.39 s`) | `0.761` | `0.186` | `0.818` | `0.510` | `0.591` | `0.794` | `0.650` | `8.7 ms` / `16.2 ms` |
| **C** | Hybrid RRF (`Vector + FTS`) | `500 / 80` | `120` (`4.39 s`) | `0.705` | `0.178` | `0.727` | `0.608` | `0.648` | `0.735` | `0.600` | `29.5 ms` / `36.6 ms` |
| **E** | Hybrid RRF (Smaller Chunks) | `250 / 40` | `220` (`6.89 s`) | **`0.830`** | **`0.284`** | **`0.886`** | **`0.709`** | **`0.716`** | **`0.882`** | **`0.650`** | `30.5 ms` / `44.1 ms` |

### Key Empirical Findings
1. **Hybrid RRF Lifts Top-Rank Precision (`MRR@6` `+20%`):** At `500/80`, neither Vector-only (`MRR@6 = 0.505`) nor Keyword-only (`MRR@6 = 0.510`) ranks the right page #1 consistently across both ML papers and IETF RFCs. Hybrid RRF (`C`) lifts `MRR@6` to **`0.608`** and `Recall@3` from `0.591` to **`0.648`** by promoting consensus chunks.
2. **Encoder Sequence-Window Discovery (`250/40` vs. `500/80`):** Reducing chunk size from `500/80` to `250/40` (`E`) boosted `Recall@6` from `0.705` -> **`0.830`**, `Hit Rate@6` from `0.727` -> **`0.886`**, and `MRR@6` from `0.608` -> **`0.709`**. Why? `all-MiniLM-L6-v2` has a **256-wordpiece max sequence length**—`500`-token chunks truncate tail tokens during dense vector encoding (leaving only FTS to index the second half of each chunk), whereas `250`-token chunks fit completely inside MiniLM's attention window, trading `1.83x` more stored vectors (`220` vs. `120`) and `+57%` cold CPU ingestion time for substantially higher recall.
3. **LLM Generation & Judge Evaluation:** `run_eval.py` includes `LLMJudge` (`docucite-rubric-v1.0`, discrete `0.0 / 0.5 / 1.0` anchors at `temperature=0.0` with documented self-preference and discretization limitations). When `LLM_API_KEY` is unset in `.env`, the runner executes live retrieval experiments (`A`, `B`, `C`, `E`) and skips LLM generation rather than fabricating or estimating scores; setting a free-tier `LLM_API_KEY` (`gemini` or `groq`) and running `make eval` populates Section 3 of `eval/RESULTS.md`.

---

## 8. Key Engineering Decisions & Trade-Offs

| Decision | Chosen Approach | Alternative Considered | Why This Trade-Off Wins for DocuCite |
| :--- | :--- | :--- | :--- |
| **Vector + Lexical Store** | Single PostgreSQL 16 (`pgvector` HNSW + `STORED tsvector` GIN) | Postgres + external Qdrant/Pinecone | Eliminates dual-write drift, keeps `user_id` AuthZ filtering inside one SQL query, and gives free `ON DELETE CASCADE` vector cleanup. |
| **Vector Index Type** | `HNSW` (`m=16`, `ef_construction=64`) | `IVFFlat` | `IVFFlat` requires k-means centroid training on populated tables (terrible recall when created in an initial migration on 0 rows); `HNSW` indexes incrementally from row 1 with high recall. |
| **Background Jobs** | `FastAPI BackgroundTasks` + `processing_jobs` table + `asyncio.to_thread` | Redis + Celery | Zero extra container/memory overhead for MVP while keeping HTTP uploads non-blocking (`<50 ms` enqueue) and tracking job stages/errors in PostgreSQL. |
| **Frontend API Routing** | Next.js `/api/v1/*` reverse-proxy rewrite + `HttpOnly` SameSite=Lax JWT cookie | Exposing JWT in `localStorage` + cross-origin CORS | Protects session tokens from XSS and allows Next.js Edge Middleware to guard `/dashboard`, `/documents`, `/collections`, and `/chat` before render. |

---

## 9. Quick Start (Docker Compose & Local Dev)

### Option A: One-Command Docker Compose Run (Recommended)

1. **Create `.env` from template:**
   ```bash
   cp .env.example .env
   ```
   *(Windows PowerShell: `Copy-Item .env.example .env`)*
   Add your free-tier `LLM_API_KEY` (Google AI Studio Gemini or Groq) in `.env` (or set `LLM_PROVIDER=extractive` to test the full UI and citation verification pipeline offline with zero API keys).

2. **Build and launch all services (`db`, `backend`, `frontend`):**
   ```bash
   docker compose up --build -d
   ```
   - **Web Workspace:** http://localhost:3000
   - **Backend OpenAPI Docs:** http://localhost:8000/docs
   - **Readiness Probe:** http://localhost:8000/api/v1/health/ready

   > **Host Port Note:** Docker PostgreSQL maps to host port **`5433`** (`POSTGRES_PORT=5433`) by default so it never collides with an existing local PostgreSQL instance on `5432`.

### Option B: Hybrid Local Development (Docker DB + Native Backend/Frontend)

1. **Start PostgreSQL 16 + `pgvector`:**
   ```bash
   docker compose up -d db
   ```
2. **Backend (Python 3.12 + `uv`):**
   ```bash
   cd backend
   uv venv --python 3.12 .venv
   uv pip install --extra-index-url https://download.pytorch.org/whl/cpu -e ".[dev]"
   ./.venv/Scripts/alembic upgrade head      # macOS/Linux: .venv/bin/alembic upgrade head
   ./.venv/Scripts/uvicorn app.main:app --reload --port 8000
   ```
3. **Frontend (Node.js 22+):**
   ```bash
   cd frontend
   npm install
   npm run dev
   ```

---

## 10. Environment Variables Reference

All configuration lives in [`.env.example`](./.env.example); zero secrets are hardcoded.

| Variable | Default | Description |
| :--- | :--- | :--- |
| `APP_ENV` | `development` | `development` \| `test` \| `production` (enforces non-default `JWT_SECRET_KEY` and `Secure` cookies in `production`). |
| `DATABASE_URL` | `postgresql+asyncpg://...@localhost:5433/docucite` | Async SQLAlchemy PostgreSQL + `pgvector` URL (`@db:5432` inside Docker Compose). |
| `JWT_SECRET_KEY` | *(override in `.env`)* | HMAC-SHA256 signing secret (>= 16 chars; >= 32 random bytes recommended). |
| `STORAGE_DIR` | `./storage/uploads` | Private server-side directory for uploaded PDFs/TXTs. |
| `MAX_UPLOAD_SIZE_MB` | `25` | Per-file upload cap enforced at stream read time (`413` if exceeded). |
| `CHUNK_SIZE_TOKENS` / `CHUNK_OVERLAP_TOKENS` | `500` / `80` | Sliding-window chunk size and overlap (`overlap < size` validated at startup). |
| `EMBEDDING_MODEL_NAME` | `sentence-transformers/all-MiniLM-L6-v2` | Local CPU Sentence Transformers model (`384` dims). |
| `RETRIEVAL_DEFAULT_MODE` | `hybrid` | Default retrieval strategy (`vector` \| `keyword` \| `hybrid`). |
| `RETRIEVAL_TOP_K` / `RETRIEVAL_CANDIDATE_K` / `RRF_K` | `6` / `20` / `60` | Final chunk cutoff, per-arm candidate pool size, and RRF smoothing constant. |
| `RATE_LIMIT_ENABLED` | `true` | Enables sliding-window rate limits (`RATE_LIMIT_AUTH_PER_MINUTE=20`, `UPLOAD=30`, `CHAT=30`). |
| `LLM_PROVIDER` | `gemini` | `gemini` \| `openai` \| `groq` \| `openai_compatible` \| `ollama` \| `extractive`. |
| `LLM_MODEL` | `gemini-2.5-flash` | Target model identifier for generation and query rewriting. |
| `LLM_API_KEY` | *(empty)* | API key for hosted LLM provider (never committed to Git). |

---

## 11. Testing & Continuous Integration

GitHub Actions ([`.github/workflows/ci.yml`](./.github/workflows/ci.yml)) runs linting, strict type-checking, reversible Alembic migrations, unit/integration tests, production Next.js builds, and full-stack Playwright E2E on every push and pull request.

```bash
# 1. Backend lint, strict mypy (97 files), and pytest (54 unit + live pgvector integration tests)
cd backend
ruff check . ../eval/benchmarks/run_eval.py
mypy app tests ../eval/benchmarks/run_eval.py
pytest -v

# 2. Frontend ESLint, TypeScript, Vitest (10 component/form/SSE tests), and production build
cd frontend
npm run lint
npm run typecheck
npm run test
npm run build

# 3. Full-stack Playwright E2E (register -> collection -> upload PDFs -> wait Ready -> cited Q&A -> PDF page 4 viewer -> revisit conversation)
npm run test:e2e

# 4. Run full evaluation benchmark suite -> writes eval/RESULTS.md
make eval   # Windows PowerShell: .\backend\.venv\Scripts\python.exe eval/benchmarks/run_eval.py
```

---

## 12. Current Limitations & Future Improvements

- **Single-process background worker & rate limiter:** `FastAPI BackgroundTasks` and `SlidingWindowRateLimiter` run in-process. Scaling horizontally across multiple backend replicas would warrant moving ingestion jobs and rate-limit counters to Redis + ARQ/Celery.
- **Text-layer PDFs only (no OCR):** Scanned image-only PDFs without an embedded text layer fail cleanly with a clear user-facing diagnostic (`"No extractable text found..."`) rather than silently indexing blank pages. Adding Tesseract/PaddleOCR fallback is a natural extension.
- **Page-level PDF viewer vs. bounding-box highlights:** Clicking a citation opens `react-pdf` to the exact verified page and displays the verbatim quote callout above the canvas; sub-page coordinate bounding-box highlighting and cross-encoder reranking (Experiment `D`) are planned post-MVP stretch enhancements.
- **Live Cloud Demo:** Currently verified locally via full Docker Compose (`db` + `backend` + `frontend`); a public demo URL will be added here once deployed to cloud hosting.

---

## Detailed Design Documentation
- [Master Development Plan & Phase Tracker](./DEVELOPMENT_PLAN.md)
- [System Architecture & Security Boundaries](./docs/architecture.md)
- [Database Schema, Indexes & Cascade Rules](./docs/database-schema.md)
- [RAG Pipeline, RRF & Citation Verification Deep Dive](./docs/rag-pipeline.md)
- [REST & SSE API Reference (v1)](./docs/api-documentation.md)
- [Evaluation Dataset & Benchmark Guide](./eval/README.md) · [Latest Empirical Results](./eval/RESULTS.md)
