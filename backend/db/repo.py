"""Small typed persistence helpers.

When DATABASE_URL is set everything goes to Neon Postgres. Otherwise an in-process memory store is used, so the
demo and local quick start work with no database (state is lost on restart, which is fine for local use).
"""
from __future__ import annotations

import json
import logging
import threading
from datetime import date, datetime, timedelta, timezone
from typing import Any

from . import pool

log = logging.getLogger("nova.repo")
_lock = threading.Lock()
_mem: dict[str, dict] = {
    "workspaces": {}, "datasets": {}, "policies": {}, "semantic": {}, "recipes": {}, "runs": {},
    "dashboards": {}, "share": {}, "usage": {},
}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(v: Any) -> Any:
    return v.isoformat() if isinstance(v, (datetime, date)) else v


def _j(v: Any) -> str:
    return json.dumps(v, default=str)


def reset_memory() -> None:
    """Tests only."""
    with _lock:
        for v in _mem.values():
            v.clear()


def _db_safe(fn):
    """DB errors are non-fatal for the core agent: log and fall back to memory."""

    def wrapper(*a, **kw):
        if not pool.enabled():
            return fn(*a, db=False, **kw)
        try:
            return fn(*a, db=True, **kw)
        except Exception as e:  # pragma: no cover - needs a real DB
            log.warning("DB_UNAVAILABLE in %s: %s: %s", fn.__name__, type(e).__name__, str(e).splitlines()[0][:200] if str(e) else "")
            return fn(*a, db=False, **kw)

    wrapper.__name__ = fn.__name__
    return wrapper


# ---------------------------------------------------------------- workspaces
@_db_safe
def touch_workspace(ws_id: str | None, db: bool = False) -> None:
    if not ws_id:
        return
    if db:
        with pool.connect() as c:
            c.execute(
                "INSERT INTO workspaces (id) VALUES (%s) ON CONFLICT (id) DO UPDATE SET last_seen_at = now()", [ws_id]
            )
    else:
        _mem["workspaces"][ws_id] = _now()


# ---------------------------------------------------------------- datasets
@_db_safe
def save_dataset(ds: dict, db: bool = False) -> dict:
    if db:
        with pool.connect() as c:
            if ds.get("workspace_id"):
                c.execute("INSERT INTO workspaces (id) VALUES (%s) ON CONFLICT DO NOTHING", [ds["workspace_id"]])
            c.execute(
                """INSERT INTO datasets (id, workspace_id, name, source, status, content_sha, expires_at, meta_json)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
                   ON CONFLICT (id) DO UPDATE SET name=EXCLUDED.name, status=EXCLUDED.status,
                     content_sha=EXCLUDED.content_sha, meta_json=EXCLUDED.meta_json""",
                [ds["id"], ds.get("workspace_id"), ds["name"], ds["source"], ds.get("status", "ready"),
                 ds.get("content_sha"), ds.get("expires_at"), _j(ds.get("meta", {}))],
            )
            c.execute("DELETE FROM dataset_tables WHERE dataset_id = %s", [ds["id"]])
            for t in ds.get("tables", []):
                c.execute(
                    """INSERT INTO dataset_tables (id, dataset_id, table_name, blob_url, file_format, row_count,
                       column_count, profile_json) VALUES (gen_random_uuid(),%s,%s,%s,%s,%s,%s,%s)""",
                    [ds["id"], t["table_name"], t.get("blob_url"), t.get("file_format", "parquet"),
                     t.get("row_count"), t.get("column_count"), _j(t.get("profile"))],
                )
    with _lock:
        _mem["datasets"][ds["id"]] = json.loads(_j(ds))
    return ds


@_db_safe
def get_dataset(ds_id: str, db: bool = False) -> dict | None:
    if db:
        with pool.connect() as c:
            row = c.execute("SELECT * FROM datasets WHERE id = %s", [ds_id]).fetchone()
            if not row:
                return None
            tables = c.execute(
                "SELECT * FROM dataset_tables WHERE dataset_id = %s ORDER BY table_name", [ds_id]
            ).fetchall()
        return {
            "id": str(row["id"]), "workspace_id": str(row["workspace_id"]) if row["workspace_id"] else None,
            "name": row["name"], "source": row["source"], "status": row["status"],
            "content_sha": row["content_sha"], "expires_at": _iso(row["expires_at"]),
            "created_at": _iso(row["created_at"]), "meta": row.get("meta_json") or {},
            "tables": [
                {"table_name": t["table_name"], "blob_url": t["blob_url"], "file_format": t["file_format"],
                 "row_count": t["row_count"], "column_count": t["column_count"], "profile": t["profile_json"]}
                for t in tables
            ],
        }
    return _mem["datasets"].get(ds_id)


@_db_safe
def list_datasets(ws_id: str | None, db: bool = False) -> list[dict]:
    if db:
        if not ws_id:
            return []
        with pool.connect() as c:
            rows = c.execute(
                "SELECT id FROM datasets WHERE workspace_id = %s AND status <> 'expired' ORDER BY created_at DESC",
                [ws_id],
            ).fetchall()
        return [d for d in (get_dataset(str(r["id"])) for r in rows) if d]
    return [d for d in _mem["datasets"].values() if ws_id and d.get("workspace_id") == ws_id]


@_db_safe
def delete_dataset(ds_id: str, db: bool = False) -> None:
    if db:
        with pool.connect() as c:
            c.execute("DELETE FROM datasets WHERE id = %s", [ds_id])
    with _lock:
        _mem["datasets"].pop(ds_id, None)
        for k in ("policies", "semantic", "recipes"):
            _mem[k].pop(ds_id, None)


# ---------------------------------------------------------------- policy / semantic / recipe
@_db_safe
def save_policy(ds_id: str, policy: dict, db: bool = False) -> int:
    if db:
        with pool.connect() as c:
            row = c.execute(
                "SELECT coalesce(max(version), 0) + 1 AS v FROM policies WHERE dataset_id = %s", [ds_id]
            ).fetchone()
            version = int(row["v"])
            c.execute("INSERT INTO policies (dataset_id, version, policy_json) VALUES (%s,%s,%s)",
                      [ds_id, version, _j(policy)])
        return version
    with _lock:
        prev = _mem["policies"].get(ds_id)
        version = (prev[0] + 1) if prev else 1
        _mem["policies"][ds_id] = (version, json.loads(_j(policy)))
    return version


@_db_safe
def get_policy(ds_id: str, db: bool = False) -> tuple[int, dict] | None:
    if db:
        with pool.connect() as c:
            row = c.execute(
                "SELECT version, policy_json FROM policies WHERE dataset_id = %s ORDER BY version DESC LIMIT 1",
                [ds_id],
            ).fetchone()
        return (row["version"], row["policy_json"]) if row else None
    return _mem["policies"].get(ds_id)


@_db_safe
def save_semantic(ds_id: str, semantic: dict, db: bool = False) -> None:
    if db:
        with pool.connect() as c:
            c.execute(
                """INSERT INTO semantic_layers (dataset_id, semantic_json) VALUES (%s,%s)
                   ON CONFLICT (dataset_id) DO UPDATE SET semantic_json = EXCLUDED.semantic_json, updated_at = now()""",
                [ds_id, _j(semantic)],
            )
        return
    _mem["semantic"][ds_id] = json.loads(_j(semantic))


@_db_safe
def get_semantic(ds_id: str, db: bool = False) -> dict | None:
    if db:
        with pool.connect() as c:
            row = c.execute("SELECT semantic_json FROM semantic_layers WHERE dataset_id = %s", [ds_id]).fetchone()
        return row["semantic_json"] if row else None
    return _mem["semantic"].get(ds_id)


@_db_safe
def save_recipe(ds_id: str, steps: list, db: bool = False) -> None:
    if db:
        with pool.connect() as c:
            c.execute(
                """INSERT INTO cleaning_recipes (dataset_id, steps_json) VALUES (%s,%s)
                   ON CONFLICT (dataset_id) DO UPDATE SET steps_json = EXCLUDED.steps_json, updated_at = now()""",
                [ds_id, _j(steps)],
            )
        return
    _mem["recipes"][ds_id] = json.loads(_j(steps))


@_db_safe
def get_recipe(ds_id: str, db: bool = False) -> list:
    if db:
        with pool.connect() as c:
            row = c.execute("SELECT steps_json FROM cleaning_recipes WHERE dataset_id = %s", [ds_id]).fetchone()
        return row["steps_json"] if row else []
    return _mem["recipes"].get(ds_id, [])


# ---------------------------------------------------------------- runs
@_db_safe
def save_run(run: dict, db: bool = False) -> None:
    if db:
        with pool.connect() as c:
            c.execute(
                """INSERT INTO runs (id, dataset_id, workspace_id, question, status, plan_json, report_json,
                     charts_json, verified_numbers, total_numbers, llm_calls, prompt_tokens, completion_tokens,
                     providers, latency_ms, error_code, cache_key)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                   ON CONFLICT (id) DO UPDATE SET status=EXCLUDED.status, report_json=EXCLUDED.report_json,
                     charts_json=EXCLUDED.charts_json, plan_json=EXCLUDED.plan_json""",
                [run["id"], run["dataset_id"], run.get("workspace_id"), run["question"], run["status"],
                 _j(run.get("plan")), _j(run.get("report")), _j(run.get("charts")),
                 run.get("verified_numbers"), run.get("total_numbers"), run.get("usage", {}).get("llm_calls"),
                 run.get("usage", {}).get("prompt_tokens"), run.get("usage", {}).get("completion_tokens"),
                 run.get("usage", {}).get("providers", []), run.get("latency_ms"), run.get("error_code"),
                 run.get("cache_key")],
            )
            c.execute("DELETE FROM run_steps WHERE run_id = %s", [run["id"]])
            for s in run.get("steps", []):
                c.execute(
                    """INSERT INTO run_steps (run_id, seq, node, tool, args_json, result_preview_json, row_count,
                       policy_hit, error, latency_ms) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                    [run["id"], s["seq"], s.get("node", "executor"), s.get("tool"), _j(s.get("args")),
                     _j(s.get("preview")), s.get("row_count"), s.get("policy_hit"), s.get("error"), s.get("ms")],
                )
            # full run (incl. audit + events) is also kept as part of report_json for replay
            c.execute("UPDATE runs SET report_json = %s WHERE id = %s", [_j({"_full": run}), run["id"]])
        return
    with _lock:
        _mem["runs"][run["id"]] = json.loads(_j(run))


@_db_safe
def get_run(run_id: str, db: bool = False) -> dict | None:
    if db:
        with pool.connect() as c:
            row = c.execute("SELECT report_json FROM runs WHERE id = %s", [run_id]).fetchone()
        if not row or not row["report_json"]:
            return None
        return row["report_json"].get("_full")
    return _mem["runs"].get(run_id)


@_db_safe
def find_cached_run(cache_key: str, db: bool = False) -> dict | None:
    if db:
        with pool.connect() as c:
            row = c.execute(
                "SELECT id FROM runs WHERE cache_key = %s AND status = 'done' ORDER BY created_at DESC LIMIT 1",
                [cache_key],
            ).fetchone()
        return get_run(str(row["id"])) if row else None
    for r in reversed(list(_mem["runs"].values())):
        if r.get("cache_key") == cache_key and r.get("status") == "done":
            return r
    return None


# ---------------------------------------------------------------- dashboards
@_db_safe
def save_dashboard(dash: dict, db: bool = False) -> dict:
    if db:
        with pool.connect() as c:
            c.execute(
                """INSERT INTO dashboards (id, dataset_id, workspace_id, title, layout_json, tiles_json)
                   VALUES (%s,%s,%s,%s,%s,%s)
                   ON CONFLICT (id) DO UPDATE SET title=EXCLUDED.title, layout_json=EXCLUDED.layout_json,
                     tiles_json=EXCLUDED.tiles_json, updated_at=now()""",
                [dash["id"], dash["dataset_id"], dash.get("workspace_id"), dash["title"],
                 _j(dash.get("layout", [])), _j(dash.get("tiles", []))],
            )
        return dash
    with _lock:
        _mem["dashboards"][dash["id"]] = json.loads(_j(dash))
    return dash


@_db_safe
def get_dashboard(dash_id: str, db: bool = False) -> dict | None:
    if db:
        with pool.connect() as c:
            row = c.execute("SELECT * FROM dashboards WHERE id = %s", [dash_id]).fetchone()
        if not row:
            return None
        return {"id": str(row["id"]), "dataset_id": str(row["dataset_id"]),
                "workspace_id": str(row["workspace_id"]) if row["workspace_id"] else None,
                "title": row["title"], "layout": row["layout_json"], "tiles": row["tiles_json"],
                "updated_at": _iso(row["updated_at"])}
    return _mem["dashboards"].get(dash_id)


@_db_safe
def latest_dashboard(ds_id: str, ws_id: str | None, db: bool = False) -> dict | None:
    if db:
        with pool.connect() as c:
            row = c.execute(
                """SELECT id FROM dashboards WHERE dataset_id = %s AND workspace_id IS NOT DISTINCT FROM %s
                   ORDER BY updated_at DESC LIMIT 1""", [ds_id, ws_id]).fetchone()
        return get_dashboard(str(row["id"])) if row else None
    found = [d for d in _mem["dashboards"].values() if d["dataset_id"] == ds_id and d.get("workspace_id") == ws_id]
    return found[-1] if found else None


# ---------------------------------------------------------------- share links
@_db_safe
def save_share(token: str, kind: str, snapshot: dict, days: int = 30, db: bool = False) -> str:
    expires = _now() + timedelta(days=days)
    if db:
        with pool.connect() as c:
            c.execute("INSERT INTO share_links (token, kind, snapshot_json, expires_at) VALUES (%s,%s,%s,%s)",
                      [token, kind, _j(snapshot), expires])
        return expires.isoformat()
    _mem["share"][token] = {"kind": kind, "snapshot": json.loads(_j(snapshot)), "expires_at": expires.isoformat()}
    return expires.isoformat()


@_db_safe
def get_share(token: str, db: bool = False) -> dict | None:
    if db:
        with pool.connect() as c:
            row = c.execute(
                "SELECT kind, snapshot_json, expires_at FROM share_links WHERE token = %s AND expires_at > now()",
                [token],
            ).fetchone()
        return {"kind": row["kind"], "snapshot": row["snapshot_json"], "expires_at": _iso(row["expires_at"])} \
            if row else None
    item = _mem["share"].get(token)
    if not item or datetime.fromisoformat(item["expires_at"]) < _now():
        return None
    return item


# ---------------------------------------------------------------- usage counters
@_db_safe
def incr_usage(scope: str, kind: str, by: int = 1, db: bool = False) -> int:
    today = _now().date()
    if db:
        with pool.connect() as c:
            row = c.execute(
                """INSERT INTO usage_counters (scope, day, kind, count) VALUES (%s,%s,%s,%s)
                   ON CONFLICT (scope, day, kind) DO UPDATE SET count = usage_counters.count + EXCLUDED.count
                   RETURNING count""",
                [scope, today, kind, by],
            ).fetchone()
        return int(row["count"])
    key = f"{scope}|{today}|{kind}"
    with _lock:
        _mem["usage"][key] = _mem["usage"].get(key, 0) + by
        return _mem["usage"][key]


@_db_safe
def get_usage(scope: str, kind: str, db: bool = False) -> int:
    today = _now().date()
    if db:
        with pool.connect() as c:
            row = c.execute("SELECT count FROM usage_counters WHERE scope=%s AND day=%s AND kind=%s",
                            [scope, today, kind]).fetchone()
        return int(row["count"]) if row else 0
    return _mem["usage"].get(f"{scope}|{today}|{kind}", 0)


# ---------------------------------------------------------------- cleanup (cron)
@_db_safe
def cleanup(db: bool = False) -> dict:
    if db:
        with pool.connect() as c:
            ds = c.execute("DELETE FROM datasets WHERE source = 'upload' AND expires_at < now() RETURNING id").fetchall()
            runs = c.execute("DELETE FROM runs WHERE created_at < now() - interval '30 days' RETURNING id").fetchall()
            c.execute("DELETE FROM usage_counters WHERE day < current_date - 7")
            sh = c.execute("DELETE FROM share_links WHERE expires_at < now() RETURNING token").fetchall()
        return {"datasets": len(ds), "runs": len(runs), "share_links": len(sh)}
    now = _now()
    expired = [k for k, d in _mem["datasets"].items()
               if d.get("source") == "upload" and d.get("expires_at") and datetime.fromisoformat(d["expires_at"]) < now]
    for k in expired:
        delete_dataset(k)
    return {"datasets": len(expired), "runs": 0, "share_links": 0}
