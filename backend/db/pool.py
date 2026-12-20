"""Neon Postgres access (psycopg 3). No-op mode when DATABASE_URL is unset."""
from __future__ import annotations

import logging
import threading
from contextlib import contextmanager
from pathlib import Path

from ..config import get_settings

log = logging.getLogger("nova.db")

MIGRATIONS = Path(__file__).parent / "migrations"
_schema_ready = False
_schema_lock = threading.Lock()


def _ensure_schema(conn) -> None:
    """Apply migrations/*.sql once per process on the first connection. Every statement is idempotent
    (CREATE ... IF NOT EXISTS), so a fresh Neon database needs no manual migrate step."""
    global _schema_ready
    if _schema_ready:
        return
    with _schema_lock:
        if _schema_ready:
            return
        for path in sorted(MIGRATIONS.glob("*.sql")):
            conn.execute(path.read_text(encoding="utf-8"))
        _schema_ready = True
        log.info("database schema ready")


def enabled() -> bool:
    return bool(get_settings().database_url)


@contextmanager
def connect():
    """Open a connection per request (pooled Neon URL); retry once on a dropped idle connection."""
    import psycopg
    from psycopg.rows import dict_row

    url = get_settings().database_url
    try:
        conn = psycopg.connect(url, row_factory=dict_row, autocommit=True, connect_timeout=10)
    except psycopg.OperationalError:
        conn = psycopg.connect(url, row_factory=dict_row, autocommit=True, connect_timeout=10)
    try:
        _ensure_schema(conn)
        yield conn
    finally:
        conn.close()


def check() -> str:
    """'disabled' without DATABASE_URL, 'ok' when the schema is reachable, else 'error'."""
    if not enabled():
        return "disabled"
    try:
        with connect() as conn:
            conn.execute("SELECT 1 FROM usage_counters LIMIT 1")
        return "ok"
    except Exception:  # noqa: BLE001 - reported as a status, details go to the log
        log.exception("database check failed")
        return "error"
