"""Frozen snapshots for share links: no DuckDB or LLM needed to view."""
from __future__ import annotations


def run_snapshot(run: dict) -> dict:
    return {
        "question": run["question"], "report": run.get("report"), "charts": run.get("charts", []),
        "steps": [{k: s.get(k) for k in ("seq", "step_id", "tool", "thought", "sql", "row_count", "policy_hit",
                                         "error", "ms", "preview", "columns")} for s in run.get("steps", [])],
        "plan": run.get("plan"), "usage": {k: (run.get("usage") or {}).get(k) for k in ("llm_calls", "providers")},
        "dataset_name": run.get("dataset_name"), "created_at": run.get("created_at"), "mode": run.get("mode"),
    }


def dashboard_snapshot(dash: dict, dataset_name: str = "") -> dict:
    return {"title": dash["title"], "tiles": dash["tiles"], "layout": dash.get("layout", []),
            "dataset_name": dataset_name}
