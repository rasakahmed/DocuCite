# DocuCite Evaluation Harness (`/eval`)

Reproducible Retrieval-Augmented Generation benchmark suite evaluating retrieval accuracy, chunking trade-offs, grounded generation, deterministic citation verification, refusal accuracy, and latency percentiles (`p50` / `p95`).

---

## 1. Contents

- `datasets/pdfs/` — 4 real open-access technical PDFs (`60` pages total):
  - `karpukhin_2020_dpr.pdf` (*Dense Passage Retrieval for Open-Domain QA*, EMNLP 2020)
  - `lewis_2020_rag.pdf` (*Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks*, NeurIPS 2020)
  - `rfc8725_jwt_bcp.pdf` (*IETF RFC 8725: JSON Web Token Best Current Practices*)
  - `rfc9068_oauth_jwt.pdf` (*IETF RFC 9068: JWT Profile for OAuth 2.0 Access Tokens*)
- `datasets/qa_dataset.jsonl` — **54 manually reviewed Q&A items** (`34` single-document answerable, `10` multi-document synthesis across 2 PDFs, `10` unanswerable refusal probes), each annotated with `expected_answer` and ground-truth `(document, page)` citations.
- `benchmarks/run_eval.py` — Automated runner executing:
  - **Experiment (A):** Vector-only (`pgvector` cosine, `500/80` chunks)
  - **Experiment (B):** Keyword-only (PostgreSQL GIN `ts_rank_cd`, `500/80` chunks)
  - **Experiment (C):** Hybrid Reciprocal Rank Fusion (`k=60`, `500/80` chunks)
  - **Experiment (E):** Smaller-chunk Hybrid RRF (`250/40` vs. `500/80` chunks)
  - **End-to-End Generation & Fixed-Rubric LLM-as-Judge** (runs automatically whenever `LLM_API_KEY` or `LLM_PROVIDER=ollama` is configured)
- `RESULTS.md` — Generated strictly from real benchmark runs (never hand-edited or estimated).

---

## 2. Running the Benchmark

Ensure PostgreSQL + `pgvector` is running (`docker compose up -d db`) and migrations are applied (`alembic upgrade head`), then from the repository root:

```bash
make eval
```

On Windows PowerShell without GNU `make`:

```powershell
.\backend\.venv\Scripts\python.exe eval/benchmarks/run_eval.py
```

To force retrieval-only evaluation even when an `LLM_API_KEY` is present:

```powershell
.\backend\.venv\Scripts\python.exe eval/benchmarks/run_eval.py --retrieval-only
```
