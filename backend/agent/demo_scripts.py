"""Keyless demo mode: scripted LLM turns for the 6 suggested demo questions.

The scripts decide *which* tools to call (as an LLM would); every number still comes from real governed SQL on the
loaded data and goes through the same provenance check. Used when no AI provider is configured, or when every
provider is out of quota, so the public demo never breaks. Runs are labelled "scripted demo" in the UI.
"""
from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

from ..data.semantic import DEMO_QUESTIONS
from ..llm.fake import FakeLLM


def norm(q: str) -> str:
    return re.sub(r"[^a-z0-9 ]", "", q.lower()).strip()


def _rows(ctx: dict, step: str) -> list[dict]:
    for o in reversed(ctx["state"].get("observations", [])):
        if o.get("step_id") == step and o.get("ok") and o.get("rows"):
            return o["rows"]
    return []


def _result(ctx: dict, step: str) -> dict:
    for o in reversed(ctx["state"].get("observations", [])):
        if o.get("step_id") == step and o.get("ok"):
            return o.get("result") or {}
    return {}


def _fmt(v: Any, d: int = 2) -> str:
    if isinstance(v, float):
        return f"{v:,.{d}f}"
    if isinstance(v, int):
        return f"{v:,}"
    return str(v)


def _plan(intent, steps, needs_chart=True, assumptions=None):
    return {"intent": intent, "assumptions": assumptions or [], "needs_chart": needs_chart,
            "steps": [{"id": f"s{i + 1}", "goal": g, "tool_hint": t} for i, (g, t) in enumerate(steps)],
            "unanswerable_reason": None}


SUFFICIENT = {"verdict": "sufficient", "gaps": [], "suggested_step": None}


# ---------------------------------------------------------------- reporters
def rep_review_by_payment(ctx):
    rows = _rows(ctx, "s1")
    best, worst = rows[0], rows[-1]
    return {
        "headline": f"{best['payment_type']} orders have the highest average review score "
                    f"({_fmt(best['avg_review_score'])}); {worst['payment_type']} the lowest "
                    f"({_fmt(worst['avg_review_score'])}).",
        "answer_markdown": "\n".join(f"- **{r['payment_type']}**: {_fmt(r['avg_review_score'])} average "
                                     f"over {_fmt(r['reviews'])} reviews" for r in rows)
        + "\n\nThe spread between payment types is small, so payment method is not a strong driver of satisfaction.",
        "key_numbers": [
            {"label": f"Avg score — {best['payment_type']}", "value": _fmt(best["avg_review_score"]),
             "raw": best["avg_review_score"], "unit": "score", "source_step": "s1"},
            {"label": f"Avg score — {worst['payment_type']}", "value": _fmt(worst["avg_review_score"]),
             "raw": worst["avg_review_score"], "unit": "score", "source_step": "s1"},
            {"label": f"Reviews — {best['payment_type']}", "value": _fmt(best["reviews"]), "raw": best["reviews"],
             "unit": "count", "source_step": "s1"},
        ],
        "method": ["Joined payments to reviews on order_id.", "Averaged review_score per payment_type."],
        "assumptions": ["Orders paid with several methods count once per payment method."],
        "caveats": [], "governance_notes": ["Review comment text is MASKED and was not used."],
        "follow_up_questions": ["Does review score depend on delivery delay?",
                                "How many installments do credit-card customers use?",
                                "Which categories have the lowest review scores?"],
    }


def rep_monthly(ctx):
    t = _result(ctx, "s1")
    return {
        "headline": f"Monthly orders trended {t.get('direction', 'flat')}: from {_fmt(t.get('first'), 0)} in the first "
                    f"month to {_fmt(t.get('last'), 0)} in the last, peaking in {t.get('best_period')}.",
        "answer_markdown": f"- Peak month: **{t.get('best_period')}** with {_fmt(t.get('best_value'), 0)} orders.\n"
                           f"- Quietest month: {t.get('worst_period')} with {_fmt(t.get('worst_value'), 0)} orders.\n"
                           f"- Change first → last month: {_fmt(t.get('pct_change'))}%.\n\n"
                           "Partial months at the edges of the data can look artificially low.",
        "key_numbers": [
            {"label": "Peak month orders", "value": _fmt(t.get("best_value"), 0), "raw": t.get("best_value"),
             "unit": "count", "source_step": "s1"},
            {"label": "Change first → last month", "value": f"{_fmt(t.get('pct_change'))}%", "raw": t.get("pct_change"),
             "unit": "%", "source_step": "s1"},
            {"label": "Trend slope (orders / month)", "value": _fmt(t.get("slope_per_period")),
             "raw": t.get("slope_per_period"), "unit": "count", "source_step": "s1"},
        ],
        "method": ["Counted orders per purchase month.", "Fitted a linear trend and found best/worst months."],
        "assumptions": ["Order month = month of order_purchase_timestamp."],
        "caveats": ["The first and last months may be incomplete."], "governance_notes": [],
        "follow_up_questions": ["Forecast orders for the next 6 months", "Which months had unusual order volume?",
                                "How did average order value change over time?"],
    }


def rep_categories(ctx):
    rows = _rows(ctx, "s1")
    top = rows[0]
    total = sum(r["revenue"] for r in rows)
    return {
        "headline": f"{top['category']} is the top category by revenue ({_fmt(top['revenue'])} BRL).",
        "answer_markdown": "Top categories by item revenue (price, excluding freight):\n"
                           + "\n".join(f"{i + 1}. **{r['category']}**: {_fmt(r['revenue'])} BRL"
                                       for i, r in enumerate(rows[:10])),
        "key_numbers": [{"label": f"Revenue — {r['category']}", "value": f"{_fmt(r['revenue'])} BRL",
                         "raw": r["revenue"], "unit": "BRL", "source_step": "s1"} for r in rows[:3]],
        "method": ["Joined order_items → products → category_translation.", "Summed price per English category."],
        "assumptions": ["Revenue = item price (freight excluded), all order statuses."],
        "caveats": [f"Top-10 total shown: {_fmt(total)} BRL."], "governance_notes": [],
        "follow_up_questions": ["What is GMV for delivered orders?", "Which categories have the best reviews?",
                                "How does freight cost vary by category?"],
    }


def rep_on_time(ctx):
    overall = _rows(ctx, "s1")
    rate = overall[0]["on_time_rate"] if overall else None
    rows = _rows(ctx, "s2")
    best = max(rows, key=lambda r: r["on_time_pct"])
    worst = min(rows, key=lambda r: r["on_time_pct"])
    return {
        "headline": f"{_fmt(rate * 100 if rate is not None else None, 1)}% of delivered orders arrive on time; "
                    f"{best['customer_state']} is best ({_fmt(best['on_time_pct'], 1)}%), "
                    f"{worst['customer_state']} worst ({_fmt(worst['on_time_pct'], 1)}%).",
        "answer_markdown": "On-time = delivered on or before the estimated delivery date.\n\n"
                           + "\n".join(f"- **{r['customer_state']}**: {_fmt(r['on_time_pct'], 1)}% on time "
                                       f"({_fmt(r['delivered_orders'])} delivered orders)" for r in rows),
        "key_numbers": [
            {"label": "Overall on-time rate", "value": f"{_fmt(rate * 100 if rate is not None else 0, 1)}%",
             "raw": rate, "unit": "ratio", "source_step": "s1"},
            {"label": f"On time — {best['customer_state']}", "value": f"{_fmt(best['on_time_pct'], 1)}%",
             "raw": best["on_time_pct"], "unit": "%", "source_step": "s2"},
            {"label": f"On time — {worst['customer_state']}", "value": f"{_fmt(worst['on_time_pct'], 1)}%",
             "raw": worst["on_time_pct"], "unit": "%", "source_step": "s2"},
        ],
        "method": ["Used the certified metric on_time_delivery_rate.",
                   "Computed the same rate per customer state (states with ≥ 20 delivered orders)."],
        "assumptions": ["Only delivered orders with a delivery date are counted."],
        "caveats": ["Small states are excluded to avoid noisy rates."], "governance_notes": [],
        "follow_up_questions": ["Do late deliveries get worse reviews?", "Which sellers deliver late most often?",
                                "How has the on-time rate changed by month?"],
    }


def rep_payments(ctx):
    rows = _rows(ctx, "s1")
    top = rows[0]
    total = sum(r["payments"] for r in rows)
    share = round(top["payments"] / total * 100, 1) if total else 0
    return {
        "headline": f"{top['payment_type']} is used most ({_fmt(top['payments'])} payments) with an average "
                    f"value of {_fmt(top['avg_payment_value'])} BRL.",
        "answer_markdown": "\n".join(f"- **{r['payment_type']}**: {_fmt(r['payments'])} payments, average "
                                     f"{_fmt(r['avg_payment_value'])} BRL" for r in rows),
        "key_numbers": [
            {"label": f"Payments — {top['payment_type']}", "value": _fmt(top["payments"]), "raw": top["payments"],
             "unit": "count", "source_step": "s1"},
            {"label": f"Avg value — {top['payment_type']}", "value": f"{_fmt(top['avg_payment_value'])} BRL",
             "raw": top["avg_payment_value"], "unit": "BRL", "source_step": "s1"},
        ],
        "method": ["Counted payments and averaged payment_value per payment_type."],
        "assumptions": [], "caveats": [f"{top['payment_type']} is about {share}% of all payments."],
        "governance_notes": [],
        "follow_up_questions": ["What is the average review score by payment type?",
                                "How many installments do credit-card customers use?",
                                "Has the payment mix changed over time?"],
    }


def rep_repeat(ctx):
    rows = _rows(ctx, "s2")
    r = rows[0] if rows else {}
    return {
        "headline": "This can't be answered honestly: identifying repeat people needs customers.customer_unique_id, "
                    "which is BLOCKED by the governance policy.",
        "answer_markdown": "Each order gets its own `customer_id`, so counting customer_ids only counts orders — it "
                           "cannot tell whether the same person ordered twice. The column that links orders to a "
                           "real person (`customer_unique_id`) is blocked to prevent re-identification, so Nova "
                           "refused to use it instead of guessing.\n\n"
                           f"What can be said: there are {_fmt(r.get('distinct_customer_ids'))} distinct customer_ids "
                           f"for {_fmt(r.get('orders'))} orders (one per order).",
        "key_numbers": [
            {"label": "Distinct customer_ids", "value": _fmt(r.get("distinct_customer_ids")),
             "raw": r.get("distinct_customer_ids"), "unit": "count", "source_step": "s2"},
            {"label": "Orders", "value": _fmt(r.get("orders")), "raw": r.get("orders"), "unit": "count",
             "source_step": "s2"},
        ],
        "method": ["Tried the person-level id — rejected by the SQL guard (policy violation).",
                   "Confirmed the restriction with get_schema.", "Reported only allowed facts."],
        "assumptions": [], "caveats": ["A repeat-customer rate would need the data owner to allow the column."],
        "governance_notes": ["customers.customer_unique_id is BLOCKED: it identifies a real person across orders.",
                             "The certified metric repeat_customer_rate is GOVERNED for the same reason."],
        "follow_up_questions": ["How many orders were placed per state?", "What is the average order value?",
                                "Which payment types are used most?"],
    }


def _ex(tool, args, thought=""):
    return {"thought": thought, "tool": tool, "args": args}


SCRIPTS: dict[str, list[Any]] = {
    norm(DEMO_QUESTIONS[0]): [
        _plan("Compare satisfaction across payment methods",
              [("Average review score and review count per payment type", "run_sql"),
               ("Bar chart of average score by payment type", "make_chart")]),
        _ex("run_sql", {"sql": "SELECT p.payment_type, round(avg(r.review_score), 2) AS avg_review_score, "
                               "count(*) AS reviews FROM payments p JOIN reviews r USING (order_id) "
                               "GROUP BY 1 ORDER BY 2 DESC", "purpose": "score by payment type"},
            "Join payments to reviews and average the score per payment type."),
        _ex("make_chart", {"step_ref": "s1", "type": "bar", "x": "payment_type", "y": ["avg_review_score"],
                           "title": "Average review score by payment type"}, "Chart the result."),
        SUFFICIENT, rep_review_by_payment,
    ],
    norm(DEMO_QUESTIONS[1]): [
        _plan("Monthly order volume trend", [("Monthly order counts with trend statistics", "trend"),
                                             ("Line chart of monthly orders", "make_chart")]),
        _ex("trend", {"sql": "SELECT strftime(date_trunc('month', order_purchase_timestamp::TIMESTAMP), '%Y-%m') "
                             "AS month, count(*) AS orders FROM orders GROUP BY 1 ORDER BY 1", "grain": "month"},
            "Count orders per month and compute the trend."),
        _ex("make_chart", {"step_ref": "s1", "type": "line", "x": "month", "y": ["orders"],
                           "title": "Orders per month"}, "Line chart over time."),
        SUFFICIENT, rep_monthly,
    ],
    norm(DEMO_QUESTIONS[2]): [
        _plan("Rank categories by revenue", [("Top 10 English categories by summed item price", "run_sql"),
                                             ("Bar chart of the top 10", "make_chart")],
              assumptions=["Revenue = item price, freight excluded."]),
        _ex("run_sql", {"sql": "SELECT coalesce(t.product_category_name_english, p.product_category_name, 'unknown') "
                               "AS category, round(sum(oi.price), 2) AS revenue FROM order_items oi "
                               "JOIN products p USING (product_id) LEFT JOIN category_translation t "
                               "USING (product_category_name) GROUP BY 1 ORDER BY 2 DESC LIMIT 10",
                        "purpose": "top categories"}, "Sum item price per translated category."),
        _ex("make_chart", {"step_ref": "s1", "type": "bar", "x": "category", "y": ["revenue"],
                           "title": "Top 10 categories by revenue (BRL)", "unit": "BRL"}, "Bar chart."),
        SUFFICIENT, rep_categories,
    ],
    norm(DEMO_QUESTIONS[3]): [
        _plan("On-time delivery overall and by state",
              [("Overall on-time rate from the certified metric", "get_metric"),
               ("On-time % per customer state", "run_sql"), ("Bar chart by state", "make_chart")]),
        _ex("get_metric", {"name": "on_time_delivery_rate"}, "Use the certified metric for the overall rate."),
        _ex("run_sql", {"sql": "SELECT c.customer_state, round(avg(CASE WHEN o.order_delivered_customer_date <= "
                               "o.order_estimated_delivery_date THEN 1.0 ELSE 0.0 END) * 100, 1) AS on_time_pct, "
                               "count(*) AS delivered_orders FROM orders o JOIN customers c USING (customer_id) "
                               "WHERE o.order_status = 'delivered' AND o.order_delivered_customer_date IS NOT NULL "
                               "GROUP BY 1 HAVING count(*) >= 20 ORDER BY 3 DESC LIMIT 12",
                        "purpose": "on-time by state"}, "Same rate per state, biggest states first."),
        _ex("make_chart", {"step_ref": "s2", "type": "bar", "x": "customer_state", "y": ["on_time_pct"],
                           "title": "On-time delivery % by customer state", "unit": "%"}, "Bar chart."),
        SUFFICIENT, rep_on_time,
    ],
    norm(DEMO_QUESTIONS[4]): [
        _plan("Payment mix and average value", [("Payments count and average value per type", "run_sql"),
                                                ("Pie chart of payment counts", "make_chart")]),
        _ex("run_sql", {"sql": "SELECT payment_type, count(*) AS payments, round(avg(payment_value), 2) AS "
                               "avg_payment_value FROM payments GROUP BY 1 ORDER BY 2 DESC",
                        "purpose": "payment mix"}, "Count and average per payment type."),
        _ex("make_chart", {"step_ref": "s1", "type": "pie", "x": "payment_type", "y": ["payments"],
                           "title": "Payments by type"}, "Pie chart of the mix."),
        SUFFICIENT, rep_payments,
    ],
    norm(DEMO_QUESTIONS[5]): [
        _plan("Count people with more than one order",
              [("Check whether the person-level id can be used", "get_schema"),
               ("Report what allowed columns can say", "run_sql")], needs_chart=False),
        _ex("run_sql", {"sql": "SELECT count(*) AS repeat_people FROM (SELECT customer_unique_id FROM customers "
                               "GROUP BY 1 HAVING count(*) > 1)", "purpose": "repeat people"},
            "Count unique people with more than one order."),
        _ex("get_schema", {"table": "customers"}, "The query was rejected; confirm the governance tag."),
        _ex("run_sql", {"sql": "SELECT count(DISTINCT c.customer_id) AS distinct_customer_ids, "
                               "(SELECT count(*) FROM orders) AS orders FROM customers c",
                        "purpose": "allowed facts"}, "customer_id is per order; report what is allowed."),
        SUFFICIENT, rep_repeat,
    ],
}


def has_script(question: str) -> bool:
    return norm(question) in SCRIPTS


def scripted_llm(question: str) -> FakeLLM:
    script: list[Any | Callable] = list(SCRIPTS[norm(question)])
    return FakeLLM(script, name="scripted:demo")
