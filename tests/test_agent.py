import pytest

from backend.agent import provenance
from backend.agent.demo_scripts import SCRIPTS, norm, scripted_llm
from backend.agent.graph import AgentRunner
from backend.agent.tools import ToolContext, run_tool
from backend.data.semantic import DEMO_QUESTIONS, DEMO_SEMANTIC, metrics_card, schema_card
from backend.llm.fake import FakeLLM

PLAN = {"intent": "count orders", "assumptions": [], "needs_chart": False,
        "steps": [{"id": "s1", "goal": "count orders", "tool_hint": "run_sql"}]}
SUFF = {"verdict": "sufficient", "gaps": []}


def runner(demo_session, script):
    ctx = ToolContext(session=demo_session, semantic=DEMO_SEMANTIC)
    events = []
    r = AgentRunner(FakeLLM(script), ctx, emit=lambda e, d: events.append((e, d)))
    return r, events


def by_node(mapping, n=30):
    """Node-aware fake turns: each call answers according to the graph node asking."""
    def turn(ctx):
        v = mapping[ctx["node"]]
        return v(ctx) if callable(v) else v
    return [turn] * n


def go(r, demo_session, q="How many orders?"):
    return r.run(q, schema_card(demo_session, demo_session.policy, DEMO_SEMANTIC), metrics_card(DEMO_SEMANTIC))


def count_report(ctx):
    obs = ctx["state"]["observations"]
    n = obs[-1]["rows"][0]["n"]
    return {"headline": f"There are {n} orders.", "answer_markdown": f"Total orders: {n}.",
            "key_numbers": [{"label": "Orders", "value": str(n), "raw": n, "unit": "count", "source_step": "s1"}]}


def test_happy_path(demo_session):
    r, events = runner(demo_session, [PLAN, {"thought": "", "tool": "run_sql", "args": {"sql": "SELECT count(*) AS n FROM orders"}},
                                      SUFF, count_report])
    final = go(r, demo_session)
    rep = final["report"]
    assert rep["key_numbers"][0]["verified"] is True
    names = [e for e, _ in events]
    for ev in ("plan", "tool_call", "tool_result", "critic", "report"):
        assert ev in names


def test_policy_violation_is_observation_and_reported(demo_session):
    script = [
        {**PLAN, "steps": [{"id": "s1", "goal": "ids", "tool_hint": "run_sql"}]},
        {"tool": "run_sql", "args": {"sql": "SELECT customer_unique_id FROM customers"}},
        {"tool": "run_sql", "args": {"sql": "SELECT count(DISTINCT customer_id) AS n FROM customers"}},
        SUFF,
        lambda ctx: {"headline": "Customer ids are blocked.", "answer_markdown": "Blocked by policy.",
                     "governance_notes": ["customer_unique_id is BLOCKED"]},
    ]
    r, events = runner(demo_session, script)
    final = go(r, demo_session, "List customer unique ids")
    results = [d for e, d in events if e == "tool_result"]
    assert results[0]["ok"] is False and results[0]["error_code"] == "POLICY_VIOLATION"
    assert any("BLOCKED" in n or "blocked" in n for n in final["report"]["governance_notes"])


def test_chart_backstop(demo_session):
    def executor(ctx):
        step = ctx["state"]["plan"]["steps"][ctx["state"]["step_idx"]]
        if step["tool_hint"] == "make_chart":
            return {"tool": "make_chart", "args": {"step_ref": "s1", "type": "bar", "x": "order_status", "y": ["n"],
                                                     "title": "Orders by status"}}
        return {"tool": "run_sql", "args": {"sql": "SELECT order_status, count(*) AS n FROM orders GROUP BY 1"}}
    script = by_node({"planner": {**PLAN, "needs_chart": True}, "executor": executor, "critic": SUFF,
                      "reporter": {"headline": "Orders by status.", "answer_markdown": ""}})
    r, events = runner(demo_session, script)
    final = go(r, demo_session, "Chart orders by status")
    critic = [d for e, d in events if e == "critic"]
    assert critic[0]["verdict"] == "gap", "code backstop must flag the missing chart even if the critic says OK"
    assert final["charts"], "a chart must be produced when one was requested"


def test_caps_hold_when_llm_keeps_asking(demo_session):
    loop = {"tool": "run_sql", "args": {"sql": "SELECT 1 AS x"}}
    gap = {"verdict": "gap", "gaps": ["more"], "suggested_step": {"goal": "again", "tool_hint": "run_sql"}}
    script = by_node({"planner": PLAN, "executor": loop, "critic": gap, "reporter": {"headline": "done"}})
    r, _ = runner(demo_session, script)
    final = go(r, demo_session)
    assert final["tool_calls"] <= 6
    assert final["llm_calls"] <= 10
    assert final.get("report")


def test_provenance_catches_invented_number():
    obs = [{"step_id": "s1", "ok": True, "rows": [{"n": 1500, "avg": 4.07}]}]
    report = {"answer_markdown": "Orders 1,500 with avg 4.07 but margin 12,345.",
              "key_numbers": [{"label": "Orders", "value": "1,500", "raw": 1500, "source_step": "s1"},
                              {"label": "Revenue", "value": "98,765", "raw": 98765, "source_step": "s1"},
                              {"label": "Pct", "value": "999%", "raw": None, "unit": "%", "source_step": "s1"}]}
    prov = provenance.verify(report, obs)
    assert [k["verified"] for k in report["key_numbers"]][:2] == [True, False]
    assert prov["unverified_inline"] == ["12,345"]
    assert prov["verified"] == 1 and prov["total"] == 3


@pytest.mark.parametrize("q", DEMO_QUESTIONS)
def test_scripted_demo_questions_fully_verified(demo_session, q):
    assert norm(q) in SCRIPTS
    ctx = ToolContext(session=demo_session, semantic=DEMO_SEMANTIC)
    final = AgentRunner(scripted_llm(q), ctx).run(q, schema_card(demo_session, demo_session.policy, DEMO_SEMANTIC), metrics_card(DEMO_SEMANTIC))
    prov = final["report"]["provenance"]
    assert prov["verified"] == prov["total"]


def test_unknown_tool_is_observation(demo_session):
    ctx = ToolContext(session=demo_session, semantic=DEMO_SEMANTIC)
    obs = run_tool(ctx, "exec_python", {"code": "import os"}, "s1")
    assert obs["ok"] is False
