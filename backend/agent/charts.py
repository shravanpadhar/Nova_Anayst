"""ChartSpec model + data shaping (top-N + "Other", point caps, histogram bins)."""
from __future__ import annotations

from typing import Any, Literal

import numpy as np
from pydantic import BaseModel, Field

ChartType = Literal["bar", "line", "area", "scatter", "pie", "donut", "histogram", "table", "kpi"]
MAX_POINTS = 2000
MAX_CATEGORIES = 12


class ChartSpec(BaseModel):
    id: str = ""
    type: ChartType
    title: str
    x: str | None = None
    y: list[str] = Field(default_factory=list)
    series: str | None = None
    data: list[dict[str, Any]] = Field(default_factory=list)
    unit: str | None = None
    source_step: str | None = None
    sql: str | None = None
    aria_label: str = ""


def _num(v: Any) -> float | None:
    try:
        return None if v is None else float(v)
    except (TypeError, ValueError):
        return None


def build_chart(rows: list[dict], type: str, x: str | None, y: list[str] | str | None, title: str,
                series: str | None = None, unit: str | None = None) -> ChartSpec:
    if isinstance(y, str):
        y = [y]
    y = [c for c in (y or []) if c]
    if not rows:
        raise ValueError("No rows to chart.")
    cols = list(rows[0].keys())
    for c in [x, series, *y]:
        if c and c not in cols:
            raise ValueError(f"Column '{c}' is not in the result (available: {', '.join(cols)}).")
    if type == "donut":
        type = "pie"
    if type == "kpi":
        col = y[0] if y else cols[-1]
        return ChartSpec(type="kpi", title=title, y=[col], data=[{col: rows[0].get(col)}], unit=unit,
                         aria_label=f"KPI {title}: {rows[0].get(col)}")
    if type == "table":
        return ChartSpec(type="table", title=title, x=None, y=cols, data=rows[:200], aria_label=f"Table: {title}")
    if type == "histogram":
        col = x or (y[0] if y else cols[0])
        vals = np.array([_num(r.get(col)) for r in rows if _num(r.get(col)) is not None], float)
        if not len(vals):
            raise ValueError("No numeric values for histogram.")
        counts, edges = np.histogram(vals, bins=min(20, max(5, int(np.sqrt(len(vals))))))
        data = [{"bin": f"{edges[i]:.4g}–{edges[i + 1]:.4g}", "count": int(counts[i])} for i in range(len(counts))]
        return ChartSpec(type="bar", title=title, x="bin", y=["count"], data=data,
                         aria_label=f"Histogram of {col} with {len(counts)} bins")
    if not x or not y:
        raise ValueError("Charts need an x column and at least one y column.")
    data = [{k: r.get(k) for k in [x, *y] + ([series] if series else [])} for r in rows]
    if type in ("bar", "pie") and not series and len(data) > MAX_CATEGORIES:
        data.sort(key=lambda r: -(_num(r.get(y[0])) or 0))
        head, tail = data[:MAX_CATEGORIES - 1], data[MAX_CATEGORIES - 1:]
        other = {x: "Other"}
        for c in y:
            other[c] = round(sum(_num(r.get(c)) or 0 for r in tail), 4)
        data = head + [other]
    if len(data) > MAX_POINTS:
        step = len(data) / MAX_POINTS
        data = [data[int(i * step)] for i in range(MAX_POINTS)]
    spec = ChartSpec(type=type, title=title, x=x, y=y, series=series, data=data, unit=unit)
    spec.aria_label = aria_summary(spec)
    return spec


def aria_summary(spec: ChartSpec) -> str:
    kind = {"bar": "Bar chart", "line": "Line chart", "area": "Area chart", "scatter": "Scatter plot",
            "pie": "Pie chart"}.get(spec.type, "Chart")
    if not spec.data or not spec.y:
        return f"{kind}: {spec.title}"
    ycol = spec.y[0]
    best = max(spec.data, key=lambda r: _num(r.get(ycol)) or float("-inf"))
    val = _num(best.get(ycol))
    val_s = f"{val:,.4g}" if val is not None else "n/a"
    return f"{kind} of {ycol} by {spec.x}, {len(spec.data)} points, highest: {best.get(spec.x)} {val_s}"
