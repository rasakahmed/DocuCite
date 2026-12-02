# Database Schema & Indexing Design

All schema changes are managed strictly via **Alembic migrations** (`backend/migrations`). Tables are never created manually or via `Base.metadata.create_all()` in runtime code.

---

## 1. Entity-Relationship Diagram (MVP)

```mermaid
erDiagram
    users ||--o{ documents : "owns"
    users ||--o{ collections : "owns"
    users ||--o{ conversations : "owns"
    users ||--o{ processing_jobs : "initiates"
    users ||--o{ document_chunks : "owns (denormalized)"

    documents ||--o{ document_chunks : "contains"
    documents ||--o{ processing_jobs : "tracked by"
    documents ||--o{ collection_documents : "linked in"
    documents ||--o{ conversations : "scoped to (optional)"
    documents ||--o{ message_citations : "cited as"

    collections ||--o{ collection_documents : "groups"
    collections ||--o{ conversations : "scoped to (optional)"

    conversations ||--o{ messages : "contains"
    messages ||--o{ message_citations : "cites"
    document_chunks ||--o{ message_citations : "backs"

    users {
        uuid id PK
        varchar email UK
        varchar full_name
        varchar password_hash
        boolean is_active
        timestamptz created_at
        timestamptz updated_at
    }

    documents {
        uuid id PK
        uuid user_id FK
        varchar original_filename
        varchar storage_path UK
        varchar mime_type
        bigint file_size_bytes
        varchar sha256_hash
        int page_count
        varchar status
        text error_message
        varchar embedding_model
        int chunk_size
        int chunk_overlap
        timestamptz ingested_at
        timestamptz created_at
        timestamptz updated_at
    }

    processing_jobs {
        uuid id PK
        uuid document_id FK
        uuid user_id FK
        varchar status
        varchar stage
        int attempt_number
        int chunks_created
        text error_message
        timestamptz started_at
        timestamptz completed_at
        timestamptz created_at
        timestamptz updated_at
    }

    document_chunks {
        uuid id PK
        uuid document_id FK
        uuid user_id FK
        int chunk_index
        int page_number
        int page_end
        int char_start
        int char_end
        int token_count
        text content
        tsvector content_tsv
        vector_384 embedding
        varchar embedding_model
        jsonb metadata_json
        timestamptz created_at
    }

    collections {
        uuid id PK
        uuid user_id FK
        varchar name
        text description
        timestamptz created_at
        timestamptz updated_at
    }

    collection_documents {
        uuid collection_id PK,FK
        uuid document_id PK,FK
        timestamptz added_at
    }

    conversations {
        uuid id PK
        uuid user_id FK
        varchar title
        uuid collection_id FK
        uuid document_id FK
        timestamptz created_at
        timestamptz updated_at
    }

    messages {
        uuid id PK
        uuid conversation_id FK
        varchar role
        text content
        text rewritten_query
        varchar retrieval_mode
        boolean is_refusal
        int latency_ms
        jsonb retrieved_chunk_ids
        timestamptz created_at
    }

    message_citations {
        uuid id PK
        uuid message_id FK
        uuid chunk_id FK
        uuid document_id FK
        int citation_index
        varchar document_name
        int page_number
        text supporting_quote
        int char_start
        int char_end
        varchar verification_status
        timestamptz created_at
    }
```

---

## 2. Key Relationships, Constraints & Cascade Rules

1. **Strict Ownership (`user_id`):**
   - `documents`, `collections`, `conversations`, `processing_jobs`, and `document_chunks` all carry `user_id REFERENCES users(id) ON DELETE CASCADE`.
   - Denormalizing `user_id` onto `document_chunks` allows vector and full-text queries to enforce tenant isolation directly on the `document_chunks` scan alongside collection/document filters.
2. **Idempotent Re-Embedding Check:**
   - `documents` stores `sha256_hash`, `embedding_model`, `chunk_size`, and `chunk_overlap`. When ingestion runs, if ready chunks already exist for the same hash + model + chunk config, re-embedding is skipped.
3. **Many-to-Many Collections (`collection_documents`):**
   - Composite primary key `(collection_id, document_id)` prevents duplicate membership. Deleting a collection (`ON DELETE CASCADE`) detaches the join rows **without** deleting the underlying `documents`. Deleting a document cascades its join rows cleanly.
4. **Conversation Scope Integrity (`ck_conversations_scope_xor`):**
   - `CHECK ((collection_id IS NOT NULL AND document_id IS NULL) OR (collection_id IS NULL AND document_id IS NOT NULL))` guarantees every conversation targets exactly one knowledge scope: either a multi-document collection or a single document.
5. **Verified Citations (`message_citations`):**
   - References both `messages(id)`, `document_chunks(id)`, and `documents(id)` with `ON DELETE CASCADE` and enforces `UNIQUE (message_id, citation_index)`.

---

## 3. Specialized Search Indexes (Interview Deep-Dive)

### A. Vector Search Index: Why HNSW instead of IVFFlat?
- **Index:** `CREATE INDEX ix_document_chunks_embedding_hnsw ON document_chunks USING hnsw (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 64);`
- **Rationale:** `IVFFlat` partitions the vector space via k-means clustering at index creation time. Creating an `IVFFlat` index in an Alembic migration when `document_chunks` has `0` rows results in uninitialized/degenerate centroids and poor recall as documents are uploaded later. `HNSW` builds a multi-layer navigable small-world graph incrementally on every insert, maintaining high recall from 10 chunks to 1,000,000+ chunks with zero manual re-indexing.

### B. Full-Text Search Index: Generated `STORED` `tsvector` + GIN
- **Column:** `content_tsv tsvector GENERATED ALWAYS AS (to_tsvector('english', coalesce(content, ''))) STORED`
- **Index:** `CREATE INDEX ix_document_chunks_content_tsv_gin ON document_chunks USING gin (content_tsv);`
- **Rationale:** Computing `to_tsvector()` on the fly during `SELECT` forces sequential scans; maintaining it via custom PL/pgSQL triggers adds operational fragility. A PostgreSQL `GENERATED ALWAYS ... STORED` column updates atomically on `INSERT`/`UPDATE` and pairs directly with a `GIN` inverted index for sub-millisecond keyword matching on exact terms, acronyms, section numbers, and names that dense embeddings often blur.
