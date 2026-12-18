"""Runs, audit, exports, dashboards, share links."""
from __future__ import annotations

import json
import secrets
import uuid

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from pydantic import BaseModel, Field

from ..dashboards import generator, snapshot
from ..data import datasets
from ..db import repo
from ..errors import NovaError
from ..exports import markdown, notebook
from ..llm.gateway import LLMGateway
from .deps import Ctx, ctx

router = APIRouter()


def _run(run_id: str, c: Ctx) -> dict:
    run = repo.get_run(run_id)
    if not run or (run.get("workspace_id") and run["workspace_id"] != c.ws_id):
        raise NovaError("NOT_FOUND", "Run not found.")
    return run


@router.get("/runs/{run_id}")
def get_run(run_id: str, c: Ctx = Depends(ctx)):
    run = _run(run_id, c)
    return {k: v for k, v in run.items() if k not in ("events", "cache_key")}


@router.get("/runs/{run_id}/audit")
def audit(run_id: str, c: Ctx = Depends(ctx)):
    run = _run(run_id, c)
    rows = []
    for s in run.get("steps", []):
        rows.append({"seq": s.get("seq"), "node": "executor", "tool": s.get("tool"), "input": s.get("args"),
                     "sql": s.get("sql"), "row_count": s.get("row_count"), "latency_ms": s.get("ms"),
                     "policy_hit": s.get("policy_hit"), "error": s.get("error")})
    llm = [{"node": u.get("node"), "provider": u.get("provider"), "model": u.get("model"),
            "prompt_tokens": u.get("prompt_tokens"), "completion_tokens": u.get("completion_tokens"),
            "latency_ms": u.get("ms")} for u in (run.get("usage") or {}).get("calls", [])]
    return {"run_id": run_id, "question": run["question"], "mode": run.get("mode"), "tool_calls": rows,
            "llm_calls": llm, "policy_version": run.get("policy_version")}


@router.get("/runs/{run_id}/export/notebook")
def export_notebook(run_id: str, c: Ctx = Depends(ctx)):
    run = _run(run_id, c)
    ds = datasets.get(run["dataset_id"], c.ws_id)
    _, policy = datasets.policy_for(ds)
    nb = notebook.build(run, ds, policy.model_dump(), repo.get_recipe(ds["id"]))
    return Response(json.dumps(nb, indent=1), media_type="application/x-ipynb+json",
                    headers={"Content-Disposition": 'attachment; filename="nova_run.ipynb"'})


@router.get("/runs/{run_id}/export/markdown")
def export_markdown(run_id: str, c: Ctx = Depends(ctx)):
    run = _run(run_id, c)
    return Response(markdown.build(run), media_type="text/markdown; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="nova_report.md"'})


# ---------------------------------------------------------------- dashboards
@router.post("/datasets/{ds_id}/dashboards")
def generate_dashboard(ds_id: str, c: Ctx = Depends(ctx)):
    ds = datasets.get(ds_id, c.ws_id)
    gw = LLMGateway(byok=c.byok)
    llm = gw if (c.byok or gw.configured()) else None
    with datasets.open_session(ds) as s:
        dash = generator.generate(s, datasets.semantic_for(ds), llm, is_demo=ds["source"] == "demo")
    dash.update(dataset_id=ds["id"], workspace_id=c.ws_id)
    repo.save_dashboard(dash)
    return dash


@router.get("/datasets/{ds_id}/dashboards/latest")
def latest_dashboard(ds_id: str, c: Ctx = Depends(ctx)):
    ds = datasets.get(ds_id, c.ws_id)
    return {"dashboard": repo.latest_dashboard(ds["id"], c.ws_id)}


def _dash(dash_id: str, c: Ctx) -> dict:
    d = repo.get_dashboard(dash_id)
    if not d or d.get("workspace_id") != c.ws_id:
        raise NovaError("NOT_FOUND", "Dashboard not found.")
    return d


@router.get("/dashboards/{dash_id}")
def get_dashboard(dash_id: str, c: Ctx = Depends(ctx)):
    return _dash(dash_id, c)


class DashboardIn(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    layout: list[dict] = Field(default_factory=list, max_length=40)
    tiles: list[dict] = Field(default_factory=list, max_length=24)


@router.put("/dashboards/{dash_id}")
def put_dashboard(dash_id: str, body: DashboardIn, c: Ctx = Depends(ctx)):
    d = _dash(dash_id, c)
    ds = datasets.get(d["dataset_id"], c.ws_id)
    known = {t["id"]: t for t in d["tiles"]}
    tiles = []
    with datasets.open_session(ds) as s:
        for t in body.tiles:
            if t.get("id") in known and t.get("sql") == known[t["id"]].get("sql"):
                tiles.append({**known[t["id"]], "title": t.get("title", known[t["id"]]["title"]),
                              "type": t.get("type", known[t["id"]]["type"]),
                              "chart_spec": {**known[t["id"]]["chart_spec"], **(t.get("chart_spec") or {}),
                                             "data": known[t["id"]]["chart_spec"]["data"]}})
            elif t.get("chart_spec") and t.get("sql"):
                s.check(t["sql"])  # new tile (e.g. added from a run): its SQL must pass the guard
                tiles.append({"id": t.get("id") or f"t{uuid.uuid4().hex[:6]}", "title": t.get("title", "Chart"),
                              "type": t.get("type", "bar"), "sql": t["sql"], "chart_spec": t["chart_spec"]})
    d.update(title=body.title, layout=body.layout, tiles=tiles)
    repo.save_dashboard(d)
    return d


# ---------------------------------------------------------------- share links
class ShareIn(BaseModel):
    kind: str = Field(pattern="^(report|dashboard)$")
    run_id: str | None = None
    dashboard_id: str | None = None


@router.post("/share")
def share(body: ShareIn, c: Ctx = Depends(ctx)):
    if body.kind == "report":
        run = _run(body.run_id or "", c)
        snap = snapshot.run_snapshot(run)
    else:
        d = _dash(body.dashboard_id or "", c)
        ds_name = ""
        try:
            ds_name = datasets.get(d["dataset_id"], c.ws_id)["name"]
        except NovaError:
            pass
        snap = snapshot.dashboard_snapshot(d, ds_name)
    token = secrets.token_urlsafe(16)  # 128 bits
    expires = repo.save_share(token, body.kind, snap)
    from ..config import get_settings

    return {"token": token, "url": f"{get_settings().next_public_app_url}/share/{token}", "expires_at": expires}


@router.get("/share/{token}")
def get_share(token: str):
    item = repo.get_share(token)
    if not item:
        raise NovaError("NOT_FOUND", "This link expired or doesn't exist.")
    return item
