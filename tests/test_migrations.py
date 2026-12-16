"""Database migration tests; PostgreSQL is exercised when a disposable DSN is supplied."""

from __future__ import annotations

import os
import uuid

import pytest

from api.database import Database


def test_sqlite_schema_migrations_apply_once_and_include_verify_metadata(tmp_path):
    db = Database(f"sqlite:///{tmp_path / 'migration.sqlite'}")
    db.initialize()
    db.initialize()
    versions = db.execute("SELECT version FROM schema_migrations ORDER BY version")
    assert [row["version"] for row in versions] == [1, 2]
    columns = db.execute("PRAGMA table_info(jobs)")
    assert "verification_inputs" in {row["name"] for row in columns}


_DATABASE_URL = os.environ.get("DATABASE_URL", "")
_POSTGRES_AVAILABLE = _DATABASE_URL.startswith(("postgresql://", "postgres://"))


@pytest.mark.skipif(
    not _POSTGRES_AVAILABLE,
    reason=(
        "PostgreSQL migration test skipped: set DATABASE_URL to a disposable PostgreSQL database; "
        "SQLite results do not verify PostgreSQL migrations."
    ),
)
def test_postgres_migrations_apply_idempotently_in_isolated_schema():
    import psycopg
    from psycopg import sql
    from psycopg.conninfo import make_conninfo

    schema = f"traverse_migration_test_{uuid.uuid4().hex}"
    with psycopg.connect(_DATABASE_URL, autocommit=True) as connection:
        connection.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
    scoped_url = make_conninfo(_DATABASE_URL, options=f"-csearch_path={schema}")
    try:
        database = Database(scoped_url)
        database.initialize()
        database.initialize()
        versions = database.execute("SELECT version FROM schema_migrations ORDER BY version")
        assert [row["version"] for row in versions] == [1, 2]
        columns = database.execute(
            "SELECT column_name FROM information_schema.columns WHERE table_schema=? AND table_name=?",
            (schema, "jobs"),
        )
        assert "verification_inputs" in {row["column_name"] for row in columns}
    finally:
        with psycopg.connect(_DATABASE_URL, autocommit=True) as connection:
            connection.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))
