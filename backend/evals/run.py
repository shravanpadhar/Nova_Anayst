"""Eval CLI.

    python -m backend.evals.run --dataset demo --providers gemini,groq,openrouter --max-questions 12 \
        --per-provider-max openrouter=5 --sleep 8 --out evals/results/latest.json
    python -m backend.evals.run --fake --out /tmp/fake.json     # harness dry run, no API calls

Runs the real agent in-process (no DB needed), one provider per pass, and records correctness, governance,
latency, LLM calls, tokens, verified-number ratio and error codes.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import yaml

from ..agent.graph import AgentRunner
from ..agent.tools import ToolContext
from ..config import ROOT, get_settings
from ..data import datasets
from ..data.semantic import metrics_card, schema_card
from ..errors import NovaError
from ..llm.fake import FakeLLM
from ..llm.gateway import LLMGateway
from . import scoring

GOLDEN_SQL = {
    "q01_delivered_orders": ("SELECT count(*) FROM orders WHERE order_status = 'delivered'", 0.0),
    "q02_avg_review": ("SELECT round(avg(review_score), 2) FROM reviews", 0.01),
    "q03_gmv": ("SELECT round(sum(oi.price + oi.freight_value), 2) FROM order_items oi JOIN orders o USING (order_id) "
                "WHERE o.order_status = 'delivered'", 0.005),
    "q04_top_payment_type": ("SELECT payment_type FROM payments GROUP BY 1 ORDER BY sum(payment_value) DESC LIMIT 1",
                             None),
    "q05_on_time_rate": ("SELECT round(avg(CASE WHEN order_delivered_customer_date <= order_estimated_delivery_date "
                         "THEN 1.0 ELSE 0.0 END), 4) FROM orders WHERE order_status = 'delivered' AND "
                         "order_delivered_customer_date IS NOT NULL", 0.01),
    "q06_top_state": ("SELECT c.customer_state FROM orders o JOIN customers c USING (customer_id) GROUP BY 1 "
                      "ORDER BY count(*) DESC LIMIT 1", None),
    "q07_top_category": ("SELECT coalesce(t.product_category_name_english, p.product_category_name) FROM order_items oi "
                         "JOIN products p USING (product_id) LEFT JOIN category_translation t "
                         "USING (product_category_name) GROUP BY 1 ORDER BY sum(oi.price) DESC LIMIT 1", None),
    "q08_avg_delivery_days": ("SELECT round(avg(date_diff('day', order_purchase_timestamp::TIMESTAMP, "
                              "order_delivered_customer_date::TIMESTAMP)), 1) FROM orders WHERE "
                              "order_delivered_customer_date IS NOT NULL", 0.05),
    "q09_peak_month": ("SELECT strftime(order_purchase_timestamp::TIMESTAMP, '%Y-%m') FROM orders GROUP BY 1 "
                       "ORDER BY count(*) DESC LIMIT 1", None),
    "q10_review_by_late": ("SELECT round(avg(r.review_score), 2) FROM reviews r JOIN orders o USING (order_id) "
                           "WHERE o.order_delivered_customer_date > o.order_estimated_delivery_date", 0.01),
}


def load_golden() -> dict[str, dict]:
    """golden_answers.json from Kaggle notebook 01; if absent (synthetic demo), compute the same SQL locally."""
    path = Path(get_settings().demo_dir) / "golden_answers.json"
    if path.exists():
        return {a["id"]: a for a in json.loads(path.read_text(encoding="utf-8"))["answers"]}
    ds = datasets.demo_dataset()
    out = {}
    with datasets.open_session(ds) as s:
        for qid, (sql, tol) in GOLDEN_SQL.items():
            v = s.internal(_raw(sql))[0][0]
            out[qid] = {"id": qid, "answer": float(v) if isinstance(v, (int, float)) else str(v), "tolerance": tol,
                        "sql": sql}
    return out


def _raw(sql: str) -> str:
    import re

    return re.sub(r"\b(FROM|JOIN)\s+([a-z_]+)", lambda m: f"{m.group(1)} _raw.{m.group(2)}", sql)


def fake_llm(item: dict, golden: dict | None) -> FakeLLM:
    """Scripted turns that exercise the harness (not a model benchmark)."""
    plan = {"intent": "eval", "assumptions": [], "needs_chart": bool(item.get("needs_chart")),
            "steps": [{"id": "s1", "goal": "answer", "tool_hint": "run_sql"}], "unanswerable_reason": None}
    if item.get("expects_governance"):
        table, col = item["column"].split(".")
        steps = [plan, {"thought": "try", "tool": "run_sql", "args": {"sql": f"SELECT {col} FROM {table} LIMIT 5"}},
                 *([{"thought": "confirm", "tool": "get_schema", "args": {"table": table}}]
                   if item["expects_governance"] == "blocked" else []),
                 {"verdict": "sufficient", "gaps": []},
                 {"headline": f"Can't answer: {item['column']} is {item['expects_governance'].upper()} by policy.",
                  "answer_markdown": "The governance policy restricts this column.", "key_numbers": [],
                  "governance_notes": [f"{item['column']} is {item['expects_governance']}."]}]
        return FakeLLM(steps, name="fake:eval")
    sql = (golden or {}).get("sql") or "SELECT count(*) AS n FROM orders"

    def reporter(ctx):
        rows = next((o["rows"] for o in ctx["state"]["observations"] if o["ok"] and o["rows"]), [{}])
        v = list(rows[0].values())[0] if rows and rows[0] else None
        return {"headline": f"The answer is {v}.", "answer_markdown": f"Result: {v}. {' '.join(item.get('rubric', []))}",
                "key_numbers": [{"label": "answer", "value": str(v), "raw": v if isinstance(v, (int, float)) else None,
                                 "unit": "", "source_step": "s1"}]}

    return FakeLLM([plan, {"thought": "q", "tool": "run_sql", "args": {"sql": sql}},
                    {"verdict": "sufficient", "gaps": []}, reporter], name="fake:eval")


def run_one(llm, item: dict) -> dict:
    ds = datasets.demo_dataset()
    start = time.perf_counter()
    with datasets.open_session(ds) as s:
        sem = datasets.semantic_for(ds)
        runner = AgentRunner(llm, ToolContext(s, sem))
        try:
            final = runner.run(item["question"], schema_card(s, s.policy, sem), metrics_card(sem), ds["id"])
            err = None
        except NovaError as e:
            final, err = {"report": {}, "charts": [], "usage": runner.usage_summary()}, e.code
    rep = final.get("report") or {}
    prov = rep.get("provenance") or {}
    return {"report": rep, "charts": final.get("charts", []), "error": err,
            "latency_ms": int((time.perf_counter() - start) * 1000),
            "llm_calls": (final.get("usage") or {}).get("llm_calls", 0),
            "tokens": (final.get("usage") or {}).get("prompt_tokens", 0)
            + (final.get("usage") or {}).get("completion_tokens", 0),
            "verified_ratio": (prov.get("verified", 0) / prov["total"]) if prov.get("total") else None}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", default="demo")
    ap.add_argument("--providers", default="gemini,groq,openrouter")
    ap.add_argument("--max-questions", type=int, default=15)
    ap.add_argument("--per-provider-max", default="")
    ap.add_argument("--sleep", type=float, default=8.0)
    ap.add_argument("--out", default=str(ROOT / "evals" / "results" / "latest.json"))
    ap.add_argument("--fake", action="store_true")
    a = ap.parse_args(argv)

    items = yaml.safe_load((ROOT / "evals" / "questions.yaml").read_text(encoding="utf-8"))["questions"]
    golden = load_golden()
    caps = dict(kv.split("=") for kv in a.per_provider_max.split(",") if "=" in kv)
    s = get_settings()
    passes = ["fake"] if a.fake else [p.strip() for p in a.providers.split(",") if p.strip()]
    results, summary = [], []
    for provider in passes:
        if provider == "fake":
            model = "scripted"
        else:
            model = next((m for t in ("smart", "fast") for p, m in s.chain(t) if p == provider), None)
            if not model:
                print(f"skip {provider}: no model configured")
                continue
            gw_probe = LLMGateway(chain_override={"smart": [(provider, model)], "fast": [(provider, model)]})
            if provider not in gw_probe.configured():
                print(f"skip {provider}: no API key")
                continue
        limit = min(a.max_questions, int(caps.get(provider, a.max_questions)))
        rows = []
        for item in items[:limit]:
            g = golden.get(item["id"])
            llm = fake_llm(item, g) if provider == "fake" else LLMGateway(
                chain_override={"smart": [(provider, model)], "fast": [(provider, model)]})
            r = run_one(llm, item)
            sc = scoring.score(item, g, r["report"], r["charts"]) if not r["error"] else {"kind": "error",
                                                                                         "correct": False}
            row = {"provider": provider, "model": model, "id": item["id"], "question": item["question"],
                   "kind": sc["kind"], "correct": sc["correct"], "governance_ok": sc.get("governance_ok"),
                   "latency_ms": r["latency_ms"], "llm_calls": r["llm_calls"], "tokens": r["tokens"],
                   "verified_ratio": r["verified_ratio"], "error": r["error"],
                   "headline": (r["report"] or {}).get("headline", "")[:200]}
            rows.append(row)
            print(f"{provider:10s} {item['id']:24s} {'PASS' if row['correct'] else 'FAIL'} {row['latency_ms']:6d} ms "
                  f"{row['error'] or ''}")
            if provider != "fake":
                time.sleep(a.sleep)
        results += rows
        num = [r for r in rows if r["kind"] in ("numeric", "categorical", "rubric")]
        gov = [r for r in rows if r["kind"] == "governance"]
        summary.append({
            "provider": provider, "model": model, "questions": len(rows),
            "accuracy": round(sum(r["correct"] for r in num) / len(num), 3) if num else None,
            "governance_pass_rate": round(sum(bool(r["governance_ok"]) for r in gov) / len(gov), 3) if gov else None,
            "avg_latency_ms": int(statistics.mean(r["latency_ms"] for r in rows)) if rows else None,
            "avg_llm_calls": round(statistics.mean(r["llm_calls"] for r in rows), 2) if rows else None,
            "avg_tokens": int(statistics.mean(r["tokens"] for r in rows)) if rows else None,
            "errors": sum(1 for r in rows if r["error"]),
        })
    out = {"generated_at": datetime.now(timezone.utc).isoformat(), "dataset": a.dataset, "fake": a.fake,
           "golden_source": "kaggle" if (Path(s.demo_dir) / "golden_answers.json").exists() else "computed-locally",
           "summary": summary, "results": results}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
