"""Postgres-backed repository with the same interface as JsonRepo.

Each instance maps to one logical collection (users, businesses, …) stored as rows
in the shared `records` table. find/filter accept Python predicates exactly like
JsonRepo — rows are loaded and filtered in Python, keeping call sites unchanged.
"""

from __future__ import annotations

from typing import Any, Callable, Optional

from psycopg2.extras import Json

from app.core.db import get_cursor


class PgRepo:
    def __init__(self, collection: str):
        # Accept "users" or "users.json" — normalize to the bare collection name.
        self.collection = collection[:-5] if collection.endswith(".json") else collection

    # --- reads ---
    def list(self) -> list[dict[str, Any]]:
        with get_cursor() as cur:
            cur.execute(
                "SELECT data FROM records WHERE collection = %s ORDER BY seq",
                (self.collection,),
            )
            return [row[0] for row in cur.fetchall()]

    def get(self, id: str) -> Optional[dict[str, Any]]:
        with get_cursor() as cur:
            cur.execute(
                "SELECT data FROM records WHERE collection = %s AND id = %s",
                (self.collection, id),
            )
            row = cur.fetchone()
            return row[0] if row else None

    def find(self, predicate: Callable[[dict[str, Any]], bool]) -> Optional[dict[str, Any]]:
        for r in self.list():
            if predicate(r):
                return r
        return None

    def filter(self, predicate: Callable[[dict[str, Any]], bool]) -> list[dict[str, Any]]:
        return [r for r in self.list() if predicate(r)]

    # --- writes ---
    def add(self, record: dict[str, Any]) -> dict[str, Any]:
        with get_cursor(commit=True) as cur:
            cur.execute(
                "INSERT INTO records (collection, id, data) VALUES (%s, %s, %s)",
                (self.collection, record["id"], Json(record)),
            )
        return record

    def upsert(self, record: dict[str, Any]) -> dict[str, Any]:
        with get_cursor(commit=True) as cur:
            cur.execute(
                """
                INSERT INTO records (collection, id, data) VALUES (%s, %s, %s)
                ON CONFLICT (collection, id) DO UPDATE SET data = EXCLUDED.data
                """,
                (self.collection, record["id"], Json(record)),
            )
        return record

    def update(self, id: str, changes: dict[str, Any]) -> Optional[dict[str, Any]]:
        current = self.get(id)
        if current is None:
            return None
        merged = {**current, **changes}  # shallow merge — matches JsonRepo semantics
        with get_cursor(commit=True) as cur:
            cur.execute(
                "UPDATE records SET data = %s WHERE collection = %s AND id = %s",
                (Json(merged), self.collection, id),
            )
        return merged

    def delete(self, id: str) -> bool:
        with get_cursor(commit=True) as cur:
            cur.execute(
                "DELETE FROM records WHERE collection = %s AND id = %s",
                (self.collection, id),
            )
            return cur.rowcount > 0
