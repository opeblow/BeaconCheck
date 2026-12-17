"""Small DB-API adapter: SQLite locally and PostgreSQL in production."""

from __future__ import annotations

import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any


class Database:
    def __init__(self, url: str):
        self.url = url
        self.sqlite = url.startswith("sqlite:")
        if self.sqlite:
            self.path = url.removeprefix("sqlite:///")
        elif not url.startswith(("postgresql://", "postgres://")):
            raise ValueError(
                "DATABASE_URL must point to PostgreSQL; SQLite is limited to local development and tests."
            )

    def connect(self):
        if self.sqlite:
            path = Path(self.path)
            if str(path) != ":memory:":
                path.parent.mkdir(parents=True, exist_ok=True)
            connection = sqlite3.connect(self.path, check_same_thread=False)
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON")
            return connection
        try:
            import psycopg
            from psycopg.rows import dict_row
        except ImportError as exc:
            raise RuntimeError("PostgreSQL selected but psycopg is not installed.") from exc
        return psycopg.connect(self.url, row_factory=dict_row)

    @contextmanager
    def transaction(self) -> Iterator[Any]:
        connection = self.connect()
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def initialize(self) -> None:
        migration_dir = Path(__file__).parent / "migrations"
        migrations = sorted(migration_dir.glob("[0-9][0-9][0-9][0-9]_*.sql"))
        if self.sqlite:
            with self.transaction() as connection:
                connection.execute(
                    "CREATE TABLE IF NOT EXISTS schema_migrations (version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL)"
                )
        else:
            with self.transaction() as connection:
                connection.execute(
                    "CREATE TABLE IF NOT EXISTS schema_migrations (version INTEGER PRIMARY KEY, applied_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP)"
                )
        for migration in migrations:
            version = int(migration.name[:4])
            if self.execute("SELECT version FROM schema_migrations WHERE version=?", (version,)):
                continue
            content = migration.read_text(encoding="utf-8")
            if self.sqlite:
                content = (
                    content.replace("JSONB", "TEXT")
                    .replace("UUID", "TEXT")
                    .replace("DEFAULT '{}'::TEXT", "DEFAULT '{}'")
                    .replace("DEFAULT '{}'::jsonb", "DEFAULT '{}'")
                )
            with self.transaction() as connection:
                for statement in content.split(";"):
                    if statement.strip():
                        connection.execute(statement)
                if self.sqlite:
                    connection.execute(
                        "INSERT INTO schema_migrations(version,applied_at) VALUES(?,CURRENT_TIMESTAMP)",
                        (version,),
                    )
                else:
                    connection.execute(
                        "INSERT INTO schema_migrations(version) VALUES(?)", (version,)
                    )

    def execute(self, sql: str, params: tuple = ()) -> list[dict[str, Any]]:
        statement = sql if self.sqlite else sql.replace("?", "%s")
        with self.transaction() as connection:
            cursor = connection.execute(statement, params)
            if cursor.description is None:
                return []
            return [dict(row) for row in cursor.fetchall()]

    def json_value(self, value: Any) -> Any:
        if self.sqlite:
            import json

            return json.dumps(value, allow_nan=False)
        from psycopg.types.json import Json

        return Json(value)


def configured_database_url() -> str:
    url = os.getenv("DATABASE_URL")
    env = os.getenv(
        "BEACONCHECK_ENV", os.getenv("TRAVERSE_ENV", os.getenv("APP_ENV", "production"))
    )
    if url:
        return url
    if env in {"development", "test"}:
        return "sqlite:///api/local.sqlite3"
    raise RuntimeError("DATABASE_URL must be configured for production PostgreSQL.")
