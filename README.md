# DocuCite

**DocuCite** is an AI document research application (Retrieval-Augmented Generation) where users upload PDF and plain-text documents, organize them into independent collections, and ask questions answered **exclusively** from their documents—backed by verified citations to the exact document, page number, and supporting excerpt.

When uploaded documents do not contain enough evidence to answer a question, DocuCite deterministically refuses:
> `"I couldn't find this information in your documents."`

---

## Project Status

- **Current Phase:** Phase 1 (Discovery, Architecture, Database Schema, Scaffold, Docker & CI Foundation) — **Complete**
- **Roadmap & Tracker:** See [DEVELOPMENT_PLAN.md](./DEVELOPMENT_PLAN.md)
- **Detailed Design Docs:**
  - [System Architecture](./docs/architecture.md)
  - [Database Schema & ER Diagram](./docs/database-schema.md)
  - [RAG Pipeline, Chunking, RRF & Citation Verification](./docs/rag-pipeline.md)
  - [API Documentation](./docs/api-documentation.md)
  - [Evaluation Harness Specification](./eval/README.md)

---

## Tech Stack

| Layer | Technologies |
| :--- | :--- |
| **Frontend** | Next.js 15 (App Router), React 19, TypeScript, Tailwind CSS, shadcn/ui, TanStack Query, React Hook Form + Zod, PDF.js / React PDF (Phase 5) |
| **Backend** | Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.0 (async `asyncpg`), Alembic |
| **Database & Search** | PostgreSQL 16 + `pgvector` (HNSW cosine index) + Postgres Full-Text Search (generated `tsvector` + GIN index) |
| **Retrieval & AI** | Hybrid search merged via Reciprocal Rank Fusion (RRF), CPU-friendly Sentence Transformers (`all-MiniLM-L6-v2`), provider-agnostic LLM generation |
| **Infrastructure & QA** | Docker, Docker Compose, GitHub Actions CI, `pytest`, `Vitest`, `Playwright` |

---

## Hardware Requirements

- **CPU-only friendly:** No GPU required.
- **Minimum:** 2 vCPU, 4 GB RAM, ~2.5 GB free disk space.
- **Recommended local dev:** 4 CPU cores, 8 GB RAM.

---

## Quick Start

### 1. Configure Environment
```bash
cp .env.example .env
```
*(On Windows PowerShell: `Copy-Item .env.example .env`)*

> **Port Note:** Docker PostgreSQL maps to host port **`5433`** by default (`POSTGRES_PORT=5433`) so it never conflicts with a local PostgreSQL installation on `5432`.

### 2. Run with Docker Compose (One Command)
```bash
docker compose up --build -d
```
- **Frontend:** http://localhost:3000
- **Backend API Docs:** http://localhost:8000/docs
- **Readiness Probe:** http://localhost:8000/api/v1/health/ready

### 3. Run Locally Without Full Docker Stack (Hybrid Local Dev)

Start only PostgreSQL + `pgvector`:
```bash
docker compose up -d db
```

**Backend (Python 3.12):**
```bash
cd backend
uv venv --python 3.12 .venv
uv pip install -e ".[dev]"
./.venv/Scripts/alembic upgrade head   # Linux/macOS: .venv/bin/alembic upgrade head
./.venv/Scripts/uvicorn app.main:app --reload --port 8000
```

**Frontend (Node.js 22+):**
```bash
cd frontend
npm install
npm run dev
```

---

## Testing, Linting & Type-Checking

**Backend:**
```bash
cd backend
ruff check .
mypy app tests
pytest -v
```

**Frontend:**
```bash
cd frontend
npm run lint
npm run typecheck
npm run test
npm run build
```
