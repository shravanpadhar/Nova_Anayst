"""Neon Postgres access (psycopg 3). No-op mode when DATABASE_URL is unset."""
from __future__ import annotations

import logging
from contextlib import contextmanager

from ..config import get_settings

log = logging.getLogger("nova.db")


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
        yield conn
    finally:
        conn.close()
