"""Schema metadata tests verifying all 9 MVP tables, indexes, and cascade rules."""

from app.models import Base

EXPECTED_MVP_TABLES = {
    "users",
    "documents",
    "document_chunks",
    "collections",
    "collection_documents",
    "conversations",
    "messages",
    "message_citations",
    "processing_jobs",
}


def test_all_nine_mvp_tables_registered() -> None:
    assert set(Base.metadata.tables.keys()) == EXPECTED_MVP_TABLES


def test_document_chunks_has_hnsw_vector_and_gin_fts_indexes() -> None:
    chunks_table = Base.metadata.tables["document_chunks"]
    indexes_by_name = {str(idx.name): idx for idx in chunks_table.indexes if idx.name is not None}

    assert "ix_document_chunks_embedding_hnsw" in indexes_by_name
    hnsw_idx = indexes_by_name["ix_document_chunks_embedding_hnsw"]
    assert hnsw_idx.dialect_options["postgresql"]["using"] == "hnsw"

    assert "ix_document_chunks_content_tsv_gin" in indexes_by_name
    gin_idx = indexes_by_name["ix_document_chunks_content_tsv_gin"]
    assert gin_idx.dialect_options["postgresql"]["using"] == "gin"


def test_foreign_keys_enforce_cascade_on_delete() -> None:
    for table_name in EXPECTED_MVP_TABLES - {"users"}:
        table = Base.metadata.tables[table_name]
        assert len(table.foreign_keys) > 0
        for fk in table.foreign_keys:
            assert fk.ondelete == "CASCADE", (
                f"{table_name}.{fk.parent.name} missing ON DELETE CASCADE"
            )


def test_conversations_enforces_scope_xor_check_constraint() -> None:
    conversations_table = Base.metadata.tables["conversations"]
    check_names = {
        str(constraint.name)
        for constraint in conversations_table.constraints
        if constraint.name is not None
    }
    assert "ck_conversations_scope_xor" in check_names
