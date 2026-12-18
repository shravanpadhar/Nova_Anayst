"""BI pack: zip of governed, cleaned tables as CSV + data dictionary + metric definitions + README (Power BI/Tableau)."""
from __future__ import annotations

import csv
import io
import zipfile

from ..data.governance import q
from ..data.semantic import Semantic
from ..data.session import DataSession
from ..errors import NovaError

MAX_BYTES = int(4.3 * 1024 * 1024)  # keep the response under Vercel's 4.5 MB limit
FORMULA_PREFIX = ("=", "+", "-", "@", "\t", "\r")


def safe_cell(v) -> str:
    """Neutralise CSV formula injection."""
    if v is None:
        return ""
    s = str(v)
    if s.startswith(FORMULA_PREFIX) and not _is_number(s):
        return "'" + s
    return s


def _is_number(s: str) -> bool:
    try:
        float(s)
        return True
    except ValueError:
        return False


README = """Nova Analyst — BI pack
======================

Contents
- One CSV per table (cleaned with the approved recipe; governed: BLOCKED columns are removed and MASKED columns
  are shown as [REDACTED]).
- data_dictionary.csv — every column with its type and governance tag.
- metrics.md — certified metric definitions (SQL) to recreate as measures.

Power BI Desktop: Home → Get data → Text/CSV → pick each table CSV → Load. Create relationships in Model view
(e.g. orders.order_id → order_items.order_id). Recreate metrics from metrics.md as DAX measures.

Tableau (Public or Desktop): Connect → Text file → pick a CSV, then drag the other CSVs onto the canvas to relate
them on their id columns. Recreate metrics as calculated fields.
"""


def build(s: DataSession, semantic: Semantic, dataset_name: str) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        dd = io.StringIO()
        w = csv.writer(dd)
        w.writerow(["table", "column", "type", "governance", "reason", "description"])
        for table, cols in s.columns.items():
            for c in cols:
                act = s.policy.action(table, c)
                w.writerow([table, c, s.types[table][c], act, s.policy.reason(table, c),
                            semantic.tables.get(table, "")])
        z.writestr("data_dictionary.csv", dd.getvalue())
        mt = [f"# Metrics — {dataset_name}", ""]
        for name, m in semantic.metrics.items():
            mt += [f"## {name}{' (GOVERNED)' if m.governed else ''}", m.description, "", "```sql", m.sql, "```", ""]
        z.writestr("metrics.md", "\n".join(mt))
        z.writestr("README.txt", README)
        for table in s.columns:
            cols = s.governed_columns(table)
            out = io.StringIO()
            w = csv.writer(out)
            w.writerow(cols)
            cur = s.con.execute(f"SELECT {', '.join(q(c) for c in cols)} FROM main.{q(table)}")
            while True:
                chunk = cur.fetchmany(5000)
                if not chunk:
                    break
                w.writerows([[safe_cell(v) for v in r] for r in chunk])
                if out.tell() > MAX_BYTES * 3:
                    break
            z.writestr(f"{table}.csv", out.getvalue())
            if buf.tell() > MAX_BYTES:
                raise NovaError("UPLOAD_TOO_LARGE",
                                "The BI pack is larger than 4.5 MB, the limit for one download on the free tier.",
                                hint="Export individual query results as CSV/Excel from the Ask tab instead.")
    data = buf.getvalue()
    if len(data) > MAX_BYTES:
        raise NovaError("UPLOAD_TOO_LARGE", "The BI pack is larger than 4.5 MB.",
                        hint="Export individual query results as CSV/Excel from the Ask tab instead.")
    return data
