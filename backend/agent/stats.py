"""numpy-only statistics used by the agent tools (no pandas/scipy/statsmodels at runtime)."""
from __future__ import annotations

import math

import numpy as np


def _betacf(a: float, b: float, x: float) -> float:
    """Continued fraction for the incomplete beta function (Numerical Recipes)."""
    max_iter, eps, fpmin = 300, 3e-14, 1e-300
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c, d = 1.0, 1.0 - qab * x / qap
    d = 1.0 / (d if abs(d) > fpmin else fpmin)
    h = d
    for m in range(1, max_iter + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > fpmin else fpmin)
        c = 1.0 + aa / c
        c = c if abs(c) > fpmin else fpmin
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > fpmin else fpmin)
        c = 1.0 + aa / c
        c = c if abs(c) > fpmin else fpmin
        de = d * c
        h *= de
        if abs(de - 1.0) < eps:
            break
    return h


def betainc(a: float, b: float, x: float) -> float:
    """Regularized incomplete beta I_x(a, b)."""
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    lbeta = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log(1 - x)
    front = math.exp(lbeta)
    if x < (a + 1) / (a + b + 2):
        return front * _betacf(a, b, x) / a
    return 1.0 - front * _betacf(b, a, 1 - x) / b


def t_two_sided_p(t: float, df: float) -> float:
    if not math.isfinite(t) or df <= 0:
        return float("nan")
    return betainc(df / 2.0, 0.5, df / (df + t * t))


def welch_t(a: np.ndarray, b: np.ndarray) -> dict:
    a, b = np.asarray(a, float), np.asarray(b, float)
    a, b = a[~np.isnan(a)], b[~np.isnan(b)]
    if len(a) < 2 or len(b) < 2:
        return {"t": None, "df": None, "p_value": None}
    va, vb = a.var(ddof=1) / len(a), b.var(ddof=1) / len(b)
    if va + vb == 0:
        return {"t": None, "df": None, "p_value": None}
    t = (a.mean() - b.mean()) / math.sqrt(va + vb)
    df = (va + vb) ** 2 / (va ** 2 / (len(a) - 1) + vb ** 2 / (len(b) - 1))
    return {"t": round(float(t), 4), "df": round(float(df), 1), "p_value": round(float(t_two_sided_p(t, df)), 6)}


def pearson(matrix: np.ndarray, names: list[str]) -> dict:
    m = np.asarray(matrix, float)
    mask = ~np.isnan(m).any(axis=1)
    m = m[mask]
    if m.shape[0] < 3:
        return {"n": int(m.shape[0]), "matrix": None}
    with np.errstate(invalid="ignore", divide="ignore"):
        c = np.corrcoef(m, rowvar=False)
    c = np.atleast_2d(c)
    pairs = []
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            v = c[i, j]
            pairs.append({"a": names[i], "b": names[j], "r": None if np.isnan(v) else round(float(v), 4)})
    pairs.sort(key=lambda p: -abs(p["r"] or 0))
    return {"n": int(m.shape[0]), "pairs": pairs,
            "matrix": [[None if np.isnan(x) else round(float(x), 4) for x in row] for row in c]}


def trend(labels: list, values: np.ndarray) -> dict:
    y = np.asarray(values, float)
    if len(y) < 2:
        return {"points": len(y)}
    x = np.arange(len(y))
    slope, intercept = np.polyfit(x, y, 1)
    first, last = y[0], y[-1]
    pct = None if first == 0 else round(float((last - first) / abs(first) * 100), 2)
    ib, iw = int(np.nanargmax(y)), int(np.nanargmin(y))
    return {"points": len(y), "slope_per_period": round(float(slope), 4), "first": float(first), "last": float(last),
            "pct_change": pct, "best_period": str(labels[ib]), "best_value": float(y[ib]),
            "worst_period": str(labels[iw]), "worst_value": float(y[iw]),
            "direction": "up" if slope > 0 else ("down" if slope < 0 else "flat")}


def holt_forecast(values: np.ndarray, periods: int, alpha: float = 0.5, beta: float = 0.3) -> dict:
    y = np.asarray(values, float)
    periods = max(1, min(12, int(periods)))
    if len(y) < 3:
        return {"method": "simple statistical forecast (Holt linear trend)", "forecast": [], "note": "too few points"}
    level, tr = y[0], y[1] - y[0]
    fitted = []
    for v in y:
        fitted.append(level + tr)
        new_level = alpha * v + (1 - alpha) * (level + tr)
        tr = beta * (new_level - level) + (1 - beta) * tr
        level = new_level
    resid = y - np.array(fitted)
    sd = float(np.std(resid[1:], ddof=1)) if len(y) > 3 else float(np.std(resid))
    out = []
    for h in range(1, periods + 1):
        f = level + h * tr
        w = 1.96 * sd * math.sqrt(h)
        out.append({"step": h, "forecast": round(float(f), 2), "lower": round(float(f - w), 2),
                    "upper": round(float(f + w), 2)})
    seasonal = None
    if len(y) >= 24:
        seasonal = [round(float(v), 2) for v in y[-12:][:periods]]
    return {"method": "simple statistical forecast (Holt linear trend, 95% interval)", "forecast": out,
            "seasonal_naive": seasonal}


def robust_anomalies(labels: list, values: np.ndarray, threshold: float = 3.5) -> dict:
    y = np.asarray(values, float)
    med = float(np.nanmedian(y)) if len(y) else 0.0
    mad = float(np.nanmedian(np.abs(y - med))) if len(y) else 0.0
    if mad == 0:
        return {"median": med, "mad": 0.0, "anomalies": [], "note": "no variation (MAD = 0)"}
    z = 0.6745 * (y - med) / mad
    anomalies = [{"label": str(labels[i]), "value": float(y[i]), "robust_z": round(float(z[i]), 2)}
                 for i in range(len(y)) if abs(z[i]) > threshold]
    anomalies.sort(key=lambda a: -abs(a["robust_z"]))
    return {"median": med, "mad": mad, "threshold": threshold, "anomalies": anomalies[:20]}


def compare_groups(groups: dict[str, np.ndarray]) -> dict:
    stats = []
    for g, vals in groups.items():
        v = np.asarray(vals, float)
        v = v[~np.isnan(v)]
        if len(v):
            stats.append({"group": g, "n": int(len(v)), "mean": round(float(v.mean()), 4),
                          "median": round(float(np.median(v)), 4)})
    stats.sort(key=lambda s: -s["n"])
    test = None
    if len(stats) >= 2:
        a, b = stats[0]["group"], stats[1]["group"]
        test = {"groups": [a, b], **welch_t(groups[a], groups[b]), "test": "Welch t-test (two largest groups)"}
    return {"groups": stats[:30], "test": test}
