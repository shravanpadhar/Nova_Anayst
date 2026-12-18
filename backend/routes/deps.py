"""Shared request context."""
from __future__ import annotations

from dataclasses import dataclass

from fastapi import Request

from .. import security


@dataclass
class Ctx:
    ws_id: str | None
    ip: str
    byok: str | None
    request_id: str


def ctx(request: Request) -> Ctx:
    return Ctx(ws_id=security.workspace_id(request), ip=security.ip_hash(request), byok=security.byok_key(request),
               request_id=getattr(request.state, "request_id", ""))
