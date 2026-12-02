"""Tests verifying Alembic migration SQL compilation for upgrade and downgrade."""

import pytest
from alembic import command
from alembic.config import Config


def test_alembic_offline_upgrade_and_downgrade_sql(
    capsys: pytest.CaptureFixture[str],
) -> None:
    cfg = Config("alembic.ini")
    command.upgrade(cfg, "head", sql=True)
    upgrade_sql = capsys.readouterr().out

    assert "CREATE EXTENSION IF NOT EXISTS vector;" in upgrade_sql
    assert "CREATE TABLE users" in upgrade_sql
    assert "ADD COLUMN token_version INTEGER" in upgrade_sql
    assert "CREATE TABLE documents" in upgrade_sql
    assert "CREATE TABLE document_chunks" in upgrade_sql
    assert "CREATE TABLE collections" in upgrade_sql
    assert "CREATE TABLE collection_documents" in upgrade_sql
    assert "CREATE TABLE conversations" in upgrade_sql
    assert "CREATE TABLE messages" in upgrade_sql
    assert "CREATE TABLE message_citations" in upgrade_sql
    assert "CREATE TABLE processing_jobs" in upgrade_sql
    assert "USING hnsw (embedding vector_cosine_ops)" in upgrade_sql
    assert "USING gin (content_tsv)" in upgrade_sql

    command.downgrade(cfg, "head:base", sql=True)
    downgrade_sql = capsys.readouterr().out

    assert "DROP COLUMN token_version" in downgrade_sql
    assert "DROP TABLE message_citations;" in downgrade_sql
    assert "DROP TABLE document_chunks;" in downgrade_sql
    assert "DROP TABLE users;" in downgrade_sql
