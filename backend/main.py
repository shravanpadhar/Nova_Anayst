"""Nova Analyst v2 FastAPI app. All routes live under /api/py (same origin as the Next.js UI)."""
from __future__ import annotations

import json
import logging
import time
import uuid

from fastapi import APIRouter, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from .config import get_settings
from .errors import NovaError
from .routes import ask, datasets, runs, system

VERSION = system.VERSION


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return json.dumps({"level": record.levelname, "logger": record.name, "msg": record.getMessage(),
                           "t": int(record.created)})


def _setup_logging() -> None:
    root = logging.getLogger("nova")
    if not root.handlers:
        h = logging.StreamHandler()
        h.setFormatter(JsonFormatter())
        root.addHandler(h)
    root.setLevel(get_settings().log_level.upper())
    root.propagate = False


_setup_logging()
log = logging.getLogger("nova.http")

app = FastAPI(title="Nova Analyst API", version=VERSION, docs_url="/api/py/docs",
              openapi_url="/api/py/openapi.json", redoc_url=None)


@app.middleware("http")
async def request_context(request: Request, call_next):
    rid = request.headers.get("x-request-id") or uuid.uuid4().hex[:16]
    request.state.request_id = rid
    start = time.perf_counter()
    response = await call_next(request)
    response.headers["X-Request-ID"] = rid
    # structured access log: no query strings, headers, IPs or bodies
    log.info("%s %s %s %dms", request.method, request.url.path, response.status_code,
             int((time.perf_counter() - start) * 1000))
    return response


@app.exception_handler(NovaError)
async def nova_error(request: Request, exc: NovaError):
    return JSONResponse(exc.to_dict(getattr(request.state, "request_id", "")), status_code=exc.status)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    first = exc.errors()[0] if exc.errors() else {}
    loc = ".".join(str(x) for x in first.get("loc", []) if x != "body")
    err = NovaError("UPLOAD_INVALID", f"Invalid request: {loc} {first.get('msg', '')}".strip(), hint="", status=422)
    return JSONResponse(err.to_dict(getattr(request.state, "request_id", "")), status_code=422)


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    logging.getLogger("nova").exception("unhandled error on %s", request.url.path)
    err = NovaError("INTERNAL", "Something went wrong.", hint="Try again. If it keeps failing, share the request id.")
    return JSONResponse(err.to_dict(getattr(request.state, "request_id", "")), status_code=500)


api = APIRouter(prefix="/api/py")
api.include_router(system.router, tags=["system"])
api.include_router(datasets.router, tags=["datasets"])
api.include_router(ask.router, tags=["ask"])
api.include_router(runs.router, tags=["runs"])
app.include_router(api)
