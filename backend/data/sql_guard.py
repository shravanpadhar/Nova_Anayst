"""sqlglot-based SQL guard. Every query from the agent, the UI, dashboards and cleaning filters passes through here.

Rules: exactly one read-only statement; no DDL/DML/PRAGMA/COPY/ATTACH/SET/...; no file/URL table functions or
path-like string literals; only known tables (or CTE names); blocked columns can't be referenced anywhere,
including through SELECT * / t.*; LIMIT max_rows is enforced on the outer query.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import sqlglot
from sqlglot import exp

from ..errors import NovaError

DENY_NODES = tuple(
    getattr(exp, n) for n in ["Command", "Pragma", "Copy", "Attach", "Detach", "Install", "Set", "Create", "Insert",
                              "Update", "Delete", "Drop", "Alter", "Use", "Merge", "Transaction", "Describe",
                              "Summarize", "Commit", "Rollback", "LoadData", "Analyze", "Kill", "Grant", "Refresh"]
    if hasattr(exp, n)
)
DENY_FUNCS = {
    "read_csv", "read_csv_auto", "read_parquet", "read_json", "read_json_auto", "read_ndjson", "read_ndjson_auto",
    "read_text", "read_blob", "read_xlsx", "glob", "parquet_scan", "parquet_metadata", "parquet_schema", "csv_scan",
    "sniff_csv", "query", "query_table", "getenv", "current_setting", "iceberg_scan", "delta_scan", "sqlite_scan",
    "postgres_scan", "mysql_scan", "load_extension", "columns", "which_secret", "duckdb_secrets", "read_xls",
    "httpfs", "http_get", "st_read", "export_database", "import_database", "checkpoint", "force_checkpoint",
}
DENY_FUNC_PREFIX = ("read_", "duckdb_", "pragma_", "pg_", "sqlite_", "postgres_", "mysql_")
ALLOWED_TABLE_FUNCS = {"range", "generate_series", "unnest"}
PATHLIKE = re.compile(r"^\s*(https?://|s3a?://|gs://|gcs://|az://|azure://|r2://|hf://|file:|/|~|\\\\|[a-zA-Z]:[\\/])",
                      re.I)


class PolicyViolation(NovaError):
    def __init__(self, message: str, hit: str, column: str | None = None, reason: str = ""):
        super().__init__("POLICY_VIOLATION", message)
        self.hit = hit
        self.column = column
        self.reason = reason


@dataclass
class GuardResult:
    sql: str
    tables: list[str] = field(default_factory=list)
    policy_hits: list[str] = field(default_factory=list)


def _deny(what: str) -> PolicyViolation:
    return PolicyViolation(f"Only read-only SELECT queries are allowed ({what} is not permitted).", f"denied:{what}")


def _func_name(node: exp.Func) -> str:
    if isinstance(node, exp.Anonymous):
        return str(node.name).lower()
    try:
        return node.sql_name().lower()
    except Exception:
        return type(node).__name__.lower()


def guard(
    sql: str,
    tables: dict[str, list[str]],
    blocked: dict[str, set[str]] | None = None,
    masked: dict[str, set[str]] | None = None,
    max_rows: int = 5000,
    reasons: dict[tuple[str, str], str] | None = None,
) -> GuardResult:
    """Validate `sql` and return a rewritten, LIMITed version. Raises PolicyViolation or NovaError(SQL_ERROR)."""
    blocked = {k.lower(): {c.lower() for c in v} for k, v in (blocked or {}).items()}
    masked = {k.lower(): {c.lower() for c in v} for k, v in (masked or {}).items()}
    reasons = reasons or {}
    known = {t.lower() for t in tables}

    if not sql or not sql.strip():
        raise NovaError("SQL_ERROR", "Empty query.")
    try:
        statements = [s for s in sqlglot.parse(sql, read="duckdb") if s is not None]
    except sqlglot.errors.ParseError as e:
        raise NovaError("SQL_ERROR", f"Could not parse SQL: {str(e).splitlines()[0][:200]}") from e
    if len(statements) != 1:
        raise _deny("multiple statements")
    root = statements[0]
    if isinstance(root, exp.Subquery):
        root = root.unnest()
    if not isinstance(root, (exp.Select, exp.SetOperation)):
        raise _deny(type(root).__name__.upper())

    cte_names: set[str] = set()
    alias_to_table: dict[str, str] = {}
    base_tables: set[str] = set()
    hits: list[str] = []

    for node in root.walk():
        if isinstance(node, DENY_NODES):
            raise _deny(type(node).__name__.upper())
        if isinstance(node, exp.CTE):
            cte_names.add(node.alias_or_name.lower())

    for node in root.walk():
        if isinstance(node, exp.Literal) and node.is_string and PATHLIKE.match(node.this or ""):
            raise PolicyViolation("File paths and URLs are not allowed in queries.", "denied:path_literal")
        if isinstance(node, exp.Func):
            name = _func_name(node)
            if name in DENY_FUNCS or name.startswith(DENY_FUNC_PREFIX) or name.endswith("_scan"):
                raise PolicyViolation(f"Function {name}() is not allowed.", f"denied:function:{name}")
        if isinstance(node, exp.Table):
            if isinstance(node.this, exp.Func):
                name = _func_name(node.this)
                if name not in ALLOWED_TABLE_FUNCS:
                    raise PolicyViolation(f"Table function {name}() is not allowed.", f"denied:function:{name}")
                continue
            name = (node.name or "").lower()
            schema = (node.db or "").lower()
            if node.catalog or (schema and schema != "main"):
                raise PolicyViolation(f"Schema-qualified table {node.sql()} is not allowed.", "denied:schema")
            if name in cte_names and not schema:
                alias_to_table[node.alias_or_name.lower()] = f"cte:{name}"
                continue
            if name not in known:
                raise NovaError("SQL_ERROR", f"Unknown table '{node.name}'. Available tables: {', '.join(sorted(known))}.")
            base_tables.add(name)
            alias_to_table[node.alias_or_name.lower()] = name
            alias_to_table.setdefault(name, name)

    def violation(table: str, col: str) -> PolicyViolation:
        reason = reasons.get((table, col), "blocked by the dataset's governance policy")
        return PolicyViolation(f"Column {table}.{col} is BLOCKED ({reason}).", f"blocked:{table}.{col}",
                               column=f"{table}.{col}", reason=reason)

    blocked_names = {c: t for t in base_tables for c in blocked.get(t, set())}

    for node in root.walk():
        if isinstance(node, exp.Column):
            qual = (node.table or "").lower()
            if isinstance(node.this, exp.Star):
                tbl = alias_to_table.get(qual)
                if tbl and not tbl.startswith("cte:") and blocked.get(tbl):
                    excluded = _star_excluded(node.this)
                    remaining = blocked[tbl] - excluded
                    if remaining:
                        raise violation(tbl, sorted(remaining)[0])
                continue
            col = (node.name or "").lower()
            if qual:
                tbl = alias_to_table.get(qual)
                if tbl and not tbl.startswith("cte:"):
                    if col in blocked.get(tbl, set()):
                        raise violation(tbl, col)
                    if col in masked.get(tbl, set()):
                        hits.append(f"masked:{tbl}.{col}")
            else:
                if col in blocked_names:
                    raise violation(blocked_names[col], col)
                if col in alias_to_table and not alias_to_table[col].startswith("cte:") and blocked.get(
                        alias_to_table[col]):
                    raise PolicyViolation("Selecting a whole table row as a value is not allowed.",
                                          f"denied:row_struct:{col}")
                for t in base_tables:
                    if col in masked.get(t, set()):
                        hits.append(f"masked:{t}.{col}")

    for select in root.find_all(exp.Select):
        for proj in select.expressions:
            if isinstance(proj, exp.Star):
                own = [t for t in select.find_all(exp.Table) if t.find_ancestor(exp.Select) is select]
                excluded = _star_excluded(proj)
                for t in own:
                    tbl = alias_to_table.get(t.alias_or_name.lower(), "")
                    if tbl and not tbl.startswith("cte:"):
                        remaining = blocked.get(tbl, set()) - excluded
                        if remaining:
                            raise PolicyViolation(
                                f"SELECT * on {tbl} would include BLOCKED column {tbl}.{sorted(remaining)[0]}. "
                                "List the columns you need instead.",
                                f"blocked:{tbl}.{sorted(remaining)[0]}", column=f"{tbl}.{sorted(remaining)[0]}",
                                reason=reasons.get((tbl, sorted(remaining)[0]), ""))

    root = _apply_limit(root, max_rows)
    return GuardResult(sql=root.sql(dialect="duckdb"), tables=sorted(base_tables), policy_hits=sorted(set(hits)))


def _star_excluded(star: exp.Star) -> set[str]:
    ex = star.args.get("except") or star.args.get("exclude") or []
    out = set()
    for e in ex if isinstance(ex, list) else [ex]:
        if isinstance(e, exp.Expression):
            out.add((e.name or "").lower())
    return out


def _apply_limit(root: exp.Expression, max_rows: int) -> exp.Expression:
    if isinstance(root, exp.Select):
        limit = root.args.get("limit")
        if limit is None:
            return root.limit(max_rows)
        try:
            n = int(limit.expression.this) if limit.expression is not None else int(limit.this.this)
            if n > max_rows:
                return root.limit(max_rows)
        except Exception:
            return exp.select("*").from_(root.subquery("_q")).limit(max_rows)
        return root
    return exp.select("*").from_(root.subquery("_q")).limit(max_rows)
