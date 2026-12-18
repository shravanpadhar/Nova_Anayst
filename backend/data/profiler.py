"""Column profiling + Data Quality Score (0-100) with reasons."""
from __future__ import annotations

import re

from .governance import q
from .session import DataSession, json_safe

NUMERIC = ("TINYINT", "SMALLINT", "INTEGER", "BIGINT", "HUGEINT", "UTINYINT", "USMALLINT", "UINTEGER", "UBIGINT",
           "FLOAT", "DOUBLE", "REAL", "DECIMAL")
TEMPORAL = ("DATE", "TIMESTAMP", "TIME")
# identifier-like text columns (leading zeros matter) are not "numbers stored as text"
CODE_LIKE = re.compile(r"(zip|postal|prefix|code|_id$|^id$|phone|mobile|cpf|cnpj|pin)")


def is_numeric(t: str) -> bool:
    return t.upper().startswith(NUMERIC)


def is_temporal(t: str) -> bool:
    return t.upper().startswith(TEMPORAL)


def profile_table(s: DataSession, table: str) -> dict:
    rows = s.row_count(table)
    cols_out = []
    dup = 0
    if rows:
        dup = int(s.internal(f"SELECT count(*) - (SELECT count(*) FROM (SELECT DISTINCT * FROM _raw.{q(table)})) "
                             f"FROM _raw.{q(table)}")[0][0])
    for col in s.columns[table]:
        ctype = s.types[table][col]
        act = s.policy.action(table, col)
        qc, qt = q(col), f"_raw.{q(table)}"
        nulls, distinct = s.internal(f"SELECT count(*) - count({qc}), approx_count_distinct({qc}) FROM {qt}")[0]
        c = {"name": col, "type": ctype, "governance": act, "null_count": int(nulls),
             "null_pct": round(100.0 * nulls / rows, 2) if rows else 0.0, "distinct": int(distinct or 0),
             "min": None, "max": None, "mean": None, "top_values": [], "outliers": 0, "histogram": [], "issues": []}
        hidden = act != "allow"
        if is_numeric(ctype) and rows:
            mn, mx, mean, q1, q3 = s.internal(
                f"SELECT min({qc}), max({qc}), avg({qc}), quantile_cont({qc}, 0.25), quantile_cont({qc}, 0.75) "
                f"FROM {qt}")[0]
            if not hidden:
                c.update(min=json_safe(mn), max=json_safe(mx), mean=round(float(mean), 4) if mean is not None else None)
            if q1 is not None and q3 is not None:
                iqr = float(q3) - float(q1)
                lo, hi = float(q1) - 1.5 * iqr, float(q3) + 1.5 * iqr
                c["outliers"] = int(s.internal(f"SELECT count(*) FROM {qt} WHERE {qc} < ? OR {qc} > ?", [lo, hi])[0][0])
                if not hidden and mn is not None and mx is not None and float(mx) > float(mn):
                    hist = s.internal(
                        f"SELECT least(floor(({qc} - ?) / ((? - ?) / 12.0)), 11)::INT b, count(*) FROM {qt} "
                        f"WHERE {qc} IS NOT NULL GROUP BY 1 ORDER BY 1", [float(mn), float(mx), float(mn)])
                    counts = dict((int(b), int(n)) for b, n in hist)
                    c["histogram"] = [counts.get(i, 0) for i in range(12)]
        elif is_temporal(ctype) and rows:
            mn, mx = s.internal(f"SELECT min({qc}), max({qc}) FROM {qt}")[0]
            if not hidden:
                c.update(min=json_safe(mn), max=json_safe(mx))
            bad = s.internal(f"SELECT count(*) FROM {qt} WHERE year({qc}) < 1900 OR {qc} > now() + INTERVAL 1 YEAR")
            if bad[0][0]:
                c["issues"].append(f"{bad[0][0]} suspicious dates")
        elif rows:
            if not hidden:
                top = s.internal(f"SELECT {qc}::VARCHAR, count(*) n FROM {qt} WHERE {qc} IS NOT NULL "
                                 f"GROUP BY 1 ORDER BY 2 DESC LIMIT 5")
                c["top_values"] = [{"value": str(v)[:60], "count": int(n)} for v, n in top]
            non_null = rows - nulls
            if non_null and "VARCHAR" in ctype.upper():
                num_like, date_like, padded = s.internal(
                    f"SELECT count(try_cast({qc} AS DOUBLE)), count(try_cast({qc} AS TIMESTAMP)), "
                    f"count(*) FILTER (WHERE {qc} <> trim({qc})) FROM {qt} WHERE {qc} IS NOT NULL")[0]
                if num_like >= 0.9 * non_null and distinct > 1 and not CODE_LIKE.search(col.lower()):
                    c["issues"].append("numbers stored as text")
                elif date_like >= 0.9 * non_null:
                    c["issues"].append("dates stored as text")
                if padded:
                    c["issues"].append(f"{padded} values with extra spaces")
                ci = s.internal(f"SELECT approx_count_distinct(lower(trim({qc}))) FROM {qt}")[0][0]
                if distinct and ci and distinct <= 200 and ci < distinct * 0.97:
                    c["issues"].append("inconsistent letter case")
        if rows and distinct == 1 and nulls < rows:
            c["issues"].append("constant column")
        if c["null_pct"] >= 50:
            c["issues"].append(f"{c['null_pct']:.0f}% missing")
        if rows and c["outliers"] > 0.01 * rows:
            c["issues"].append(f"{c['outliers']} outliers (IQR)")
        cols_out.append(c)
    return {"table": table, "row_count": rows, "column_count": len(cols_out), "duplicate_rows": dup,
            "columns": cols_out}


def quality_score(tables: list[dict]) -> dict:
    """100 − weighted penalties. Returns {score, reasons[] (worst first)}."""
    penalties: list[tuple[float, str]] = []
    all_cols = [(t["table"], c) for t in tables for c in t["columns"]]
    if not all_cols:
        return {"score": 100, "reasons": []}
    avg_null = sum(c["null_pct"] for _, c in all_cols) / len(all_cols)
    if avg_null > 0:
        penalties.append((min(25.0, avg_null * 0.8), f"Average {avg_null:.1f}% missing values across columns"))
    for t in tables:
        if t["row_count"] and t["duplicate_rows"]:
            pct = 100 * t["duplicate_rows"] / t["row_count"]
            penalties.append((min(15.0, 2 + pct), f"{t['duplicate_rows']} duplicate rows in {t['table']}"))
    for tname, c in all_cols:
        for issue in c["issues"]:
            if "stored as text" in issue:
                penalties.append((3.0, f"{tname}.{c['name']}: {issue}"))
            elif "outliers" in issue:
                penalties.append((2.0, f"{tname}.{c['name']}: {issue}"))
            elif issue == "constant column":
                penalties.append((2.0, f"{tname}.{c['name']} has a single value"))
            elif "suspicious dates" in issue:
                penalties.append((3.0, f"{tname}.{c['name']}: {issue}"))
            elif "extra spaces" in issue or "letter case" in issue:
                penalties.append((1.5, f"{tname}.{c['name']}: {issue}"))
    total = sum(p for p, _ in penalties)
    penalties.sort(key=lambda x: -x[0])
    return {"score": max(0, min(100, round(100 - total))),
            "reasons": [{"penalty": round(p, 1), "text": t} for p, t in penalties[:12]]}


def profile_dataset(s: DataSession) -> dict:
    tables = [profile_table(s, t) for t in s.columns]
    return {"tables": tables, "quality": quality_score(tables)}
