"""Fixed tool registry for the agent. All SQL-taking tools go through sql_guard + the governed session."""
from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from pydantic import BaseModel, Field, ValidationError

from ..data.semantic import Semantic
from ..data.session import DataSession, QueryResult
from ..data.sql_guard import PolicyViolation
from ..errors import NovaError
from . import stats
from .charts import build_chart

LLM_ROWS = 20


@dataclass
class ToolContext:
    session: DataSession
    semantic: Semantic
    profile: dict | None = None
    step_rows: dict[str, list[dict]] = field(default_factory=dict)  # step id -> full rows
    charts: list[dict] = field(default_factory=list)


# ---------------------------------------------------------------- arg models
class NoArgs(BaseModel):
    pass


class TableArg(BaseModel):
    table: str


class MetricArg(BaseModel):
    name: str


class SqlArg(BaseModel):
    sql: str
    purpose: str = ""


class ColumnArg(BaseModel):
    table: str
    column: str


class TrendArg(BaseModel):
    sql: str
    grain: str = "month"


class ForecastArg(BaseModel):
    sql: str
    periods: int = Field(6, ge=1, le=12)


class ChartArg(BaseModel):
    step_ref: str
    type: str = "bar"
    x: str | None = None
    y: list[str] | str | None = None
    series: str | None = None
    title: str = ""
    unit: str | None = None


def _obs(tool: str, **kw) -> dict:
    base = {"tool": tool, "ok": True, "sql": None, "columns": [], "rows": [], "row_count": 0, "truncated": False,
            "ms": 0, "policy_hit": None, "error": None, "error_code": None, "result": None, "summary": ""}
    base.update(kw)
    return base


def _qr(res: QueryResult) -> dict:
    return {"sql": res.sql, "columns": res.columns, "rows": res.records(), "row_count": res.row_count,
            "truncated": res.truncated, "ms": res.ms,
            "policy_hit": ",".join(res.policy_hits) if res.policy_hits else None}


def _numeric_cols(res: QueryResult) -> list[int]:
    idx = []
    for i, _ in enumerate(res.columns):
        vals = [r[i] for r in res.rows if r[i] is not None]
        if vals and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in vals):
            idx.append(i)
    return idx


# ---------------------------------------------------------------- tools
def t_list_tables(ctx: ToolContext, a: NoArgs) -> dict:
    rows = [{"table": t, "rows": ctx.session.row_count(t), "description": ctx.semantic.tables.get(t, "")}
            for t in ctx.session.columns]
    return _obs("list_tables", rows=rows, columns=["table", "rows", "description"], row_count=len(rows),
                summary=f"{len(rows)} tables")


def t_get_schema(ctx: ToolContext, a: TableArg) -> dict:
    s = ctx.session
    if a.table not in s.columns:
        raise NovaError("SQL_ERROR", f"Unknown table {a.table}. Tables: {', '.join(s.columns)}")
    rows = [{"column": c, "type": s.types[a.table][c], "governance": s.policy.action(a.table, c),
             "reason": s.policy.reason(a.table, c)} for c in s.columns[a.table]]
    blocked = [r["column"] for r in rows if r["governance"] == "block"]
    hit = ",".join(f"blocked:{a.table}.{c}" for c in blocked) or None
    return _obs("get_schema", rows=rows, columns=["column", "type", "governance", "reason"], row_count=len(rows),
                policy_hit=hit, summary=f"{len(rows)} columns; blocked: {blocked or 'none'}")


def t_get_metric(ctx: ToolContext, a: MetricArg) -> dict:
    m = ctx.semantic.metrics.get(a.name)
    if not m:
        raise NovaError("SQL_ERROR", f"Unknown metric {a.name}. Metrics: {', '.join(ctx.semantic.metrics)}")
    if m.governed:
        return _obs("get_metric", ok=False, error=f"Metric {a.name} is GOVERNED: {m.description}",
                    error_code="POLICY_VIOLATION", policy_hit=f"governed_metric:{a.name}",
                    result={"metric": a.name, "description": m.description})
    res = ctx.session.query(m.sql)
    return _obs("get_metric", **_qr(res), result={"metric": a.name, "description": m.description, "unit": m.unit},
                summary=f"metric {a.name}")


def t_run_sql(ctx: ToolContext, a: SqlArg) -> dict:
    res = ctx.session.query(a.sql)
    return _obs("run_sql", **_qr(res), summary=f"{res.row_count} rows")


def t_describe_column(ctx: ToolContext, a: ColumnArg) -> dict:
    s = ctx.session
    if a.table not in s.columns or a.column not in s.columns[a.table]:
        raise NovaError("SQL_ERROR", f"Unknown column {a.table}.{a.column}.")
    act = s.policy.action(a.table, a.column)
    if act == "block":
        raise PolicyViolation(f"Column {a.table}.{a.column} is BLOCKED.", f"blocked:{a.table}.{a.column}",
                              column=f"{a.table}.{a.column}", reason=s.policy.reason(a.table, a.column))
    if ctx.profile is None:
        from ..data.profiler import profile_table

        prof = profile_table(s, a.table)
    else:
        prof = next((t for t in ctx.profile["tables"] if t["table"] == a.table), None) or {"columns": []}
    col = next((c for c in prof["columns"] if c["name"] == a.column), None)
    return _obs("describe_column", result=col, rows=[col] if col else [], row_count=1 if col else 0,
                policy_hit=f"masked:{a.table}.{a.column}" if act == "mask" else None,
                summary=f"stats for {a.table}.{a.column}")


def t_correlate(ctx: ToolContext, a: SqlArg) -> dict:
    res = ctx.session.query(a.sql)
    idx = _numeric_cols(res)
    if len(idx) < 2:
        raise NovaError("SQL_ERROR", "correlate needs a query returning 2+ numeric columns.")
    names = [res.columns[i] for i in idx]
    m = np.array([[r[i] if r[i] is not None else np.nan for i in idx] for r in res.rows], float)
    out = stats.pearson(m, names)
    return _obs("correlate", **{**_qr(res), "rows": res.records()}, result=out, summary="pearson correlation")


def _series(res: QueryResult) -> tuple[list, np.ndarray]:
    if len(res.columns) < 2:
        raise NovaError("SQL_ERROR", "Query must return (label/date, value) columns.")
    idx = _numeric_cols(res)
    vi = next((i for i in idx if i != 0), None)
    if vi is None:
        raise NovaError("SQL_ERROR", "Second column must be numeric.")
    labels = [r[0] for r in res.rows]
    return labels, np.array([r[vi] if r[vi] is not None else np.nan for r in res.rows], float)


def t_trend(ctx: ToolContext, a: TrendArg) -> dict:
    res = ctx.session.query(a.sql)
    labels, y = _series(res)
    return _obs("trend", **_qr(res), result={"grain": a.grain, **stats.trend(labels, y)}, summary="trend")


def t_forecast(ctx: ToolContext, a: ForecastArg) -> dict:
    res = ctx.session.query(a.sql)
    labels, y = _series(res)
    return _obs("forecast", **_qr(res), result=stats.holt_forecast(y, a.periods), summary="forecast")


def t_detect_anomalies(ctx: ToolContext, a: SqlArg) -> dict:
    res = ctx.session.query(a.sql)
    labels, y = _series(res)
    return _obs("detect_anomalies", **_qr(res), result=stats.robust_anomalies(labels, y), summary="anomalies")


def t_compare_groups(ctx: ToolContext, a: SqlArg) -> dict:
    res = ctx.session.query(a.sql)
    labels, y = _series(res)
    groups: dict[str, list] = {}
    for g, v in zip(labels, y, strict=False):
        groups.setdefault(str(g), []).append(v)
    out = stats.compare_groups({k: np.array(v) for k, v in groups.items()})
    return _obs("compare_groups", **_qr(res), result=out, summary="group comparison")


def t_make_chart(ctx: ToolContext, a: ChartArg) -> dict:
    rows = ctx.step_rows.get(a.step_ref)
    if rows is None:
        raise NovaError("SQL_ERROR", f"No results for step {a.step_ref}. Steps with data: "
                                     f"{', '.join(ctx.step_rows) or 'none'}")
    try:
        spec = build_chart(rows, a.type, a.x, a.y, a.title or "Chart", a.series, a.unit)
    except ValueError as e:
        raise NovaError("SQL_ERROR", str(e)) from e
    spec.id = f"chart{len(ctx.charts) + 1}"
    spec.source_step = a.step_ref
    ctx.charts.append(spec.model_dump())
    return _obs("make_chart", result={"chart_id": spec.id, "type": spec.type, "points": len(spec.data)},
                summary=f"{spec.type} chart with {len(spec.data)} points")


TOOLS: dict[str, tuple[type[BaseModel], Callable, str]] = {
    "list_tables": (NoArgs, t_list_tables, "list_tables {} → tables with row counts"),
    "get_schema": (TableArg, t_get_schema, 'get_schema {"table": str} → columns, types, governance tags'),
    "get_metric": (MetricArg, t_get_metric, 'get_metric {"name": str} → runs a certified metric'),
    "run_sql": (SqlArg, t_run_sql, 'run_sql {"sql": str, "purpose": str} → rows (≤20 shown), row_count'),
    "describe_column": (ColumnArg, t_describe_column, 'describe_column {"table": str, "column": str} → stats'),
    "correlate": (SqlArg, t_correlate, 'correlate {"sql": str} (2+ numeric columns) → Pearson r'),
    "trend": (TrendArg, t_trend, 'trend {"sql": str (label/date, value), "grain": "month"} → slope, % change'),
    "forecast": (ForecastArg, t_forecast, 'forecast {"sql": str (date, value), "periods": 1-12} → Holt forecast'),
    "detect_anomalies": (SqlArg, t_detect_anomalies, 'detect_anomalies {"sql": str (label, value)} → outliers'),
    "compare_groups": (SqlArg, t_compare_groups,
                       'compare_groups {"sql": str (group, value per row)} → means, medians, Welch p-value'),
    "make_chart": (ChartArg, t_make_chart,
                   'make_chart {"step_ref": "s1", "type": "bar|line|area|scatter|pie|histogram|table|kpi", '
                   '"x": col, "y": [col], "series": col|null, "title": str}'),
}


def tool_specs() -> str:
    return "\n".join(f"- {spec}" for _, _, spec in TOOLS.values())


def run_tool(ctx: ToolContext, tool: str, args: dict[str, Any], step_id: str) -> dict:
    """Run one tool. Policy violations and SQL errors become observations (the agent can self-correct)."""
    start = time.perf_counter()
    if tool not in TOOLS:
        obs = _obs(tool, ok=False, error=f"Unknown tool {tool}. Tools: {', '.join(TOOLS)}", error_code="SQL_ERROR")
    else:
        model, fn, _ = TOOLS[tool]
        try:
            obs = fn(ctx, model.model_validate(args or {}))
        except ValidationError as e:
            obs = _obs(tool, ok=False, error=f"Bad arguments: {e.errors()[0]['msg']} "
                                             f"({'.'.join(map(str, e.errors()[0]['loc']))})", error_code="SQL_ERROR")
        except PolicyViolation as e:
            obs = _obs(tool, ok=False, error=e.message, error_code="POLICY_VIOLATION", policy_hit=e.hit,
                       sql=(args or {}).get("sql"))
        except NovaError as e:
            obs = _obs(tool, ok=False, error=e.message, error_code=e.code, sql=(args or {}).get("sql"))
    obs["args"] = args
    obs["step_id"] = step_id
    obs["ms"] = obs.get("ms") or int((time.perf_counter() - start) * 1000)
    if obs["ok"] and obs["rows"] and tool not in ("make_chart",):
        ctx.step_rows[step_id] = obs["rows"]
    return obs


def compact(obs: dict) -> dict:
    """What the LLM sees: ≤ 20 rows + summary stats; full rows stay server-side."""
    out = {"step": obs.get("step_id"), "tool": obs["tool"], "ok": obs["ok"]}
    if obs.get("sql"):
        out["sql"] = obs["sql"]
    if not obs["ok"]:
        out["error"] = obs["error"]
        out["error_code"] = obs["error_code"]
        if obs.get("policy_hit"):
            out["policy_hit"] = obs["policy_hit"]
        return out
    out["row_count"] = obs["row_count"]
    if obs["rows"]:
        out["columns"] = obs["columns"] or list(obs["rows"][0].keys())
        out["rows"] = [list(r.values()) if isinstance(r, dict) else r for r in obs["rows"][:LLM_ROWS]]
        if obs["row_count"] > LLM_ROWS:
            out["note"] = f"showing {LLM_ROWS} of {obs['row_count']} rows"
    if obs.get("result") is not None:
        out["result"] = obs["result"]
    if obs.get("policy_hit"):
        out["policy_hit"] = obs["policy_hit"]
    return out
