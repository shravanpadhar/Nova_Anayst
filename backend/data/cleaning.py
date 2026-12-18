"""Explained cleaning assistant: a fixed vocabulary of ops → DuckDB SQL + equivalent pandas code.

The LLM may only rank/explain candidates generated here; it can never invent ops. Recipes are re-applied
deterministically on every session load (before governed views are built).
"""
from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import BaseModel, Field

from ..errors import NovaError
from .governance import q
from .profiler import is_numeric

Op = Literal["trim", "lower", "upper", "title", "cast", "parse_date", "fill_null", "drop_duplicates",
             "cap_outliers", "drop_column", "rename_column", "filter_rows"]
CAST_TYPES = {"INTEGER", "BIGINT", "DOUBLE", "VARCHAR", "BOOLEAN", "DATE", "TIMESTAMP"}
DATE_FMT = re.compile(r"^(%[dmYyHMSbBjfpz]|[-/ :.T])+$")


class Step(BaseModel):
    id: str = ""
    op: Op
    table: str
    column: str | None = None
    params: dict[str, Any] = Field(default_factory=dict)
    reason: str = ""


def _col_expr(step: Step, table_sql: str) -> str:
    c = q(step.column or "")
    p = step.params
    if step.op == "trim":
        return f"trim({c})"
    if step.op == "lower":
        return f"lower({c})"
    if step.op == "upper":
        return f"upper({c})"
    if step.op == "title":
        return (f"array_to_string(list_transform(string_split(lower({c}), ' '), "
                f"x -> upper(left(x, 1)) || substr(x, 2)), ' ')")
    if step.op == "cast":
        t = str(p.get("type", "")).upper()
        if t not in CAST_TYPES:
            raise NovaError("SQL_ERROR", f"Unsupported cast type {t}.")
        return f"try_cast({c} AS {t})"
    if step.op == "parse_date":
        fmt = p.get("format")
        if fmt:
            if not DATE_FMT.match(fmt):
                raise NovaError("SQL_ERROR", "Invalid date format.")
            return f"try_strptime({c}::VARCHAR, '{fmt}')"
        return f"try_cast({c} AS TIMESTAMP)"
    if step.op == "fill_null":
        how = p.get("strategy", "value")
        if how == "mean":
            return f"coalesce({c}, (SELECT avg({c}) FROM {table_sql}))"
        if how == "median":
            return f"coalesce({c}, (SELECT median({c}) FROM {table_sql}))"
        if how == "mode":
            return f"coalesce({c}, (SELECT mode({c}) FROM {table_sql}))"
        val = p.get("value", "")
        if isinstance(val, (int, float)) and not isinstance(val, bool):
            return f"coalesce({c}, {val})"
        return "coalesce({c}, '{v}')".format(c=c, v=str(val).replace("'", "''"))
    if step.op == "cap_outliers":
        k = float(p.get("iqr_k", 1.5))
        q1 = f"(SELECT quantile_cont({c}, 0.25) FROM {table_sql})"
        q3 = f"(SELECT quantile_cont({c}, 0.75) FROM {table_sql})"
        return f"least(greatest({c}, {q1} - {k} * ({q3} - {q1})), {q3} + {k} * ({q3} - {q1}))"
    raise NovaError("SQL_ERROR", f"Op {step.op} is not a column transform.")


def step_sql(step: Step, columns: list[str], source: str | None = None) -> str:
    """SELECT statement producing the cleaned table from `source` (default _raw.table)."""
    src = source or f"_raw.{q(step.table)}"
    if step.op not in ("drop_duplicates", "filter_rows") and step.column not in columns:
        raise NovaError("SQL_ERROR", f"Unknown column {step.table}.{step.column}.")
    if step.op == "drop_column":
        return f"SELECT * EXCLUDE ({q(step.column)}) FROM {src}"
    if step.op == "rename_column":
        new = re.sub(r"[^0-9a-z_]", "_", str(step.params.get("new_name", "")).lower()).strip("_")
        if not new or new in columns:
            raise NovaError("SQL_ERROR", "Invalid new column name.")
        sel = ", ".join(f"{q(c)} AS {q(new)}" if c == step.column else q(c) for c in columns)
        return f"SELECT {sel} FROM {src}"
    if step.op == "drop_duplicates":
        keys = [k for k in step.params.get("keys") or [] if k in columns]
        if keys:
            return (f"SELECT * FROM {src} QUALIFY row_number() OVER (PARTITION BY "
                    f"{', '.join(q(k) for k in keys)}) = 1")
        return f"SELECT DISTINCT * FROM {src}"
    if step.op == "filter_rows":
        cond = str(step.params.get("condition", ""))
        _validate_condition(cond, step.table, columns)
        return f"SELECT * FROM {src} WHERE {cond}"
    return f"SELECT * REPLACE ({_col_expr(step, src)} AS {q(step.column)}) FROM {src}"


def _validate_condition(cond: str, table: str, columns: list[str]) -> None:
    from .sql_guard import guard

    if not cond.strip():
        raise NovaError("SQL_ERROR", "Empty filter condition.")
    guard(f"SELECT * FROM {q(table)} WHERE {cond}", {table: columns}, max_rows=1)


def pandas_code(step: Step) -> str:
    t, c, p = step.table, step.column, step.params
    df = f"dfs[{t!r}]"
    col = f"{df}[{c!r}]"
    if step.op == "trim":
        return f"{col} = {col}.str.strip()"
    if step.op in ("lower", "upper", "title"):
        return f"{col} = {col}.str.{step.op}()"
    if step.op == "cast":
        t2 = str(p.get("type", "")).upper()
        if t2 in ("INTEGER", "BIGINT"):
            return f"{col} = pd.to_numeric({col}, errors='coerce').astype('Int64')"
        if t2 == "DOUBLE":
            return f"{col} = pd.to_numeric({col}, errors='coerce')"
        if t2 in ("DATE", "TIMESTAMP"):
            return f"{col} = pd.to_datetime({col}, errors='coerce')"
        if t2 == "BOOLEAN":
            return f"{col} = {col}.astype('boolean')"
        return f"{col} = {col}.astype('string')"
    if step.op == "parse_date":
        fmt = p.get("format")
        return f"{col} = pd.to_datetime({col}, format={fmt!r}, errors='coerce')" if fmt else \
            f"{col} = pd.to_datetime({col}, errors='coerce')"
    if step.op == "fill_null":
        how = p.get("strategy", "value")
        if how in ("mean", "median"):
            return f"{col} = {col}.fillna({col}.{how}())"
        if how == "mode":
            return f"{col} = {col}.fillna({col}.mode().iloc[0])"
        return f"{col} = {col}.fillna({p.get('value', '')!r})"
    if step.op == "drop_duplicates":
        keys = p.get("keys") or None
        return f"{df} = {df}.drop_duplicates(subset={keys!r})" if keys else f"{df} = {df}.drop_duplicates()"
    if step.op == "cap_outliers":
        k = float(p.get("iqr_k", 1.5))
        return (f"_q1, _q3 = {col}.quantile(0.25), {col}.quantile(0.75)\n"
                f"{col} = {col}.clip(_q1 - {k} * (_q3 - _q1), _q3 + {k} * (_q3 - _q1))")
    if step.op == "drop_column":
        return f"{df} = {df}.drop(columns=[{c!r}])"
    if step.op == "rename_column":
        return f"{df} = {df}.rename(columns={{{c!r}: {p.get('new_name')!r}}})"
    if step.op == "filter_rows":
        return f"{df} = duckdb.sql(\"SELECT * FROM {df} WHERE {p.get('condition', '')}\").df()  # same condition"
    return "# unsupported"


def _table_columns(con, table: str) -> list[str]:
    return [r[0] for r in con.execute(
        "SELECT column_name FROM information_schema.columns WHERE table_schema = '_raw' AND table_name = ? "
        "ORDER BY ordinal_position", [table]).fetchall()]


def apply_recipe(con, steps: list) -> list[dict]:
    """Apply steps in order to _raw tables. Invalid steps are skipped (reported), never fatal."""
    report = []
    for raw in steps:
        try:
            step = raw if isinstance(raw, Step) else Step(**raw)
            cols = _table_columns(con, step.table)
            before = con.execute(f"SELECT count(*) FROM _raw.{q(step.table)}").fetchone()[0]
            sql = step_sql(step, cols)
            con.execute(f"CREATE OR REPLACE TABLE _raw.{q(step.table)} AS {sql}")
            after = con.execute(f"SELECT count(*) FROM _raw.{q(step.table)}").fetchone()[0]
            report.append({"id": step.id, "op": step.op, "ok": True, "rows_before": before, "rows_after": after})
        except Exception as e:  # a bad step must not break the dataset
            report.append({"id": getattr(raw, "id", None) or (raw.get("id") if isinstance(raw, dict) else None),
                           "ok": False, "error": str(e)[:200]})
    return report


def preview(con, step: Step, n: int = 5) -> dict:
    """Before/after preview (n rows) + affected row count, computed on a temp copy."""
    cols = _table_columns(con, step.table)
    src = f"_raw.{q(step.table)}"
    sql = step_sql(step, cols)
    before_rows = con.execute(f"SELECT count(*) FROM {src}").fetchone()[0]
    after_rows = con.execute(f"SELECT count(*) FROM ({sql})").fetchone()[0]
    affected = before_rows - after_rows
    show_cols = [step.column] if step.column and step.op not in ("drop_duplicates", "filter_rows") else cols[:6]
    before, after = [], []
    if step.op in ("drop_duplicates", "filter_rows", "drop_column", "rename_column"):
        sel = ", ".join(q(c) for c in show_cols)
        before = [list(map(str, r)) for r in con.execute(f"SELECT {sel} FROM {src} LIMIT {n}").fetchall()]
        if step.op == "drop_column":
            after = [["(column removed)"] for _ in before]
        elif step.op == "rename_column":
            after = before
        else:
            after = [list(map(str, r)) for r in con.execute(f"SELECT {sel} FROM ({sql}) LIMIT {n}").fetchall()]
    else:
        expr = _col_expr(step, src)
        c = q(step.column)
        affected = con.execute(f"SELECT count(*) FROM {src} WHERE {c}::VARCHAR IS DISTINCT FROM ({expr})::VARCHAR"
                               ).fetchone()[0]
        rows = con.execute(f"SELECT {c}, {expr} FROM {src} WHERE {c}::VARCHAR IS DISTINCT FROM ({expr})::VARCHAR "
                           f"LIMIT {n}").fetchall()
        before = [[str(r[0])] for r in rows]
        after = [[str(r[1])] for r in rows]
    return {"columns": show_cols, "before": before, "after": after, "affected_rows": int(affected)}


def suggest_candidates(con, profile: dict, policy=None) -> list[Step]:
    """Deterministic candidate steps derived from the profile (the LLM may only rank/explain these)."""
    out: list[Step] = []
    i = 0

    def add(**kw):
        nonlocal i
        i += 1
        out.append(Step(id=f"c{i}", **kw))

    for t in profile["tables"]:
        table = t["table"]
        if t["duplicate_rows"]:
            add(op="drop_duplicates", table=table,
                reason=f"{t['duplicate_rows']} rows are exact duplicates and would double-count totals.")
        for c in t["columns"]:
            name, issues = c["name"], " ".join(c["issues"])
            if policy is not None and policy.action(table, name) == "block":
                continue
            if c["null_pct"] >= 95 or "constant column" in issues:
                add(op="drop_column", table=table, column=name,
                    reason=f"{name} is {'almost entirely empty' if c['null_pct'] >= 95 else 'a single value'} "
                           "and adds no information.")
                continue
            if "extra spaces" in issues:
                add(op="trim", table=table, column=name,
                    reason="Leading/trailing spaces make identical values look different in group-bys.")
            if "inconsistent letter case" in issues:
                add(op="lower", table=table, column=name,
                    reason="The same value appears with different capitalisation; lower-casing merges them.")
            if "numbers stored as text" in issues:
                add(op="cast", table=table, column=name, params={"type": "DOUBLE"},
                    reason="Values are numeric but stored as text, so sums and averages won't work.")
            if "dates stored as text" in issues:
                add(op="parse_date", table=table, column=name,
                    reason="Values are dates stored as text; parsing enables monthly trends and date maths.")
            if is_numeric(c["type"]) and 0 < c["null_pct"] <= 30 and not name.endswith("_id"):
                add(op="fill_null", table=table, column=name, params={"strategy": "median"},
                    reason=f"{c['null_pct']}% missing; the median is robust to outliers.")
            if is_numeric(c["type"]) and t["row_count"] and c["outliers"] > 0.01 * t["row_count"] \
                    and not name.endswith(("_id", "_prefix")):
                add(op="cap_outliers", table=table, column=name, params={"iqr_k": 1.5},
                    reason=f"{c['outliers']} values fall outside 1.5×IQR and can distort averages.")
    return out[:20]
