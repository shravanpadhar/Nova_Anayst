"""POST /datasets/{id}/ask — streams agent events as text/event-stream over POST."""
from __future__ import annotations

import asyncio
import logging
import threading
import time

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from .. import ratelimit
from ..agent import service
from ..agent.events import PING, encode
from ..data import datasets
from ..db import repo
from ..errors import NovaError
from .deps import Ctx, ctx

router = APIRouter()
log = logging.getLogger("nova.ask")
PING_EVERY_S = 10


class AskBody(BaseModel):
    question: str = Field(min_length=3, max_length=500)
    run_id: str | None = None
    no_cache: bool = False


@router.post("/datasets/{ds_id}/ask")
async def ask(ds_id: str, body: AskBody, c: Ctx = Depends(ctx)):
    ds = datasets.get(ds_id, c.ws_id)
    question = body.question.strip()
    version, _ = datasets.policy_for(ds)
    recipe = repo.get_recipe(ds["id"])
    key = service.cache_key(ds, question, version, recipe)
    cached = repo.find_cached_run(key) if (ds["source"] == "demo" and not body.no_cache) else None
    if not cached:
        ratelimit.check_and_count(c.ws_id, c.ip, "question", byok=bool(c.byok))
    repo.touch_workspace(c.ws_id)
    run_id = service.new_run_id()
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue = asyncio.Queue()
    events: list[tuple[str, dict]] = []

    def emit(event: str, data: dict) -> None:
        events.append((event, data))
        loop.call_soon_threadsafe(queue.put_nowait, (event, data))

    def worker() -> None:
        try:
            emit("run_started", {"run_id": run_id, "question": question, "cached": bool(cached)})
            if cached:
                for ev, data in cached.get("events", []):
                    if ev in ("run_started", "done", "usage"):
                        continue
                    emit(ev, data)
                    time.sleep(0.05)
                run = {**cached, "id": run_id, "workspace_id": c.ws_id, "mode": "cached",
                       "created_at": cached.get("created_at"), "cache_key": None}
                emit("usage", {**{k: run["usage"].get(k) for k in ("llm_calls", "prompt_tokens",
                                                                    "completion_tokens", "providers")},
                               "cached": True, "mode": "cached", "latency_ms": 0})
            else:
                run = service.execute(ds, question, c.ws_id, c.byok, emit, run_id)
                u = run["usage"]
                emit("usage", {"llm_calls": u.get("llm_calls"), "prompt_tokens": u.get("prompt_tokens"),
                               "completion_tokens": u.get("completion_tokens"), "providers": u.get("providers"),
                               "cached": False, "mode": run["mode"], "latency_ms": run["latency_ms"]})
            run["events"] = [e for e in events if e[0] not in ("run_started",)]
            if c.byok:  # never persist anything derived from a visitor's key beyond provider names
                run["usage"] = {k: v for k, v in run["usage"].items() if k != "calls"}
            repo.save_run(run)
            emit("done", {"status": "done", "run_id": run_id})
        except NovaError as e:
            emit("error", {"code": e.code, "message": e.message, "hint": e.hint})
            emit("done", {"status": "failed", "run_id": run_id})
        except Exception:  # pragma: no cover
            log.exception("run failed")
            emit("error", {"code": "INTERNAL", "message": "Something went wrong while running the analysis.",
                           "hint": "Try again; if it keeps failing try a suggested question."})
            emit("done", {"status": "failed", "run_id": run_id})
        finally:
            loop.call_soon_threadsafe(queue.put_nowait, None)

    threading.Thread(target=worker, daemon=True).start()

    async def stream():
        yield PING
        while True:
            try:
                item = await asyncio.wait_for(queue.get(), timeout=PING_EVERY_S)
            except asyncio.TimeoutError:
                yield PING
                continue
            if item is None:
                break
            yield encode(*item)

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no",
                                      "Connection": "keep-alive"})
