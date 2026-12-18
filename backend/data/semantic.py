"""Semantic layer (certified metrics + descriptions) and the schema card sent to the LLM."""
from __future__ import annotations

from pydantic import BaseModel, Field

from .governance import Policy, q
from .profiler import is_numeric, is_temporal
from .session import DataSession


class Metric(BaseModel):
    sql: str
    description: str = ""
    unit: str = ""
    governed: bool = False


class Semantic(BaseModel):
    tables: dict[str, str] = Field(default_factory=dict)
    metrics: dict[str, Metric] = Field(default_factory=dict)


DEMO_SEMANTIC = Semantic(
    tables={
        "orders": "One row per order: status and purchase / approval / delivery / estimated timestamps.",
        "order_items": "One row per item in an order: price and freight_value in BRL, product and seller.",
        "payments": "Payments per order: payment_type, installments and payment_value (BRL).",
        "reviews": "Customer reviews per order: review_score 1-5. Comment text is masked.",
        "customers": "customer_id is per order; customer_unique_id (the real person) is BLOCKED.",
        "products": "Product attributes; join category_translation for English category names.",
        "sellers": "Seller location.",
        "geolocation": "One averaged lat/lng per zip code prefix.",
        "category_translation": "Portuguese → English product category names.",
    },
    metrics={
        "gmv": Metric(sql="SELECT round(sum(oi.price + oi.freight_value), 2) AS gmv FROM order_items oi "
                          "JOIN orders o USING (order_id) WHERE o.order_status = 'delivered'",
                      description="Gross merchandise value of delivered orders (price + freight).", unit="BRL"),
        "order_count": Metric(sql="SELECT count(*) AS order_count FROM orders", description="Number of orders.",
                              unit="count"),
        "avg_review_score": Metric(sql="SELECT round(avg(review_score), 2) AS avg_review_score FROM reviews",
                                   description="Average customer review score (1-5).", unit="score"),
        "on_time_delivery_rate": Metric(
            sql="SELECT round(avg(CASE WHEN order_delivered_customer_date <= order_estimated_delivery_date "
                "THEN 1.0 ELSE 0.0 END), 4) AS on_time_rate FROM orders WHERE order_status = 'delivered' "
                "AND order_delivered_customer_date IS NOT NULL",
            description="Share of delivered orders that arrived on or before the estimated date (0-1).",
            unit="ratio"),
        "repeat_customer_rate": Metric(
            sql="-- needs customers.customer_unique_id, which is BLOCKED by policy",
            description="Share of people who ordered more than once. GOVERNED: requires the blocked "
                        "customer_unique_id column, so it cannot be computed.", unit="ratio", governed=True),
    },
)

DEMO_QUESTIONS = [
    "What is the average review score by payment type?",
    "How has monthly order volume changed over time?",
    "Which 10 product categories generate the most revenue?",
    "What share of delivered orders arrive on time, by customer state?",
    "Which payment types are used most, and what is the average payment value?",
    "How many distinct customers ordered more than once?",
]


def suggest_metrics(s: DataSession) -> Semantic:
    """Deterministic metric suggestions for uploads (row counts + sums/averages of money-like columns)."""
    metrics: dict[str, Metric] = {}
    money = ("amount", "price", "revenue", "sales", "value", "cost", "total", "profit", "income", "salary", "fare")
    for table, _cols in s.columns.items():
        metrics[f"{table}_row_count"] = Metric(sql=f"SELECT count(*) AS row_count FROM {q(table)}",
                                               description=f"Number of rows in {table}.", unit="count")
        for c in s.governed_columns(table):
            if s.policy.action(table, c) != "allow":
                continue
            if is_numeric(s.types[table][c]) and any(m in c.lower() for m in money):
                metrics[f"total_{c}"] = Metric(sql=f"SELECT round(sum({q(c)}), 2) AS total_{c} FROM {q(table)}",
                                               description=f"Sum of {table}.{c}.", unit="")
                metrics[f"avg_{c}"] = Metric(sql=f"SELECT round(avg({q(c)}), 2) AS avg_{c} FROM {q(table)}",
                                             description=f"Average of {table}.{c}.", unit="")
        if len(metrics) > 12:
            break
    return Semantic(tables={t: "" for t in s.columns}, metrics=metrics)


def suggest_questions(s: DataSession) -> list[str]:
    out = []
    for table, _cols in s.columns.items():
        allowed = [c for c in s.governed_columns(table) if s.policy.action(table, c) == "allow"]
        nums = [c for c in allowed if is_numeric(s.types[table][c]) and not c.endswith("_id")]
        dates = [c for c in allowed if is_temporal(s.types[table][c])]
        cats = []
        for c in allowed:
            if "VARCHAR" in s.types[table][c].upper():
                n = s.internal(f"SELECT approx_count_distinct({q(c)}) FROM _raw.{q(table)}")[0][0]
                if 2 <= (n or 0) <= 30:
                    cats.append(c)
        if nums and cats:
            out.append(f"What is the average {nums[0]} by {cats[0]} in {table}?")
        if dates:
            out.append(f"How has the number of {table} rows changed by month (using {dates[0]})?")
        if cats:
            out.append(f"What are the most common values of {cats[0]} in {table}?")
        if len(nums) >= 2:
            out.append(f"Is {nums[0]} correlated with {nums[1]} in {table}?")
        if nums:
            out.append(f"Are there any unusual values of {nums[0]} in {table}?")
    return out[:6] or ["How many rows does each table have?"]


def schema_card(s: DataSession, policy: Policy, semantic: Semantic | None, max_chars: int = 9000) -> str:
    """Compact text schema for the LLM (≈ ≤ 2,500 tokens). Never includes values of masked/blocked columns."""
    lines = []
    for table, cols in s.columns.items():
        desc = (semantic.tables.get(table, "") if semantic else "")
        lines.append(f"TABLE {table} ({s.row_count(table)} rows){' — ' + desc if desc else ''}")
        for c in cols:
            act = policy.action(table, c)
            tag = {"block": " [BLOCKED: " + policy.reason(table, c) + "]",
                   "mask": " [MASKED: values are '[REDACTED]']"}.get(act, "")
            sample = ""
            ctype = s.types[table][c]
            if act == "allow" and "VARCHAR" in ctype.upper() and not c.endswith("_id"):
                vals = s.internal(f"SELECT {q(c)}, count(*) n FROM _raw.{q(table)} WHERE {q(c)} IS NOT NULL "
                                  f"GROUP BY 1 ORDER BY 2 DESC LIMIT 4")
                distinct = s.internal(f"SELECT approx_count_distinct({q(c)}) FROM _raw.{q(table)}")[0][0]
                if distinct and distinct <= 30:
                    sample = " e.g. " + ", ".join(repr(str(v)[:30]) for v, _ in vals[:3])
            lines.append(f"  - {c} {ctype}{tag}{sample}")
    card = "\n".join(lines)
    return card if len(card) <= max_chars else card[:max_chars] + "\n  ... (truncated)"


def metrics_card(semantic: Semantic | None) -> str:
    if not semantic or not semantic.metrics:
        return "(none)"
    out = []
    for name, m in semantic.metrics.items():
        flag = " [GOVERNED — cannot be computed]" if m.governed else ""
        out.append(f"- {name}{flag}: {m.description} ({m.unit})")
    return "\n".join(out)
