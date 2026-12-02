# DocuCite Evaluation Harness (`/eval`)

This directory houses the reproducible evaluation suite scheduled for implementation in **Phase 6**.

## Planned Structure
- `datasets/` — 3–5 public-domain/open-access PDFs and `qa_dataset.jsonl` containing 50+ manually curated Q&A items (single-doc answerable, multi-doc synthesis, and unanswerable refusal tests) with ground-truth `(document, page_number)` annotations.
- `benchmarks/` — Automated runners computing:
  - **Retrieval metrics:** `Recall@K`, `Precision@K`, `Hit Rate@K`, `MRR`
  - **Answer & Citation metrics:** Correctness, Faithfulness (documented LLM-as-judge rubric), Citation Precision, Citation Page Accuracy, Refusal Accuracy
  - **Latency metrics:** Retrieval, generation, and end-to-end `p50` / `p95`
  - **Required Experiments:** `(A)` Vector-only, `(B)` Keyword-only, `(C)` Hybrid RRF, `(E)` Two chunk sizes (`250` vs `500` tokens), plus `(D)` Hybrid + Rerank if stretch is approved.
- `RESULTS.md` — Generated strictly from real benchmark runs via `make eval` (never hand-edited or estimated).
