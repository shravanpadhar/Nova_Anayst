"""Run orchestration: choose the LLM, run the agent in a governed session, build + persist the run record."""
from __future__ import annotations

import hashlib
import logging
import uuid
from collections.abc import Callable
from datetime import datetime, timezone

from ..data import datasets
from ..data.semantic import metrics_card, schema_card
from ..db import repo
from ..errors import NovaError
from ..llm.gateway import LLMGateway
from . import demo_scripts
from .graph import AgentRunner
from .tools import ToolContext

log = logging.getLogger("nova.service")
Emit = Callable[[str, dict], None]


def cache_key(ds: dict, question: str, policy_version: int, recipe: list) -> str:
    raw = f"{ds.get('content_sha')}|{demo_scripts.norm(question)}|{policy_version}|{len(recipe)}|{hash(str(recipe))}"
    return hashlib.sha256(raw.encode()).hexdigest()[:32]


def choose_llm(ds: dict, question: str, byok: str | None):
    gw = LLMGateway(byok=byok)
    if byok or gw.configured():
        return gw, "live"
    if ds["source"] == "demo" and demo_scripts.has_script(question):
        return demo_scripts.scripted_llm(question), "scripted"
    raise NovaError("LLM_ALL_PROVIDERS_FAILED", "No AI provider is configured on this server.",
                    hint="Pick one of the suggested demo questions (they work without AI keys), or add your own free "
                         "Gemini key in Settings.")


def build_steps(observations: list[dict]) -> list[dict]:
    steps = []
    for o in observations:
        rows = o.get("rows") or []
        steps.append({
            "seq": o.get("seq"), "step_id": o.get("step_id"), "node": "executor", "tool": o["tool"],
            "args": o.get("args"), "thought": o.get("thought", ""), "sql": o.get("sql"), "ok": o["ok"],
            "row_count": o.get("row_count", 0), "columns": o.get("columns") or (list(rows[0].keys()) if rows else []),
            "preview": rows[:50], "policy_hit": o.get("policy_hit"), "error": o.get("error"),
            "error_code": o.get("error_code"), "ms": o.get("ms"), "result": o.get("result"),
        })
    return steps


def execute(ds: dict, question: str, ws_id: str | None, byok: str | None, emit: Emit, run_id: str) -> dict:
    """Run the agent end to end (synchronous). Emits SSE events through `emit`."""
    version, policy = datasets.policy_for(ds)
    recipe = repo.get_recipe(ds["id"])
    semantic = datasets.semantic_for(ds)
    llm, mode = choose_llm(ds, question, byok)
    started = datetime.now(timezone.utc)
    session = datasets.open_session(ds, policy, recipe)
    try:
        card = schema_card(session, policy, semantic)
        mcard = metrics_card(semantic)
        runner = AgentRunner(llm, ToolContext(session, semantic), emit)
        try:
            final = runner.run(question, card, mcard, ds["id"])
        except NovaError as e:
            if e.code == "LLM_ALL_PROVIDERS_FAILED" and mode == "live" and ds["source"] == "demo" \
                    and demo_scripts.has_script(question):
                emit("status", {"node": "fallback", "message": "Free AI quotas are used up — replaying the "
                                                               "scripted demo analysis on live data."})
                mode = "scripted"
                runner = AgentRunner(demo_scripts.scripted_llm(question), ToolContext(session, semantic), emit)
                final = runner.run(question, card, mcard, ds["id"])
            else:
                raise
    finally:
        session.close()
    report = final.get("report") or {}
    prov = report.get("provenance") or {}
    return {
        "id": run_id, "dataset_id": ds["id"], "dataset_name": ds["name"], "workspace_id": ws_id,
        "question": question, "status": "done", "mode": mode, "plan": final.get("plan"), "report": report,
        "charts": final.get("charts", []), "steps": build_steps(final.get("observations", [])),
        "critic": final.get("critic"), "usage": final.get("usage", {}),
        "verified_numbers": prov.get("verified"), "total_numbers": prov.get("total"),
        "latency_ms": final.get("latency_ms"), "policy_version": version,
        "cache_key": cache_key(ds, question, version, recipe), "created_at": started.isoformat(),
    }


def new_run_id() -> str:
    return str(uuid.uuid4())
