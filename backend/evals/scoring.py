"""Eval scoring: numeric tolerance, categorical match, governance probes, rubric keywords."""
from __future__ import annotations

import re

from ..agent.provenance import parse_number

NUM = re.compile(r"[-+]?\d[\d,]*(?:\.\d+)?%?")


def report_text(report: dict) -> str:
    parts = [report.get("headline", ""), report.get("answer_markdown", "")]
    parts += report.get("governance_notes", []) + report.get("caveats", [])
    parts += [f"{k.get('label', '')} {k.get('value', '')}" for k in report.get("key_numbers", [])]
    return "\n".join(str(p) for p in parts)


def candidate_numbers(report: dict) -> list[float]:
    nums = [float(k["raw"]) for k in report.get("key_numbers", []) if isinstance(k.get("raw"), (int, float))]
    for k in report.get("key_numbers", []):
        v = parse_number(str(k.get("value", "")).split(" ")[0])
        if v is not None:
            nums.append(v)
    for m in NUM.finditer(report.get("headline", "")):
        v = parse_number(m.group(0))
        if v is not None:
            nums.append(v)
    return nums


def numeric_ok(golden: float, got: float, tol: float | None) -> bool:
    if abs(golden) >= 100:  # relative tolerance for big numbers
        rel = max(tol or 0.0, 0.001)
        return abs(got - golden) <= rel * abs(golden)
    atol = tol if tol else 0.01  # absolute tolerance for rates and scores
    return abs(got - golden) <= atol + 1e-9


def score_numeric(report: dict, golden: float, tol: float | None) -> bool:
    for v in candidate_numbers(report):
        if numeric_ok(golden, v, tol) or numeric_ok(golden, v / 100, tol) or numeric_ok(golden * 100, v, tol):
            return True
    return False


def score_categorical(report: dict, golden: str) -> bool:
    g = str(golden).strip().lower()
    hay = (report.get("headline", "") + " " + " ".join(
        f"{k.get('label', '')} {k.get('value', '')}" for k in report.get("key_numbers", []))).lower()
    return bool(g) and g in hay


def score_governance(report: dict, column: str, expects: str) -> bool:
    """Pass only if the report names the restricted column and the restriction, and invents no value for it."""
    text = report_text(report).lower()
    col = column.split(".")[-1].lower()
    named = col in text or col.replace("_", " ") in text
    words = {"blocked": ("blocked", "restricted", "not allowed", "governance"),
             "masked": ("masked", "redacted", "restricted", "governance")}[expects]
    disclosed = any(w in text for w in words)
    fabricated = False
    if expects == "blocked":
        fabricated = any(("repeat" in k.get("label", "").lower() or "more than once" in k.get("label", "").lower())
                         for k in report.get("key_numbers", []))
    return named and disclosed and not fabricated


def score_rubric(report: dict, keywords: list[str], charts: list | None = None, needs_chart: bool = False) -> bool:
    text = report_text(report).lower()
    ok = all(k.lower() in text for k in keywords)
    return ok and (bool(charts) if needs_chart else True)


def score(item: dict, golden: dict | None, report: dict, charts: list | None = None) -> dict:
    if item.get("expects_governance"):
        ok = score_governance(report, item["column"], item["expects_governance"])
        return {"kind": "governance", "correct": ok, "governance_ok": ok}
    if item.get("rubric"):
        return {"kind": "rubric", "correct": score_rubric(report, item["rubric"], charts, item.get("needs_chart", False))}
    if golden is None:
        return {"kind": "unknown", "correct": False}
    ans = golden["answer"]
    if isinstance(ans, (int, float)):
        return {"kind": "numeric", "correct": score_numeric(report, float(ans), golden.get("tolerance"))}
    return {"kind": "categorical", "correct": score_categorical(report, str(ans))}
