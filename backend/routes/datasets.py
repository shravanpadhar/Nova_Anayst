"""Dataset routes: list/register/get/delete, profile, cleaning, policy, semantic, suggested questions, query, BI pack."""
from __future__ import annotations

import logging
import threading
import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field

from .. import ratelimit
from ..data import cleaning, datasets, loader, pii, profiler
from ..data.governance import Policy
from ..data.semantic import Semantic, suggest_metrics, suggest_questions
from ..db import repo
from ..errors import NovaError
from ..exports import bi_pack
from ..llm.gateway import LLMGateway
from ..llm.prompting import render
from .deps import Ctx, ctx

router = APIRouter()
log = logging.getLogger("nova.datasets")

_profile_cache: dict[str, dict] = {}
_cache_lock = threading.Lock()


def _profile_key(ds: dict, recipe: list, policy_version: int) -> str:
    return f"{ds['id']}|{ds.get('content_sha')}|{hash(str(recipe))}|{policy_version}"


def get_profile(ds: dict) -> dict:
    version, policy = datasets.policy_for(ds)
    recipe = repo.get_recipe(ds["id"])
    key = _profile_key(ds, recipe, version)
    with _cache_lock:
        if key in _profile_cache:
            return _profile_cache[key]
    with datasets.open_session(ds, policy, recipe) as s:
        prof = profiler.profile_dataset(s)
    with _cache_lock:
        _profile_cache[key] = prof
    return prof


# ---------------------------------------------------------------- list / register / get / delete
@router.get("/datasets")
def list_datasets(c: Ctx = Depends(ctx)):
    demo = datasets.demo_dataset()
    items = [datasets.public_view(demo)] + [datasets.public_view(d) for d in repo.list_datasets(c.ws_id)]
    return {"datasets": items}


class FileIn(BaseModel):
    blob_url: str
    filename: str
    size: int | None = None


class RegisterIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    files: list[FileIn] = Field(min_length=1, max_length=loader.MAX_FILES)


@router.post("/datasets")
def register(body: RegisterIn, c: Ctx = Depends(ctx)):
    if not c.ws_id:
        raise NovaError("FORBIDDEN", "A workspace cookie is required to upload.", status=401)
    ratelimit.check_and_count(c.ws_id, c.ip, "upload")
    sha, tables = loader.load_upload([f.model_dump() for f in body.files])
    ds = datasets.new_upload(c.ws_id, body.name, sha, tables)
    repo.save_dataset(ds)
    try:
        with datasets.open_session(ds, Policy(), []) as s:
            policy = pii.suggest_policy(s)
        repo.save_policy(ds["id"], policy.model_dump())
        with datasets.open_session(ds, policy, []) as s:
            prof = profiler.profile_dataset(s)
            semantic = suggest_metrics(s)
            questions = suggest_questions(s)
            for t in ds["tables"]:
                tp = next((p for p in prof["tables"] if p["table"] == t["table_name"]), None)
                if tp:
                    t.update(row_count=tp["row_count"], column_count=tp["column_count"], profile=tp)
            view = datasets.public_view(ds, policy, s)
        repo.save_semantic(ds["id"], semantic.model_dump())
        ds["status"] = "ready"
        ds["meta"] = {"suggested_questions": questions, "quality": prof["quality"]}
        repo.save_dataset(ds)
    except NovaError:
        ds["status"] = "failed"
        repo.save_dataset(ds)
        raise
    view.update(status="ready", suggested_questions=questions)
    return {"dataset": view, "policy": policy.model_dump(), "quality": prof["quality"]}


@router.get("/datasets/{ds_id}")
def get_dataset(ds_id: str, c: Ctx = Depends(ctx)):
    ds = datasets.get(ds_id, c.ws_id)
    version, policy = datasets.policy_for(ds)
    with datasets.open_session(ds, policy) as s:
        view = datasets.public_view(ds, policy, s)
    view["policy_version"] = version
    return {"dataset": view}


@router.delete("/datasets/{ds_id}")
def delete_dataset(ds_id: str, c: Ctx = Depends(ctx)):
    ds = datasets.get(ds_id, c.ws_id)
    if ds["source"] == "demo":
        raise NovaError("FORBIDDEN", "The demo dataset can't be deleted.")
    repo.delete_dataset(ds["id"])
    return {"deleted": True, "blob_urls": [t.get("blob_url") for t in ds["tables"] if t.get("blob_url")]}


# ---------------------------------------------------------------- profile
@router.get("/datasets/{ds_id}/profile")
def profile(ds_id: str, c: Ctx = Depends(ctx)):
    return get_profile(datasets.get(ds_id, c.ws_id))


# ---------------------------------------------------------------- cleaning
class CleanRanking(BaseModel):
    class Item(BaseModel):
        id: str
        reason: str = ""
        priority: int = 5

    steps: list[Item] = Field(default_factory=list)


@router.post("/datasets/{ds_id}/clean/suggest")
def clean_suggest(ds_id: str, c: Ctx = Depends(ctx)):
    ds = datasets.get(ds_id, c.ws_id)
    prof = get_profile(ds)
    version, policy = datasets.policy_for(ds)
    recipe = repo.get_recipe(ds["id"])
    with datasets.open_session(ds, policy, recipe) as s:
        candidates = cleaning.suggest_candidates(s.con, prof, policy)
        out = []
        for st in candidates:
            try:
                pv = cleaning.preview(s.con, st)
            except NovaError:
                continue
            if pv["affected_rows"] == 0 and st.op not in ("drop_column",):
                continue
            out.append({**st.model_dump(), "preview": pv, "pandas_code": cleaning.pandas_code(st), "priority": 5})
    gw = LLMGateway(byok=c.byok)
    explained_by = "rules"
    if out and (c.byok or gw.configured()):
        try:
            user = "CANDIDATES:\n" + "\n".join(
                f"{o['id']}: {o['op']} {o['table']}.{o.get('column') or '*'} — {o['reason']} "
                f"(affects {o['preview']['affected_rows']} rows)" for o in out)
            ranking, _ = gw.complete_json("fast", render("cleaner"), user, CleanRanking, node="cleaner")
            by_id = {r.id: r for r in ranking.steps}
            for o in out:
                if o["id"] in by_id:
                    o["reason"] = by_id[o["id"]].reason or o["reason"]
                    o["priority"] = by_id[o["id"]].priority
            explained_by = "ai"
        except NovaError:
            pass
    out.sort(key=lambda o: o["priority"])
    return {"steps": out, "quality": prof["quality"], "explained_by": explained_by, "current_recipe": recipe}


class RecipeIn(BaseModel):
    steps: list[dict[str, Any]] = Field(default_factory=list, max_length=50)


@router.put("/datasets/{ds_id}/clean/recipe")
def clean_recipe(ds_id: str, body: RecipeIn, c: Ctx = Depends(ctx)):
    ds = datasets.get(ds_id, c.ws_id)
    before = get_profile(ds)["quality"]["score"]
    valid = []
    for raw in body.steps:
        try:
            valid.append(cleaning.Step(**raw).model_dump())
        except Exception as e:
            raise NovaError("SQL_ERROR", f"Invalid cleaning step: {str(e)[:200]}") from e
    if ds["source"] == "demo":
        raise NovaError("FORBIDDEN", "The shared demo dataset can't be changed. Upload your own file to apply "
                                     "cleaning steps (you can still preview every suggestion here).")
    repo.save_recipe(ds["id"], valid)
    with datasets.open_session(ds) as s:
        report = s.recipe_report
    after = get_profile(ds)["quality"]
    return {"recipe": valid, "applied": report, "quality_before": before, "quality_after": after["score"],
            "quality": after}


# ---------------------------------------------------------------- policy
@router.get("/datasets/{ds_id}/policy")
def get_policy(ds_id: str, c: Ctx = Depends(ctx)):
    ds = datasets.get(ds_id, c.ws_id)
    version, policy = datasets.policy_for(ds)
    with datasets.open_session(ds, policy) as s:
        columns = [{"table": t, "column": col, "type": s.types[t][col], "action": policy.action(t, col),
                    "reason": policy.reason(t, col),
                    **next(({"pii_type": p.pii_type, "rule": p.rule, "source": p.source} for p in policy.columns
                             if p.table == t and p.column == col), {"pii_type": None, "rule": None, "source": None})}
                   for t, cols in s.columns.items() for col in cols]
    return {"version": version, "policy": policy.model_dump(), "columns": columns}


@router.put("/datasets/{ds_id}/policy")
def put_policy(ds_id: str, body: Policy, c: Ctx = Depends(ctx)):
    ds = datasets.get(ds_id, c.ws_id)
    if ds["source"] == "demo":
        raise NovaError("FORBIDDEN", "The demo policy is fixed so the public demo stays safe. Upload your own data "
                                     "to edit a policy.")
    with datasets.open_session(ds, Policy()) as s:
        for col in body.columns:
            if col.table not in s.columns or col.column not in s.columns[col.table]:
                raise NovaError("SQL_ERROR", f"Unknown column {col.table}.{col.column}.")
    body.sql.max_rows = max(1, min(body.sql.max_rows, 5000))
    body.sql.timeout_s = max(1.0, min(body.sql.timeout_s, 8.0))
    version = repo.save_policy(ds["id"], body.model_dump())
    return {"version": version, "policy": body.model_dump()}


# ---------------------------------------------------------------- semantic layer
@router.get("/datasets/{ds_id}/semantic")
def get_semantic(ds_id: str, c: Ctx = Depends(ctx)):
    return datasets.semantic_for(datasets.get(ds_id, c.ws_id)).model_dump()


@router.put("/datasets/{ds_id}/semantic")
def put_semantic(ds_id: str, body: Semantic, c: Ctx = Depends(ctx)):
    ds = datasets.get(ds_id, c.ws_id)
    if ds["source"] == "demo":
        raise NovaError("FORBIDDEN", "Demo metrics are fixed. Upload your own data to edit metrics.")
    errors = {}
    with datasets.open_session(ds) as s:
        for name, m in body.metrics.items():
            if m.governed:
                continue
            try:
                s.query(m.sql, max_rows=50)
            except NovaError as e:
                errors[name] = e.message
    if errors:
        raise NovaError("SQL_ERROR", "Some metrics are invalid: " + "; ".join(f"{k}: {v}" for k, v in errors.items()))
    repo.save_semantic(ds["id"], body.model_dump())
    return body.model_dump()


@router.get("/datasets/{ds_id}/suggested-questions")
def suggested_questions(ds_id: str, c: Ctx = Depends(ctx)):
    ds = datasets.get(ds_id, c.ws_id)
    qs = (ds.get("meta") or {}).get("suggested_questions")
    if not qs:
        with datasets.open_session(ds) as s:
            qs = suggest_questions(s)
    return {"questions": qs}


# ---------------------------------------------------------------- direct governed query (no LLM)
class QueryIn(BaseModel):
    sql: str = Field(min_length=1, max_length=8000)


@router.post("/datasets/{ds_id}/query")
def query(ds_id: str, body: QueryIn, c: Ctx = Depends(ctx)):
    ds = datasets.get(ds_id, c.ws_id)
    with datasets.open_session(ds) as s:
        res = s.query(body.sql, max_rows=1000)
    return {"columns": res.columns, "rows": res.records(), "row_count": res.row_count, "truncated": res.truncated,
            "ms": res.ms, "sql": res.sql, "policy_hits": res.policy_hits}


# ---------------------------------------------------------------- BI pack
@router.get("/datasets/{ds_id}/export/bi-pack")
def export_bi_pack(ds_id: str, c: Ctx = Depends(ctx)):
    ds = datasets.get(ds_id, c.ws_id)
    with datasets.open_session(ds) as s:
        data = bi_pack.build(s, datasets.semantic_for(ds), ds["name"])
    return Response(data, media_type="application/zip",
                    headers={"Content-Disposition": 'attachment; filename="nova_bi_pack.zip"'})


# ---------------------------------------------------------------- local dev uploads (ALLOW_LOCAL_UPLOADS only)
@router.post("/datasets/local-upload")
async def local_upload(request: Request, c: Ctx = Depends(ctx)):
    from ..config import get_settings

    s = get_settings()
    if not s.allow_local_uploads:
        raise NovaError("FORBIDDEN", "Local uploads are disabled; this server uses Vercel Blob.", status=404)
    form = await request.form()
    up = form.get("file")
    if up is None or not hasattr(up, "read"):
        raise NovaError("UPLOAD_INVALID", "No file was sent.")
    name = Path(getattr(up, "filename", "") or "upload.csv").name
    if Path(name).suffix.lower() not in loader.ALLOWED_EXT:
        raise NovaError("UPLOAD_INVALID", "Only CSV, XLSX or Parquet files are supported.")
    data = await up.read()
    if len(data) > s.max_upload_mb * 1024 * 1024:
        raise NovaError("UPLOAD_TOO_LARGE", f"File is larger than {s.max_upload_mb} MB.")
    folder = uuid.uuid4().hex
    dest = loader.local_upload_root() / folder
    dest.mkdir(parents=True, exist_ok=True)
    (dest / name).write_bytes(data)
    return {"blob_url": f"local:{folder}/{name}", "filename": name, "size": len(data)}
