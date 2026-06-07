"""Tiny JSON-file storage layer.

Each `JsonRepo` wraps one JSON file that holds a list of dict records. The interface
(list/get/find/add/update/delete) is intentionally repo-like so call sites don't change
when this is later swapped for a Postgres-backed repo.

Writes are serialized with a per-file lock and done atomically (write temp + os.replace)
so a crash mid-write can't corrupt the file.
"""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Any, Callable, Optional

# data/ lives at backend/data (this file is backend/app/core/storage.py)
DATA_DIR = Path(__file__).resolve().parents[2] / "data"


class JsonRepo:
    def __init__(self, filename: str):
        self.path = DATA_DIR / filename
        self._lock = threading.Lock()
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self._write_all([])

    # --- internal ---
    def _read_all(self) -> list[dict[str, Any]]:
        try:
            with self.path.open("r", encoding="utf-8") as f:
                data = json.load(f)
                return data if isinstance(data, list) else []
        except (FileNotFoundError, json.JSONDecodeError):
            return []

    def _write_all(self, records: list[dict[str, Any]]) -> None:
        tmp = self.path.with_suffix(self.path.suffix + ".tmp")
        with tmp.open("w", encoding="utf-8") as f:
            json.dump(records, f, indent=2, default=str)
        os.replace(tmp, self.path)

    # --- public ---
    def list(self) -> list[dict[str, Any]]:
        with self._lock:
            return self._read_all()

    def get(self, id: str) -> Optional[dict[str, Any]]:
        return self.find(lambda r: r.get("id") == id)

    def find(self, predicate: Callable[[dict[str, Any]], bool]) -> Optional[dict[str, Any]]:
        with self._lock:
            for r in self._read_all():
                if predicate(r):
                    return r
        return None

    def filter(self, predicate: Callable[[dict[str, Any]], bool]) -> list[dict[str, Any]]:
        with self._lock:
            return [r for r in self._read_all() if predicate(r)]

    def add(self, record: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            records = self._read_all()
            records.append(record)
            self._write_all(records)
            return record

    def update(self, id: str, changes: dict[str, Any]) -> Optional[dict[str, Any]]:
        with self._lock:
            records = self._read_all()
            for i, r in enumerate(records):
                if r.get("id") == id:
                    records[i] = {**r, **changes}
                    self._write_all(records)
                    return records[i]
        return None

    def delete(self, id: str) -> bool:
        with self._lock:
            records = self._read_all()
            new = [r for r in records if r.get("id") != id]
            if len(new) == len(records):
                return False
            self._write_all(new)
            return True
