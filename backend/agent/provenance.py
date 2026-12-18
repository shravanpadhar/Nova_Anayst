"""Number provenance: deterministic check that every reported number appears in a tool result."""
from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any

REL_TOL = 0.005
NUM_RE = re.compile(r"(?<![\w.,])[-+]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?\s?(?:%|k|K|M|bn)?(?!\w|[.,]\d)")


def flatten_numbers(obj: Any) -> Iterable[float]:
    if isinstance(obj, bool) or obj is None:
        return
    if isinstance(obj, (int, float)):
        yield float(obj)
    elif isinstance(obj, str):
        s = obj.strip().replace(",", "")
        if re.fullmatch(r"[-+]?\d+(\.\d+)?", s):
            yield float(s)
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from flatten_numbers(v)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            yield from flatten_numbers(v)


def close(a: float, b: float, rel: float = REL_TOL) -> bool:
    if a == b:
        return True
    if b == 0 or a == 0:
        return abs(a - b) < 1e-9
    return abs(a - b) / max(abs(a), abs(b)) <= rel


def matches(raw: float, value: float, unit: str | None = None) -> bool:
    if close(raw, value):
        return True
    if unit and unit.strip() in ("%", "percent", "pct"):
        return close(raw, value * 100) or close(raw / 100, value)
    # 0.912 reported as 91.2 (or the reverse) without a unit
    return close(raw, value * 100) or close(raw * 100, value)


def _round_matches(raw: float, values: list[float]) -> bool:
    """Accept sensible rounding of a result value (e.g. 4.0864 shown as 4.09 or 4.1)."""
    for v in values:
        for d in (0, 1, 2, 3):
            if round(v, d) == raw or round(v * 100, d) == raw:
                return True
    return False


def step_numbers(observations: list[dict]) -> dict[str, list[float]]:
    out: dict[str, list[float]] = {}
    for o in observations:
        if not o.get("ok"):
            continue
        nums = list(flatten_numbers(o.get("rows") or [])) + list(flatten_numbers(o.get("result") or {}))
        out.setdefault(o.get("step_id") or "", []).extend(nums)
    return out


def parse_number(text: str) -> float | None:
    t = text.strip().replace(",", "")
    mult = 1.0
    if t.endswith("%"):
        t = t[:-1]
    for suf, m in (("bn", 1e9), ("M", 1e6), ("k", 1e3), ("K", 1e3)):
        if t.endswith(suf):
            t, mult = t[: -len(suf)], m
    try:
        return float(t.strip()) * mult
    except ValueError:
        return None


def verify(report: dict, observations: list[dict]) -> dict:
    """Mutates report.key_numbers[i].verified and adds report.provenance {verified, total, unverified_inline}."""
    by_step = step_numbers(observations)
    all_nums = [n for ns in by_step.values() for n in ns]
    verified = 0
    kn = report.get("key_numbers") or []
    for k in kn:
        raw = k.get("raw")
        if raw is None:
            raw = parse_number(str(k.get("value", "")))
        ok = False
        if isinstance(raw, (int, float)):
            cited = by_step.get(k.get("source_step") or "", [])
            ok = any(matches(float(raw), v, k.get("unit")) for v in cited) or _round_matches(float(raw), cited)
            if not ok:
                hit = next((s for s, ns in by_step.items()
                            if any(matches(float(raw), v, k.get("unit")) for v in ns) or _round_matches(float(raw), ns)),
                           None)
                if hit:
                    ok = True
                    k["matched_step"] = hit
        k["verified"] = bool(ok)
        verified += ok
    known_raw = [float(k["raw"]) for k in kn if isinstance(k.get("raw"), (int, float))]
    inline = []
    for m in NUM_RE.finditer(report.get("answer_markdown") or ""):
        token = m.group(0).strip()
        val = parse_number(token)
        if val is None:
            continue
        if float(val).is_integer() and (abs(val) <= 10 or 1900 <= val <= 2100):
            continue  # small counts like "top 3" and years are not checked
        if any(matches(val, r) for r in known_raw):
            continue
        if any(matches(val, v) for v in all_nums) or _round_matches(val, all_nums):
            continue
        inline.append(token)
    report["provenance"] = {"verified": verified, "total": len(kn), "unverified_inline": sorted(set(inline))[:10]}
    return report["provenance"]
