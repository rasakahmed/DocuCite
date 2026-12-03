# RAG Pipeline & Core Algorithms

This document details DocuCite's end-to-end Retrieval-Augmented Generation pipeline and provides clear, interview-ready explanations of the three core engineering mechanisms: **Page-Preserving Chunking**, **Reciprocal Rank Fusion (RRF)**, and **Zero-Trust Citation Verification**.

---

## 1. End-to-End RAG Pipeline Diagram

```mermaid
flowchart TD
    subgraph Ingestion["1. Asynchronous Ingestion Pipeline"]
        UP["Upload PDF / TXT"] --> VAL["Validate Magic Bytes, Size & SHA-256"]
        VAL --> DEDUP{"Unchanged Hash +<br/>Embedding Model?"}
        DEDUP -->|"Yes"| READY["Keep Existing Vectors -> Mark Ready"]
        DEDUP -->|"No"| EXT["Extract Text Per Page<br/>(PyMuPDF / UTF-8 Reader)"]
        EXT --> CLN["Clean Whitespace & Control Chars<br/>(Preserve Page & Char Offsets)"]
        CLN --> CHK["Page-Aware Sliding Token Chunker<br/>(~500 tokens, ~80 overlap)"]
        CHK --> EMB["Batch CPU Embedding<br/>(all-MiniLM-L6-v2, 384d)"]
        EMB --> IDX["Store in PostgreSQL<br/>(pgvector HNSW + Generated tsvector GIN)"]
        IDX --> READY
    end

    subgraph Querying["2. Online Query, Hybrid Retrieval & Grounded Generation"]
        Q["User Question + History"] --> RW["Standalone Query Rewriter<br/>(For Multi-Turn Follow-ups)"]
        RW --> VEC["Vector Search (pgvector Cosine)<br/>Top-N Candidates (AuthZ Scoped)"]
        RW --> KW["Keyword Search (Postgres FTS GIN)<br/>Top-N Candidates (AuthZ Scoped)"]
        VEC --> RRF["Reciprocal Rank Fusion (RRF, k=60)<br/>Merge & Rank Top-K Chunks"]
        KW --> RRF
        RRF --> SUFF{"Evidence Sufficiency<br/>Gate"}
        SUFF -->|"Insufficient Evidence"| REF["Deterministic Refusal:<br/>'I couldn't find this information<br/>in your documents.' (0 Citations)"]
        SUFF -->|"Sufficient Context"| GEN["Grounded LLM Generation<br/>(<document_context> Delimiters)"]
        GEN --> VER["Deterministic Citation Verifier<br/>1. Chunk in Retrieved Set?<br/>2. Doc Ownership & Page Match DB?<br/>3. Quote Substring in Chunk?"]
        VER --> ANS["Streamed Answer + Verified Openable Citations"]
    end
```

---

## 2. Plain-Language "How It Works" Notes (Interview Prep)

### A. Page-Preserving Token Chunking (~500 tokens, ~80 overlap)
- **The Problem:** Naive RAG tutorials concatenate all PDF pages into one giant string before splitting. Once concatenated, chunks lose track of which page a sentence came from, causing broken or off-by-one page citations.
- **How DocuCite Does It:**
  1. PyMuPDF extracts an ordered list of `PageText(page_number, raw_text)` objects (`1`-indexed).
  2. Each page is cleaned while preserving character positions, then tokenized within its page boundary using a sliding window of `chunk_size = 500` tokens and `chunk_overlap = 80` tokens, preferring natural paragraph/sentence breaks (`\n\n`, `. `, `\n`) near the boundary so sentences aren't sliced mid-word.
  3. Every emitted chunk records `(document_id, chunk_index, page_number, char_start, char_end, token_count, content)`.
  4. **Why 500 tokens with 80 overlap?** 500 tokens (~350–380 English words) is large enough to hold a complete claim + surrounding qualifiers, yet focused enough that a single 384-d MiniLM vector accurately represents its semantics without topic dilution. The 80-token (~16%) overlap ensures facts sitting right on a split boundary stay intact in at least one chunk.

### B. Hybrid Search & Reciprocal Rank Fusion (RRF)
- **The Problem:**
  - **Vector search** excels at semantic similarity (*"revenue decline"* matches *"drop in quarterly sales"*), but struggles with exact identifiers, error codes, legal clauses (`Section 4.2(b)`), or rare proper nouns.
  - **Keyword search (BM25 / Postgres `ts_rank_cd`)** excels at exact lexical matches, but misses paraphrases.
  - **Why you can't just add their raw scores:** Cosine similarity lives in `[-1, 1]` while `ts_rank_cd` is an unbounded positive float with a completely different distribution—linearly combining raw scores requires brittle per-dataset calibration.
- **How RRF Works:**
  Instead of combining raw scores, RRF combines **rank positions** (`1, 2, 3, ...`) from each retriever using:
  $$\text{RRF}(d) = \sum_{r \in \{\text{vector}, \text{keyword}\}} \frac{1}{k + \text{rank}_r(d)}$$
  where $k = 60$ is a smoothing constant (standard from Cormack et al., 2009) and $\text{rank}_r(d)$ is the 1-based rank of chunk $d$ in retriever $r$ (if $d$ is absent from retriever $r$'s candidate list, that term contributes $0$).
  - **Why $k = 60$?** Without $k$, rank #1 (`1.0`) dominates rank #2 (`0.5`) too aggressively, letting a single noisy rank-1 match override a chunk ranked #3 by *both* semantic and keyword search. With $k = 60$, a chunk ranked highly in **both** lists (`1/63 + 1/63 = 0.0317`) beats a chunk ranked #1 in only **one** list (`1/61 = 0.0164`). It requires zero score normalization or training data.

### C. Deterministic Citation Verification (Never Trusting the LLM)
- **The Problem:** Even at `temperature = 0`, LLMs occasionally invent UUIDs, confuse page numbers between two chunks, or paraphrase a quote that isn't verbatim in the text.
- **How DocuCite Verifies Every Citation (`app/ai/citation_verification/verifier.py`):**
  1. **XML-Delimited Source Blocks:** Retrieved chunks are passed in `<document_context>` as `<source index="1" chunk_id="..." document_id="..." document_name="..." page_number="...">...</source>` with `<`, `>`, and `&` escaped so untrusted document text can never break out of `<document_context>`.
  2. **Four-Check Database Resolution:** Every untrusted `(chunk_id, document_id, page_number, supporting_quote)` emitted by the model is checked against the authoritative `StoredChunkRecord`s retrieved for that turn:
     - **Check 1 (Retrieved-Set Membership):** `chunk_id` must parse as a valid UUID and belong to `retrieved_chunk_ids` for this turn (blocks forged/memorized IDs).
     - **Check 2 (Document & Tenant Match):** `document_id` must match `stored_chunk.document_id` and `stored_chunk.user_id == current_user.id`.
     - **Check 3 (Exact Page Match):** `page_number` must equal `stored_chunk.page_number` (blocks off-by-one or cross-chunk page hallucinations), and `document_name` is populated exclusively from PostgreSQL.
     - **Check 4 (Quote Substring & Exact Offset Mapping):** After typography/whitespace normalization (collapsing PDF line wraps while maintaining an index map back to raw characters), `supporting_quote` must appear inside `stored_chunk.content`; the verifier slices the **exact raw substring** `content[char_start:char_end]`. Failed citations are stripped, surviving `[n]` inline markers are renumbered sequentially (`1..m`), and if zero verified citations survive, the answer deterministically falls back to `"I couldn't find this information in your documents."` with `0` citations.

### D. Evidence-Sufficiency Refusal
- Relying on a magic cosine similarity cutoff (e.g., `cosine > 0.45`) fails in practice because embedding similarity measures *topical relatedness*, not *answerability* (a chunk asking *"What was Q4 churn?"* has high cosine similarity to the user's question *"What was Q4 churn?"* even if the chunk never states the number).
- DocuCite uses a two-layer gate:
  1. **Empty / Near-Zero Retrieval Gate:** If zero chunks exist in the collection or retrieval returns empty results, immediately return `"I couldn't find this information in your documents."` without calling the LLM.
  2. **Structured Sufficiency Check:** The generation contract requires an explicit boolean `has_sufficient_evidence` assessment + grounded quotes before formulating an answer; if `has_sufficient_evidence == false` or all citations fail deterministic verification, the API returns the exact refusal string `"I couldn't find this information in your documents."` with an empty `citations: []` array.
