import time

import duckdb
import pytest

from backend.data import governance
from backend.data.session import DataSession
from backend.errors import NovaError


def test_masked_values_are_redacted(demo_session):
    r = demo_session.query("SELECT review_comment_message FROM reviews WHERE review_comment_message IS NOT NULL LIMIT 5")
    assert r.rows and all(row["review_comment_message"] == "[REDACTED]" for row in r.records())


def test_blocked_column_absent_from_view(demo_session):
    assert "customer_unique_id" not in demo_session.governed_columns("customers")
    with pytest.raises(NovaError):
        demo_session.query("SELECT * FROM customers")


def test_external_access_locked(demo_session):
    for sql in ["SELECT * FROM read_csv('/etc/passwd')", "SELECT * FROM read_parquet('https://example.com/x.parquet')",
                "SET enable_external_access = true"]:
        with pytest.raises(duckdb.Error):
            demo_session.con.execute(sql).fetchall()


def test_raw_schema_unreachable_through_query(demo_session):
    with pytest.raises(NovaError):
        demo_session.query("SELECT customer_unique_id FROM _raw.customers")


def test_timeout_bomb(demo_tables, monkeypatch):
    from backend.config import get_settings
    monkeypatch.setattr(get_settings(), "sql_timeout_s", 1.0)
    s = DataSession(demo_tables, governance.demo_policy())
    t = time.perf_counter()
    with pytest.raises(NovaError) as e:
        s.query("SELECT count(*) FROM range(100000000) a, range(100000000) b")
    assert e.value.code == "SQL_TIMEOUT"
    assert time.perf_counter() - t < 15


def test_row_cap(demo_session):
    r = demo_session.query("SELECT * FROM orders")
    assert len(r.rows) <= 5000
