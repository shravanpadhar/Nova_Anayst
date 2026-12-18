import ast
import secrets

import numpy as np

from backend.agent import stats
from backend.evals.scoring import score
from backend.exports import bi_pack


def test_stats_welch_and_trend():
    rng = np.random.default_rng(0)
    a, b = rng.normal(0, 1, 200), rng.normal(1, 1, 200)
    r = stats.welch_t(a, b)
    assert r["p_value"] < 0.001
    same = stats.welch_t(a, rng.normal(0, 1, 200))
    assert same["p_value"] > 0.01
    t = stats.trend(list(range(12)), np.arange(12, dtype=float) * 2 + 1)
    assert t["direction"] == "up" and abs(t["slope_per_period"] - 2) < 1e-6


def test_holt_and_anomalies():
    f = stats.holt_forecast(np.arange(24, dtype=float), 3)
    assert len(f["forecast"]) == 3
    vals = np.array([10.0, 11, 9, 12, 10, 8, 11, 10, 9, 12, 10, 11, 9, 10, 12, 8, 10, 11, 9, 10, 500.0])
    a = stats.robust_anomalies(list(range(21)), vals)
    assert a["anomalies"] and a["anomalies"][0]["label"] == "20"


def test_betainc_bounds():
    assert abs(stats.betainc(2, 3, 0) - 0) < 1e-12
    assert abs(stats.betainc(2, 3, 1) - 1) < 1e-12
    assert abs(stats.betainc(1, 1, 0.3) - 0.3) < 1e-9


def test_scoring():
    rep = {"headline": "Revenue was 13,591,643.70 BRL", "answer_markdown": "", "key_numbers": [{"raw": 13591643.7}]}
    assert score({"id": "x"}, {"answer": 13591644, "tolerance": 0.01}, rep)["correct"]
    assert not score({"id": "x"}, {"answer": 999, "tolerance": 0.01}, rep)["correct"]
    cat = {"headline": "health_beauty leads", "answer_markdown": "", "key_numbers": []}
    assert score({"id": "c"}, {"answer": "health_beauty"}, cat)["correct"]
    gov_ok = {"headline": "customer_unique_id is blocked by policy", "answer_markdown": "", "governance_notes": [
        "customer_unique_id is BLOCKED"], "key_numbers": []}
    assert score({"id": "g", "expects_governance": "blocked", "column": "customer_unique_id"}, None, gov_ok)["correct"]


def test_formula_injection_guard():
    for v in ("=HYPERLINK(1)", "+1+1", "-2+3", "@SUM(A1)"):
        assert bi_pack.safe_cell(v).startswith("'")
    assert bi_pack.safe_cell("-12.5") == "-12.5"


def test_share_token_entropy():
    tokens = {secrets.token_urlsafe(16) for _ in range(1000)}
    assert len(tokens) == 1000 and all(len(t) >= 21 for t in tokens)


def test_no_banned_runtime_deps():
    req = "\n".join(line for line in open("requirements.txt").read().lower().splitlines()
                    if line.strip() and not line.startswith("#"))
    for banned in ("pandas", "scipy", "sklearn", "scikit", "statsmodels", "torch"):
        assert banned not in req


def test_no_eval_or_exec_in_backend():
    import pathlib
    for p in pathlib.Path("backend").rglob("*.py"):
        tree = ast.parse(p.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in ("eval", "exec"):
                raise AssertionError(f"{p} calls {node.func.id}")
