"""One-off migration: copy existing JSON-file data into Postgres.

Usage (DATABASE_URL must be set in .env):
    python migrate_json_to_pg.py

Idempotent — upserts by id, so re-running is safe. Reads from backend/data/*.json.
"""

import json
from pathlib import Path

from app.core.config import settings
from app.core.db import init_db
from app.core.pg_storage import PgRepo

DATA_DIR = Path(__file__).resolve().parent / "data"
COLLECTIONS = ["users", "businesses", "memberships", "accounts"]


def main() -> None:
    if not settings.DATABASE_URL:
        raise SystemExit("DATABASE_URL is not set — nothing to migrate to.")
    init_db()
    for name in COLLECTIONS:
        path = DATA_DIR / f"{name}.json"
        if not path.exists():
            print(f"skip {name}: no file")
            continue
        records = json.loads(path.read_text() or "[]")
        repo = PgRepo(name)
        for rec in records:
            repo.upsert(rec)
        print(f"migrated {len(records):>3} → {name}")
    print("Done.")


if __name__ == "__main__":
    main()
