"""Workspace cookie verification, cron secret check, IP hashing."""
from __future__ import annotations

import hashlib
import hmac
import re
import uuid

from fastapi import Request

from .config import get_settings
from .errors import NovaError

COOKIE = "nova_ws"
_UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")


def sign(ws_id: str, secret: str | None = None) -> str:
    key = (secret or get_settings().secret).encode()
    return hmac.new(key, ws_id.encode(), hashlib.sha256).hexdigest()


def make_cookie(ws_id: str | None = None) -> str:
    ws_id = ws_id or str(uuid.uuid4())
    return f"{ws_id}.{sign(ws_id)}"


def verify_cookie(value: str | None) -> str | None:
    if not value or "." not in value:
        return None
    ws_id, sig = value.rsplit(".", 1)
    if not _UUID.match(ws_id):
        return None
    return ws_id if hmac.compare_digest(sign(ws_id), sig) else None


def workspace_id(request: Request) -> str | None:
    return verify_cookie(request.cookies.get(COOKIE))


def client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for", "")
    return fwd.split(",")[0].strip() if fwd else (request.client.host if request.client else "unknown")


def ip_hash(request: Request) -> str:
    salt = get_settings().ip_hash_salt
    return hashlib.sha256((salt + client_ip(request)).encode()).hexdigest()[:32]


def byok_key(request: Request) -> str | None:
    key = request.headers.get("x-user-gemini-key", "").strip()
    return key or None


def require_cron(request: Request) -> None:
    secret = get_settings().cron_secret
    auth = request.headers.get("authorization", "")
    if not secret or not hmac.compare_digest(auth, f"Bearer {secret}"):
        raise NovaError("FORBIDDEN", "Invalid cron secret.", status=401)


SENSITIVE_HEADERS = {"authorization", "cookie", "x-user-gemini-key"}


def scrub_headers(headers: dict) -> dict:
    return {k: ("***" if k.lower() in SENSITIVE_HEADERS else v) for k, v in headers.items()}
