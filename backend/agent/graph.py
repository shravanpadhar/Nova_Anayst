"""LangGraph agent: planner → executor ⇄ observe → critic → reporter → provenance.

Caps: 6 tool calls, 2 critic loops, 10 LLM calls (planner 1, executor ≤ 6, critic ≤ 2, reporter 1).
The old v1 "Observer" LLM node is replaced by deterministic Python summaries (compact observations).
"""
from __future__ import annotations

import json
import logging
import time
from collections.abc import Callable
from typing import Any

from langgraph.graph import END, START, StateGraph

from ..errors import NovaError
from ..llm.prompting import render
from . import provenance
from .charts import build_chart
from .state import AgentState, CriticVerdict, ExecutorAction, Plan, PlanStep, Report
from .tools import ToolContext, compact, run_tool, tool_specs

log = logging.getLogger("nova.agent")

MAX_TOOL_CALLS = 6
MAX_CRITIC_LOOPS = 2
MAX_LLM_CALLS = 10

Emit = Callable[[str, dict], None]


class AgentRunner:
    def __init__(self, llm: Any, ctx: ToolContext, emit: Emit | None = None):
        self.llm = llm
        self.ctx = ctx
        self.emit: Emit = emit or (lambda e, d: None)
        self.usages: list[dict] = []
        self.step_fails: dict[str, int] = {}
        self.emitted_charts: set[str] = set()
        self.graph = self._build()

    # ------------------------------------------------------------------ llm helper
    def _llm(self, state: AgentState, tier: str, node: str, system: str, user: str, schema):
        if state.get("llm_calls", 0) >= MAX_LLM_CALLS:
            raise NovaError("RUN_STEP_CAP", "LLM call cap reached.")
        state["llm_calls"] = state.get("llm_calls", 0) + 1
        out, usage = self.llm.complete_json(tier, system, user, schema, node=node, ctx=dict(state))
        usage = {**usage, "node": node}
        self.usages.append(usage)
        self.emit("status", {"node": node, "provider": usage.get("provider"), "model": usage.get("model")})
        return out

    def _next_seq(self, state: AgentState) -> int:
        state["seq"] = state.get("seq", 0) + 1
        return state["seq"]

    # ------------------------------------------------------------------ nodes
    def planner(self, state: AgentState) -> AgentState:
        self.emit("step_started", {"seq": 0, "node": "planner"})
        user = f"QUESTION: {state['question']}\nSCHEMA CARD:\n{state['schema_card']}\nCERTIFIED METRICS:\n{state['metrics']}"
        plan: Plan = self._llm(state, "smart", "planner", render("planner"), user, Plan)
        for i, s in enumerate(plan.steps):
            s.id = f"s{i + 1}"
        self.emit("plan", {"steps": [s.model_dump() for s in plan.steps], "intent": plan.intent,
                           "assumptions": plan.assumptions, "needs_chart": plan.needs_chart,
                           "unanswerable_reason": plan.unanswerable_reason})
        return {**state, "plan": plan.model_dump(), "step_idx": 0}

    def executor(self, state: AgentState) -> AgentState:
        plan = Plan(**state["plan"])
        step = plan.steps[state["step_idx"]]
        observations = list(state.get("observations", []))
        recent = [compact(o) for o in observations[-3:]]
        remaining = MAX_TOOL_CALLS - state.get("tool_calls", 0)
        user = (f"QUESTION: {state['question']}\nPLAN: {json.dumps([s.model_dump() for s in plan.steps])}\n"
                f"CURRENT STEP: {step.id} — {step.goal} (hint: {step.tool_hint})\n"
                f"SCHEMA CARD:\n{state['schema_card']}\n"
                f"RECENT OBSERVATIONS: {json.dumps(recent, default=str)[:6000]}\n"
                f"REMAINING TOOL CALLS: {remaining}")
        action: ExecutorAction = self._llm(state, "fast", "executor", render("executor", tool_specs=tool_specs()),
                                           user, ExecutorAction)
        state["executor_calls"] = state.get("executor_calls", 0) + 1
        if action.tool == "step_done":
            return {**state, "step_idx": state["step_idx"] + 1}
        seq = self._next_seq(state)
        self.emit("tool_call", {"seq": seq, "step_id": step.id, "tool": action.tool, "args": action.args,
                                "sql": action.args.get("sql"), "thought": action.thought})
        obs = run_tool(self.ctx, action.tool, action.args, step.id)
        obs["seq"] = seq
        obs["thought"] = action.thought
        observations.append(obs)
        self.emit("tool_result", {
            "seq": seq, "step_id": step.id, "tool": action.tool, "ok": obs["ok"], "row_count": obs["row_count"],
            "columns": obs["columns"] or (list(obs["rows"][0].keys()) if obs["rows"] else []),
            "preview": obs["rows"][:20], "ms": obs["ms"], "policy_hit": obs["policy_hit"], "error": obs["error"],
            "error_code": obs["error_code"], "sql": obs.get("sql"), "result": obs.get("result"),
        })
        self._emit_new_charts()
        step_idx = state["step_idx"]
        if obs["ok"]:
            step_idx += 1
        else:
            self.step_fails[step.id] = self.step_fails.get(step.id, 0) + 1
            if self.step_fails[step.id] >= 2:
                step_idx += 1
        return {**state, "observations": observations, "tool_calls": state.get("tool_calls", 0) + 1,
                "step_idx": step_idx}

    def critic(self, state: AgentState) -> AgentState:
        self.emit("step_started", {"seq": state.get("seq", 0), "node": "critic"})
        plan = Plan(**state["plan"])
        obs = state.get("observations", [])
        verdict = CriticVerdict(verdict="sufficient")
        if state.get("llm_calls", 0) < MAX_LLM_CALLS - 1 and obs:
            user = (f"QUESTION: {state['question']}\nNEEDS CHART: {plan.needs_chart}\n"
                    f"CHARTS MADE: {len(self.ctx.charts)}\n"
                    f"OBSERVATIONS: {json.dumps([compact(o) for o in obs], default=str)[:9000]}")
            try:
                verdict = self._llm(state, "smart", "critic", render("critic"), user, CriticVerdict)
            except NovaError as e:
                if e.code != "LLM_ALL_PROVIDERS_FAILED":
                    raise
                verdict = CriticVerdict(verdict="sufficient", gaps=["critic unavailable"])
        # code backstop: a requested chart must exist
        chartable = [o for o in obs if o["ok"] and o["row_count"] >= 2 and o["tool"] != "make_chart"]
        if plan.needs_chart and not self.ctx.charts and chartable:
            ref = chartable[-1]["step_id"]
            verdict = CriticVerdict(verdict="gap", gaps=[*verdict.gaps, "A chart was requested but none exists."],
                                    suggested_step={"goal": f"Make a chart of the results of step {ref}",
                                                    "tool_hint": "make_chart"})
        self.emit("critic", {"verdict": verdict.verdict, "gaps": verdict.gaps,
                             "suggested_step": verdict.suggested_step.model_dump() if verdict.suggested_step else None})
        return {**state, "critic": verdict.model_dump()}

    def reporter(self, state: AgentState) -> AgentState:
        self.emit("step_started", {"seq": state.get("seq", 0), "node": "reporter"})
        plan = Plan(**state["plan"])
        obs = state.get("observations", [])
        if plan.needs_chart and not self.ctx.charts:
            self._auto_chart(obs, state["question"])
        hits = sorted({h for o in obs for h in str(o.get("policy_hit") or "").split(",") if h})
        user = (f"QUESTION: {state['question']}\nPLAN: {json.dumps(state['plan'], default=str)}\n"
                f"OBSERVATIONS: {json.dumps([compact(o) for o in obs], default=str)[:12000]}\n"
                f"CHARTS: {json.dumps([{'id': c['id'], 'title': c['title'], 'type': c['type']} for c in self.ctx.charts])}\n"
                f"GOVERNANCE EVENTS: {hits or 'none'}\n"
                f"RESTRICTED COLUMNS: {[f'{c.table}.{c.column} ({c.action})' for c in self.ctx.session.policy.restricted()]}")
        try:
            report: Report = self._llm(state, "smart", "reporter", render("reporter"), user, Report)
            rep = report.model_dump()
        except NovaError as e:
            if e.code not in ("LLM_ALL_PROVIDERS_FAILED", "RUN_STEP_CAP", "LLM_BAD_OUTPUT"):
                raise
            rep = fallback_report(state["question"], plan, obs)
        if plan.unanswerable_reason and not obs:
            rep.setdefault("caveats", []).append(plan.unanswerable_reason)
        for h in hits:
            if h.startswith("blocked:") and not any(h.split(":", 1)[1] in g for g in rep.get("governance_notes", [])):
                rep.setdefault("governance_notes", []).append(
                    f"{h.split(':', 1)[1]} is BLOCKED by policy, so it was not used in this answer.")
        provenance.verify(rep, obs)
        self._emit_new_charts()
        self.emit("report", {"report": rep})
        return {**state, "report": rep, "charts": list(self.ctx.charts)}

    # ------------------------------------------------------------------ routing
    def route_after_planner(self, state: AgentState) -> str:
        return "executor" if Plan(**state["plan"]).steps else "reporter"

    def route_after_executor(self, state: AgentState) -> str:
        if (state.get("tool_calls", 0) >= MAX_TOOL_CALLS or state.get("executor_calls", 0) >= MAX_TOOL_CALLS + 2
                or state.get("llm_calls", 0) >= MAX_LLM_CALLS - 2):
            return "critic"
        if state["step_idx"] >= len(state["plan"]["steps"]):
            return "critic"
        return "executor"

    def route_after_critic(self, state: AgentState) -> str:
        c = state.get("critic") or {}
        if (c.get("verdict") == "gap" and state.get("critic_loops", 0) < MAX_CRITIC_LOOPS
                and state.get("tool_calls", 0) < MAX_TOOL_CALLS and state.get("llm_calls", 0) < MAX_LLM_CALLS - 2):
            return "replan"
        return "reporter"

    def replan(self, state: AgentState) -> AgentState:
        plan = Plan(**state["plan"])
        sug = (state.get("critic") or {}).get("suggested_step") or {"goal": "; ".join(state["critic"]["gaps"]),
                                                                     "tool_hint": "run_sql"}
        new = PlanStep(id=f"s{len(plan.steps) + 1}", goal=sug["goal"], tool_hint=sug.get("tool_hint", "run_sql"))
        steps = [*plan.steps, new]
        data = {**plan.model_dump(), "steps": [s.model_dump() for s in steps]}
        self.emit("plan", {"steps": data["steps"], "intent": plan.intent, "assumptions": plan.assumptions,
                           "needs_chart": plan.needs_chart, "revised": True})
        return {**state, "plan": data, "step_idx": len(steps) - 1, "critic_loops": state.get("critic_loops", 0) + 1}

    # ------------------------------------------------------------------ helpers
    def _emit_new_charts(self) -> None:
        for c in self.ctx.charts:
            if c["id"] not in self.emitted_charts:
                self.emitted_charts.add(c["id"])
                self.emit("chart", {"spec": c})

    def _auto_chart(self, obs: list[dict], question: str) -> None:
        for o in reversed(obs):
            if not o["ok"] or o["row_count"] < 2 or not o["rows"]:
                continue
            cols = list(o["rows"][0].keys())
            nums = [c for c in cols if all(isinstance(r.get(c), (int, float)) for r in o["rows"] if r.get(c) is not None)]
            labels = [c for c in cols if c not in nums]
            if not nums:
                continue
            x = labels[0] if labels else cols[0]
            y = [c for c in nums if c != x][:1]
            if not y:
                continue
            kind = "line" if any(k in x.lower() for k in ("month", "date", "day", "week", "year", "period")) else "bar"
            try:
                spec = build_chart(o["rows"], kind, x, y, question[:80])
            except ValueError:
                continue
            spec.id = f"chart{len(self.ctx.charts) + 1}"
            spec.source_step = o["step_id"]
            spec.sql = o.get("sql")
            self.ctx.charts.append(spec.model_dump())
            return

    def _build(self):
        g = StateGraph(AgentState)
        g.add_node("planner", self.planner)
        g.add_node("executor", self.executor)
        g.add_node("critic", self.critic)
        g.add_node("replan", self.replan)
        g.add_node("reporter", self.reporter)
        g.add_edge(START, "planner")
        g.add_conditional_edges("planner", self.route_after_planner, {"executor": "executor", "reporter": "reporter"})
        g.add_conditional_edges("executor", self.route_after_executor, {"executor": "executor", "critic": "critic"})
        g.add_conditional_edges("critic", self.route_after_critic, {"replan": "replan", "reporter": "reporter"})
        g.add_edge("replan", "executor")
        g.add_edge("reporter", END)
        return g.compile()

    # ------------------------------------------------------------------ run
    def run(self, question: str, schema_card: str, metrics: str, dataset_id: str = "") -> dict:
        start = time.perf_counter()
        init: AgentState = {"question": question, "dataset_id": dataset_id, "schema_card": schema_card,
                            "metrics": metrics, "step_idx": 0, "tool_calls": 0, "executor_calls": 0,
                            "observations": [], "critic_loops": 0, "charts": [], "errors": [], "llm_calls": 0,
                            "seq": 0}
        final = self.graph.invoke(init, config={"recursion_limit": 60})
        for c in self.ctx.charts:  # attach SQL of the source step to each chart (provenance + notebook export)
            if not c.get("sql"):
                src = next((o for o in final.get("observations", []) if o["step_id"] == c.get("source_step")
                            and o.get("sql")), None)
                c["sql"] = src["sql"] if src else None
        final["charts"] = list(self.ctx.charts)
        final["usage"] = self.usage_summary()
        final["latency_ms"] = int((time.perf_counter() - start) * 1000)
        return final

    def usage_summary(self) -> dict:
        providers = []
        for u in self.usages:
            tag = f"{u.get('provider')}:{u.get('model')}"
            if tag not in providers:
                providers.append(tag)
        return {"llm_calls": len(self.usages), "prompt_tokens": sum(u.get("prompt_tokens", 0) for u in self.usages),
                "completion_tokens": sum(u.get("completion_tokens", 0) for u in self.usages),
                "providers": providers, "calls": self.usages}


def fallback_report(question: str, plan: Plan, obs: list[dict]) -> dict:
    """Deterministic report when the reporter LLM is unavailable: lists results, numbers come straight from rows."""
    ok = [o for o in obs if o["ok"] and o["rows"]]
    key_numbers = []
    lines = []
    for o in ok[:3]:
        first = o["rows"][0]
        for k, v in first.items():
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                key_numbers.append({"label": k, "value": f"{v:,}", "raw": float(v), "unit": "",
                                    "source_step": o["step_id"]})
                break
        lines.append(f"- Step {o['step_id']}: {o['row_count']} rows; first row: "
                     + ", ".join(f"{k} = {v}" for k, v in list(first.items())[:4]))
    return {"headline": "Here are the results I found (the AI summary is unavailable right now).",
            "answer_markdown": "\n".join(lines) or "No results were produced.", "key_numbers": key_numbers,
            "method": [s.goal for s in plan.steps], "assumptions": plan.assumptions,
            "caveats": ["The written summary could not be generated; numbers are shown directly from the queries."],
            "governance_notes": [], "follow_up_questions": []}
