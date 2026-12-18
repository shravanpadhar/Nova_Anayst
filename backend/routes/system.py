"""Health, model status, evals, cron, quota, BYOK ping."""
from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from .. import ratelimit, security
from ..config import ROOT
from ..data import loader
from ..db import pool, repo
from ..errors import NovaError
from ..llm import gateway
from ..llm.providers import PROVIDERS
from .deps import Ctx, ctx

router = APIRouter()
VERSION = "2.0.0"


@router.get("/health")
def health():
    return {"status": "ok", "version": VERSION, "db": "ok" if pool.enabled() else "disabled",
            "providers": [n for n, p in PROVIDERS.items() if p.api_key()],
            "demo_data": "synthetic" if loader.demo_is_synthetic() else "olist"}


@router.get("/models/status")
def models_status(c: Ctx = Depends(ctx)):
    st = gateway.status()
    st["byok"] = bool(c.byok)
    st["quota"] = ratelimit.remaining(c.ws_id, c.ip, bool(c.byok))
    st["keyless_demo"] = not st["byok"] and not any(p["configured"] for p in st["providers"])
    return st


class _Pong(BaseModel):
    ok: bool = True


@router.post("/models/byok-check")
def byok_check(request: Request):
    key = security.byok_key(request)
    if not key:
        raise NovaError("UPLOAD_INVALID", "Send your key in the X-User-Gemini-Key header.")
    gw = gateway.LLMGateway(byok=key)
    model = next((m for p, m in gw.chain("fast") if p == "gemini-byok"), "gemini-3.5-flash-lite")
    try:
        text, usage = gw._call(PROVIDERS["gemini"], "gemini-byok", model, key, [
            {"role": "system", "content": 'Reply with JSON only: {"ok": true}'},
            {"role": "user", "content": "ping"}], "ping", True)
        gateway.extract_json(text)
        return {"ok": True, "model": model, "ms": usage["ms"]}
    except Exception as e:
        raise NovaError("LLM_BAD_OUTPUT", "That key didn't work with Gemini.",
                        hint=f"Check the key in AI Studio ({getattr(e, 'kind', 'error')}).") from e


@router.get("/quota")
def quota(c: Ctx = Depends(ctx)):
    return ratelimit.remaining(c.ws_id, c.ip, bool(c.byok))


@router.get("/evals/latest")
def evals_latest():
    path = Path(ROOT) / "evals" / "results" / "latest.json"
    if not path.exists():
        return {"available": False}
    data = json.loads(path.read_text(encoding="utf-8"))
    return {"available": True, **data}


@router.post("/cron/cleanup")
def cron_cleanup(request: Request):
    security.require_cron(request)
    return {"ok": True, "deleted": repo.cleanup()}
