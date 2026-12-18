"""Run migrations/*.sql in order (idempotent). Usage: python -m backend.db.migrate"""
from __future__ import annotations

import sys
from pathlib import Path

from . import pool

MIGRATIONS = Path(__file__).parent / "migrations"


def run() -> list[str]:
    if not pool.enabled():
        print("DATABASE_URL is not set; nothing to migrate.")
        return []
    applied = []
    with pool.connect() as conn:
        for path in sorted(MIGRATIONS.glob("*.sql")):
            conn.execute(path.read_text(encoding="utf-8"))
            applied.append(path.name)
            print("applied", path.name)
    return applied


if __name__ == "__main__":
    run()
    sys.exit(0)
