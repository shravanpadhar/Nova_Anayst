"""MCP stdio server exposing the same governed tools (list_tables, get_schema, run_sql) on the demo data.

Run locally:  python -m backend.mcp_server
Example MCP client config:
  {"mcpServers": {"nova-analyst": {"command": "<repo>/.venv/Scripts/python.exe",
                                   "args": ["-m", "backend.mcp_server"], "cwd": "<repo>"}}}
"""
from __future__ import annotations

import json

from mcp.server.mcpserver import MCPServer

from .agent.tools import ToolContext, run_tool
from .data import datasets

server = MCPServer(name="nova-analyst", title="Nova Analyst (governed)",
                   instructions="Read-only, governed SQL over the Olist demo dataset. BLOCKED columns are rejected; "
                                "MASKED columns return [REDACTED]. DuckDB SQL dialect.")
_ctx: ToolContext | None = None


def _context() -> ToolContext:
    global _ctx
    if _ctx is None:
        ds = datasets.demo_dataset()
        _ctx = ToolContext(datasets.open_session(ds), datasets.semantic_for(ds))
    return _ctx


def _call(tool: str, args: dict) -> str:
    obs = run_tool(_context(), tool, args, "mcp")
    out = {k: obs.get(k) for k in ("ok", "sql", "columns", "row_count", "truncated", "policy_hit", "error", "result")}
    out["rows"] = (obs.get("rows") or [])[:200]
    return json.dumps(out, default=str)


@server.tool(description="List tables in the governed demo dataset with row counts.")
def list_tables() -> str:
    return _call("list_tables", {})


@server.tool(description="Columns, types and governance tags (allow/mask/block) for one table.")
def get_schema(table: str) -> str:
    return _call("get_schema", {"table": table})


@server.tool(description="Run one read-only DuckDB SELECT through the governance guard (row cap, timeout).")
def run_sql(sql: str, purpose: str = "") -> str:
    return _call("run_sql", {"sql": sql, "purpose": purpose})


if __name__ == "__main__":
    server.run("stdio")
