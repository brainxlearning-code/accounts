"""Postgres connection pool + schema bootstrap.

The app keeps its JSON-repo interface; data lives in a single `records` table with a
JSONB `data` column, keyed by (collection, id). This lets PgRepo mirror JsonRepo
exactly while persisting to Postgres.
"""

from __future__ import annotations

from contextlib import contextmanager

import psycopg2
from psycopg2.pool import SimpleConnectionPool

from app.core.config import settings

_pool: SimpleConnectionPool | None = None


def get_pool() -> SimpleConnectionPool:
    global _pool
    if _pool is None:
        if not settings.DATABASE_URL:
            raise RuntimeError("DATABASE_URL is not set")
        _pool = SimpleConnectionPool(1, 10, dsn=settings.DATABASE_URL)
    return _pool


@contextmanager
def get_cursor(commit: bool = False):
    pool = get_pool()
    conn = pool.getconn()
    try:
        with conn.cursor() as cur:
            yield cur
        if commit:
            conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        pool.putconn(conn)


def init_db() -> None:
    """Create the records table if it doesn't exist. Safe to call repeatedly."""
    with get_cursor(commit=True) as cur:
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS records (
                seq         BIGSERIAL,
                collection  TEXT NOT NULL,
                id          TEXT NOT NULL,
                data        JSONB NOT NULL,
                PRIMARY KEY (collection, id)
            );
            """
        )
        cur.execute(
            "CREATE INDEX IF NOT EXISTS records_collection_seq_idx "
            "ON records (collection, seq);"
        )
