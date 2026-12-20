"""A fresh Neon database gets its schema on the first connection, exactly once per process."""
from __future__ import annotations

from backend.db import pool


class FakeConn:
    def __init__(self) -> None:
        self.sql: list[str] = []

    def execute(self, sql: str, *args):
        self.sql.append(sql)


def test_schema_applied_once_per_process(monkeypatch):
    monkeypatch.setattr(pool, "_schema_ready", False)
    first, second = FakeConn(), FakeConn()
    pool._ensure_schema(first)
    pool._ensure_schema(second)
    files = sorted(pool.MIGRATIONS.glob("*.sql"))
    assert len(first.sql) == len(files) >= 1
    assert all("IF NOT EXISTS" in s or "ON CONFLICT" in s for s in first.sql)
    assert second.sql == []


def test_check_reports_disabled_without_database_url():
    assert pool.check() == "disabled"


def test_demo_dataset_is_seeded_with_the_loader_id():
    from backend.data import loader

    seed = (pool.MIGRATIONS / "002_demo_dataset.sql").read_text(encoding="utf-8")
    assert loader.DEMO_ID in seed
    assert "ON CONFLICT (id) DO NOTHING" in seed
