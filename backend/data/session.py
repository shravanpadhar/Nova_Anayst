"""Governed DuckDB session: one in-memory database per request.

Load order matters: raw tables → cleaning recipe → governed views → disable external access + lock config.
After the lock, SQL can't read files/URLs or change settings; user/agent SQL only ever sees governed views.
"""
from __future__ import annotations

import math
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from datetime import time as dtime
from decimal import Decimal
from typing import Any

import duckdb

from ..config import get_settings
from ..errors import NovaError
from .governance import Policy, governed_view_sql, q
from .sql_guard import GuardResult, guard


def json_safe(v: Any) -> Any:
    if v is None or isinstance(v, (bool, int, str)):
        return v
    if isinstance(v, float):
        return None if (math.isnan(v) or math.isinf(v)) else v
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, (datetime, date, dtime)):
        return v.isoformat()
    if isinstance(v, timedelta):
        return v.total_seconds()
    if isinstance(v, uuid.UUID):
        return str(v)
    if isinstance(v, (bytes, bytearray)):
        return v.hex()
    if isinstance(v, (list, tuple)):
        return [json_safe(x) for x in v]
    if isinstance(v, dict):
        return {str(k): json_safe(x) for k, x in v.items()}
    return str(v)


@dataclass
class QueryResult:
    columns: list[str]
    rows: list[list[Any]]
    row_count: int
    truncated: bool
    ms: int
    sql: str
    policy_hits: list[str] = field(default_factory=list)

    def records(self) -> list[dict]:
        return [dict(zip(self.columns, r, strict=False)) for r in self.rows]

    def to_dict(self, max_rows: int | None = None) -> dict:
        rows = self.rows if max_rows is None else self.rows[:max_rows]
        return {"columns": self.columns, "rows": rows, "row_count": self.row_count, "truncated": self.truncated,
                "ms": self.ms, "sql": self.sql, "policy_hits": self.policy_hits}


class DataSession:
    def __init__(self, tables: list[dict], policy: Policy, recipe: list | None = None, lock: bool = True):
        s = get_settings()
        self.policy = policy
        self.con = duckdb.connect(":memory:", config={"memory_limit": s.duckdb_memory_limit, "threads": 2})
        self.con.execute("CREATE SCHEMA _raw")
        for t in tables:
            self.con.execute(
                f"CREATE TABLE _raw.{q(t['table_name'])} AS SELECT * FROM read_parquet(?)", [t["path"]]
            )
        self.recipe_report: list[dict] = []
        if recipe:
            from .cleaning import apply_recipe

            self.recipe_report = apply_recipe(self.con, recipe)
        self.columns: dict[str, list[str]] = {}
        self.types: dict[str, dict[str, str]] = {}
        for (t,) in self.con.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = '_raw' ORDER BY table_name"
        ).fetchall():
            info = self.con.execute(
                "SELECT column_name, data_type FROM information_schema.columns "
                "WHERE table_schema = '_raw' AND table_name = ? ORDER BY ordinal_position", [t]).fetchall()
            self.columns[t] = [c for c, _ in info]
            self.types[t] = {c: dt for c, dt in info}
        for t, cols in self.columns.items():
            self.con.execute(governed_view_sql(t, cols, policy))
        if lock:
            self.con.execute("SET enable_external_access = false")
            self.con.execute("SET lock_configuration = true")

    # ------------------------------------------------------------------ helpers
    def close(self) -> None:
        try:
            self.con.close()
        except Exception:
            pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def governed_columns(self, table: str) -> list[str]:
        return [c for c in self.columns.get(table, []) if self.policy.action(table, c) != "block"]

    def row_count(self, table: str) -> int:
        return int(self.con.execute(f"SELECT count(*) FROM _raw.{q(table)}").fetchone()[0])

    def check(self, sql: str, max_rows: int | None = None) -> GuardResult:
        p = self.policy
        reasons = {(c.table, c.column): c.reason for c in p.columns}
        return guard(sql, {t: self.governed_columns(t) for t in self.columns}, p.blocked(), p.masked(),
                     max_rows or p.sql.max_rows, reasons)

    # ------------------------------------------------------------------ execution
    def query(self, sql: str, max_rows: int | None = None, timeout_s: float | None = None) -> QueryResult:
        """Guarded query against governed views."""
        max_rows = max_rows or self.policy.sql.max_rows
        g = self.check(sql, max_rows)
        res = self._execute(g.sql, max_rows, timeout_s or self.policy.sql.timeout_s)
        res.policy_hits = g.policy_hits
        return res

    def internal(self, sql: str, params: list | None = None) -> list[tuple]:
        """Trusted internal SQL (profiler, cleaning). Never pass user/LLM text here."""
        return self.con.execute(sql, params or []).fetchall()

    def _execute(self, sql: str, max_rows: int, timeout_s: float) -> QueryResult:
        timer = threading.Timer(timeout_s, self.con.interrupt)
        start = time.perf_counter()
        timer.start()
        try:
            cur = self.con.execute(sql)
            cols = [d[0] for d in cur.description] if cur.description else []
            raw = cur.fetchmany(max_rows + 1)
        except duckdb.InterruptException as e:
            raise NovaError("SQL_TIMEOUT", f"Query took longer than {timeout_s:g} s and was stopped.") from e
        except duckdb.Error as e:
            msg = str(e).split("\n")[0][:300]
            if "interrupt" in msg.lower():
                raise NovaError("SQL_TIMEOUT", f"Query took longer than {timeout_s:g} s and was stopped.") from e
            raise NovaError("SQL_ERROR", msg) from e
        finally:
            timer.cancel()
        ms = int((time.perf_counter() - start) * 1000)
        truncated = len(raw) > max_rows
        rows = [[json_safe(v) for v in r] for r in raw[:max_rows]]
        return QueryResult(columns=cols, rows=rows, row_count=len(rows), truncated=truncated, ms=ms, sql=sql)
