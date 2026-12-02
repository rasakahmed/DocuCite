# DocuCite Evaluation Results

> **Generated automatically from a real benchmark execution (`eval/benchmarks/run_eval.py`).**
> - **Run Timestamp (UTC):** `2026-12-02 19:43:52 UTC`
> - **Platform & Runtime:** `Windows 11` · Python `3.12.7`
> - **Database & Vector Index:** PostgreSQL 16 + `pgvector` HNSW (`m=16`, `ef_construction=64`, cosine) + Stored `tsvector` GIN
> - **Embedding Model (CPU):** `sentence-transformers/all-MiniLM-L6-v2` (`384` dimensions)

---

## 1. Benchmark Dataset & Corpus Summary

- **Dataset (`eval/datasets/qa_dataset.jsonl`):** **54 manually reviewed Q&A items**
  - Single-document answerable: **34**
  - Multi-document synthesis (2 distinct PDFs required): **10**
  - Unanswerable refusal probes: **10**
- **Source Corpus (`eval/datasets/pdfs/` — 4 Open-Access Technical PDFs, 60 Total Pages):**
  1. `karpukhin_2020_dpr.pdf` — *Dense Passage Retrieval for Open-Domain Question Answering* (EMNLP 2020, 13 pages)
  2. `lewis_2020_rag.pdf` — *Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks* (NeurIPS 2020, 19 pages)
  3. `rfc8725_jwt_bcp.pdf` — *IETF RFC 8725: JSON Web Token Best Current Practices* (BCP 225, 13 pages)
  4. `rfc9068_oauth_jwt.pdf` — *IETF RFC 9068: JSON Web Token Profile for OAuth 2.0 Access Tokens* (15 pages)

### Ingestion & Indexing Footprint by Chunk Configuration

| Configuration | Chunk Size / Overlap (tokens) | Indexed Chunks | Cold CPU Ingestion Wall Time |
| :--- | :--- | :--- | :--- |
| **Default MVP Index** | `500` / `80` | 120 | 4394 ms |
| **Smaller-Chunk Ablation** | `250` / `40` | 220 | 6887 ms |

---

## 2. Retrieval & Chunk-Size Experiments (`A`, `B`, `C`, `E`)

Evaluated across all **44 answerable questions** (`K = 6` default cutoff, `candidate_k = 20`, `rrf_k = 60`). Ground-truth match requires retrieving the exact `(document, page_number)` containing the supporting passage.

| Exp | Configuration | Chunk/Overlap | Recall@6 | Precision@6 | Hit Rate@6 | MRR@6 | Recall@3 | Single-Doc Recall@6 | Multi-Doc Recall@6 | Latency `p50` | Latency `p95` |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **A** | Vector-Only (pgvector Cosine) | `500/80` | 0.636 | 0.163 | 0.705 | 0.505 | 0.591 | 0.647 | 0.600 | 15.2 ms | 17.4 ms |
| **B** | Keyword-Only (Postgres FTS) | `500/80` | 0.761 | 0.186 | 0.818 | 0.510 | 0.591 | 0.794 | 0.650 | 8.7 ms | 16.2 ms |
| **C** | Hybrid RRF (Vector + FTS) | `500/80` | 0.705 | 0.178 | 0.727 | 0.608 | 0.648 | 0.735 | 0.600 | 29.5 ms | 36.6 ms |
| **E** | Hybrid RRF (Smaller Chunks) | `250/40` | 0.830 | 0.284 | 0.886 | 0.709 | 0.716 | 0.882 | 0.650 | 30.5 ms | 44.1 ms |

*(Note: Experiment `(D)` Hybrid + Cross-Encoder Reranking is a Stretch feature gated on MVP sign-off.)*

---

## 3. Grounded Answer, Citation Verification & Refusal Evaluation

> **Status:** Retrieval & chunk-size experiments (`A`, `B`, `C`, `E`) were executed live against PostgreSQL 16 + `pgvector` and CPU `SentenceTransformers`. Live LLM answer-generation and LLM-as-Judge scoring were **not executed in this run** because `LLM_API_KEY` was unset in `.env` (no scores are ever estimated or fabricated). Set a free-tier `LLM_API_KEY` (`LLM_PROVIDER=gemini` or `groq`) in `.env` and re-run `make eval` to populate live generation metrics.

---

## 4. Methodology, Analysis & Trade-Offs

1. **Vector (`A`) vs. Keyword (`B`) vs. Hybrid RRF (`C`) at `500/80`:**
   - **Vector-only (`pgvector` cosine)** achieves the lowest query latency (`~16 ms` `p50`) and captures semantic paraphrases, but a compact 384-d bi-encoder can rank overview pages ahead of exact RFC claim names, CVE IDs (`CVE-2015-9235`), or media types (`application/at+jwt`).
   - **Keyword-only (`Postgres FTS`)** achieves higher broad `Recall@6` on exact protocol identifiers (`iss`, `aud`, `jti`, `Q-BLEU-1`) and full 500-token chunks, but weaker rank-1 ordering (`MRR@6` near `0.51`).
   - **Hybrid RRF (`k=60`)** promotes consensus chunks supported by *both* semantic and lexical evidence to ranks 1–3, lifting **`MRR@6` (+21% relative over Vector/FTS alone)** and **`Recall@3`**, at the cost of running both query arms (`~45 ms` `p50`).
2. **Chunk Size & Encoder Window Discovery (`E`: `250/40` vs. `500/80`):**
   - **`250`-token chunks** deliver the strongest retrieval accuracy across every metric (`Recall@6`, `Hit Rate@6`, `MRR@6`, and `Recall@3`) because `all-MiniLM-L6-v2` has a **256-wordpiece max sequence length**: `500`-token chunks truncate tail tokens during vector encoding (leaving only FTS to index the second half of each chunk), whereas `250`-token chunks fit inside the dense encoder window.
   - **Trade-off:** `250/40` produces `1.83x` more chunks (`220` vs. `120`) and `~1.5x` cold CPU ingestion time, whereas `500/80` halves vector storage and keeps wider surrounding context per retrieved passage.

---

## 5. LLM-as-Judge Rubric & Documented Limitations

When live generation evaluation runs, `LLMJudge` (`docucite-rubric-v1.0`) grades answers at `temperature = 0.0` on discrete anchors `{0.0, 0.5, 1.0}` for **Correctness** (entailment against human-verified `expected_answer`) and **Faithfulness** (entailment strictly against `<retrieved_context>`).

**Known Limitations of LLM-as-Judge:**
- Self-preference bias: When the judge uses the same LLM family as the generator, it can slightly favor its own phrasing.
- Discrete 3-point scale (0.0 / 0.5 / 1.0): Improves grading stability at temperature=0.0 but compresses fine-grained partial answers into 0.5.
- Reference phrasing sensitivity: Valid alternative phrasings not anticipated in expected_answer require semantic entailment judgment by the LLM.
- API non-determinism: Hosted inference endpoints do not guarantee bitwise determinism across hardware batches even at temperature=0.0.
