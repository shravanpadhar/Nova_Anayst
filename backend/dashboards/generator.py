"""Auto dashboard: LLM tile proposals (smart tier) → sql_guard → run → keep 6-8 tiles that return data.

Falls back to a deterministic generator (curated tiles for the demo, profile-driven tiles for uploads) when no AI
provider is available, so "Generate dashboard" always works.
"""
from __future__ import annotations

import logging
import uuid
from typing import Optional

from pydantic import BaseModel, Field

from ..agent.charts import build_chart
from ..data.governance import q
from ..data.profiler import is_numeric, is_temporal
from ..data.semantic import Semantic, metrics_card, schema_card
from ..data.session import DataSession
from ..errors import NovaError
from ..llm.prompting import render

log = logging.getLogger("nova.dashboard")


class TileProposal(BaseModel):
    title: str
    type: str = "bar"
    sql: str
    x: Optional[str] = None
    y: list[str] = Field(default_factory=list)
    unit: Optional[str] = None


class DashboardProposal(BaseModel):
    title: str = "Overview"
    tiles: list[TileProposal] = Field(default_factory=list)


DEMO_TILES = [
    TileProposal(title="Orders", type="kpi", sql="SELECT count(*) AS orders FROM orders", y=["orders"], unit="count"),
    TileProposal(title="GMV (delivered, BRL)", type="kpi", unit="BRL",
                 sql="SELECT round(sum(oi.price + oi.freight_value), 2) AS gmv FROM order_items oi JOIN orders o "
                     "USING (order_id) WHERE o.order_status = 'delivered'", y=["gmv"]),
    TileProposal(title="Avg review score", type="kpi", sql="SELECT round(avg(review_score), 2) AS avg_score FROM reviews",
                 y=["avg_score"], unit="score"),
    TileProposal(title="On-time delivery", type="kpi", unit="%",
                 sql="SELECT round(avg(CASE WHEN order_delivered_customer_date <= order_estimated_delivery_date "
                     "THEN 1.0 ELSE 0.0 END) * 100, 1) AS on_time_pct FROM orders WHERE order_status = 'delivered' "
                     "AND order_delivered_customer_date IS NOT NULL", y=["on_time_pct"]),
    TileProposal(title="Orders per month", type="line",
                 sql="SELECT strftime(date_trunc('month', order_purchase_timestamp::TIMESTAMP), '%Y-%m') AS month, "
                     "count(*) AS orders FROM orders GROUP BY 1 ORDER BY 1", x="month", y=["orders"]),
    TileProposal(title="Top categories by revenue (BRL)", type="bar", unit="BRL",
                 sql="SELECT coalesce(t.product_category_name_english, p.product_category_name, 'unknown') AS category, "
                     "round(sum(oi.price), 2) AS revenue FROM order_items oi JOIN products p USING (product_id) "
                     "LEFT JOIN category_translation t USING (product_category_name) GROUP BY 1 ORDER BY 2 DESC LIMIT 10",
                 x="category", y=["revenue"]),
    TileProposal(title="Payment mix", type="pie",
                 sql="SELECT payment_type, count(*) AS payments FROM payments GROUP BY 1 ORDER BY 2 DESC",
                 x="payment_type", y=["payments"]),
    TileProposal(title="Orders by customer state", type="bar",
                 sql="SELECT c.customer_state, count(*) AS orders FROM orders o JOIN customers c USING (customer_id) "
                     "GROUP BY 1 ORDER BY 2 DESC LIMIT 12", x="customer_state", y=["orders"]),
]


def profile_tiles(s: DataSession) -> list[TileProposal]:
    tiles: list[TileProposal] = []
    for table in s.columns:
        allowed = [c for c in s.governed_columns(table) if s.policy.action(table, c) == "allow"]
        tiles.append(TileProposal(title=f"{table} rows", type="kpi", sql=f"SELECT count(*) AS rows FROM {q(table)}",
                                  y=["rows"], unit="count"))
        nums = [c for c in allowed if is_numeric(s.types[table][c]) and not c.endswith("_id")]
        for c in nums[:2]:
            tiles.append(TileProposal(title=f"Average {c}", type="kpi", y=["value"],
                                      sql=f"SELECT round(avg({q(c)}), 2) AS value FROM {q(table)}"))
        dates = [c for c in allowed if is_temporal(s.types[table][c])]
        if dates:
            d = dates[0]
            tiles.append(TileProposal(title=f"{table} per month", type="line", x="month", y=["rows"],
                                      sql=f"SELECT strftime(date_trunc('month', {q(d)}), '%Y-%m') AS month, count(*) "
                                          f"AS rows FROM {q(table)} WHERE {q(d)} IS NOT NULL GROUP BY 1 ORDER BY 1"))
        for c in allowed:
            if "VARCHAR" not in s.types[table][c].upper() or c.endswith("_id"):
                continue
            n = s.internal(f"SELECT approx_count_distinct({q(c)}) FROM _raw.{q(table)}")[0][0] or 0
            if 2 <= n <= 40:
                y = f"avg_{nums[0]}" if nums else "rows"
                agg = f"round(avg({q(nums[0])}), 2)" if nums else "count(*)"
                tiles.append(TileProposal(title=f"{'Average ' + nums[0] if nums else 'Rows'} by {c}", type="bar",
                                          x=c, y=[y], sql=f"SELECT {q(c)}, {agg} AS {y} FROM {q(table)} "
                                                          f"GROUP BY 1 ORDER BY 2 DESC LIMIT 15"))
                break
        if nums:
            tiles.append(TileProposal(title=f"Distribution of {nums[0]}", type="histogram", x=nums[0],
                                      sql=f"SELECT {q(nums[0])} FROM {q(table)} WHERE {q(nums[0])} IS NOT NULL LIMIT 5000"))
        if len(tiles) >= 12:
            break
    kpis = [t for t in tiles if t.type == "kpi"][:4]
    charts = [t for t in tiles if t.type != "kpi"][:4]
    return kpis + charts


def run_tiles(s: DataSession, proposals: list[TileProposal]) -> list[dict]:
    tiles = []
    for p in proposals:
        try:
            res = s.query(p.sql, max_rows=5000 if p.type == "histogram" else 200)
            if not res.rows:
                continue
            spec = build_chart(res.records(), p.type, p.x, p.y or [res.columns[-1]], p.title, unit=p.unit)
            spec.sql = res.sql
            tiles.append({"id": f"t{len(tiles) + 1}", "title": p.title, "type": spec.type, "sql": res.sql,
                          "chart_spec": spec.model_dump()})
        except (NovaError, ValueError) as e:
            log.info("dropped tile %r: %s", p.title, str(e)[:120])
    tiles.sort(key=lambda t: 0 if t["type"] == "kpi" else 1)
    return tiles[:8]


def default_layout(tiles: list[dict]) -> list[dict]:
    layout, x, y = [], 0, 0
    for t in tiles:
        if t["type"] == "kpi":
            layout.append({"i": t["id"], "x": x, "y": 0, "w": 3, "h": 2})
            x = (x + 3) % 12
        else:
            idx = len([lt for lt in layout if lt["h"] > 2])
            layout.append({"i": t["id"], "x": (idx % 2) * 6, "y": 2 + (idx // 2) * 5, "w": 6, "h": 5})
            y += 1
    return layout


def generate(s: DataSession, semantic: Semantic, llm=None, is_demo: bool = False) -> dict:
    title = "Olist overview" if is_demo else "Dataset overview"
    tiles: list[dict] = []
    source = "deterministic"
    if llm is not None:
        try:
            user = f"SCHEMA CARD:\n{schema_card(s, s.policy, semantic)}\nCERTIFIED METRICS:\n{metrics_card(semantic)}"
            prop, _ = llm.complete_json("smart", render("dashboard"), user, DashboardProposal, node="dashboard")
            tiles = run_tiles(s, prop.tiles[:12])
            title = prop.title or title
            source = "ai"
        except NovaError as e:
            log.info("dashboard LLM unavailable: %s", e.code)
    if len(tiles) < 6:
        tiles = run_tiles(s, DEMO_TILES if is_demo else profile_tiles(s))
        source = "deterministic"
    return {"id": str(uuid.uuid4()), "title": title, "tiles": tiles, "layout": default_layout(tiles),
            "source": source}
