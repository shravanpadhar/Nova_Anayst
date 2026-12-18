"""Per-workspace + per-IP daily quotas (Neon counters when configured, in-memory otherwise)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from .config import get_settings
from .db import repo
from .errors import NovaError

IP_QUESTIONS_PER_DAY = 25
BYOK_QUESTIONS_PER_DAY = 100


def reset_at() -> str:
    now = datetime.now(timezone.utc)
    return (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0).isoformat()


def limits(byok: bool) -> dict:
    s = get_settings()
    return {"questions": BYOK_QUESTIONS_PER_DAY if byok else s.questions_per_day,
            "ip_questions": BYOK_QUESTIONS_PER_DAY if byok else IP_QUESTIONS_PER_DAY,
            "uploads": s.uploads_per_day}


def remaining(ws_id: str | None, ip: str, byok: bool = False) -> dict:
    lim = limits(byok)
    used_ws = repo.get_usage(f"ws:{ws_id}", "question") if ws_id else 0
    used_ip = repo.get_usage(f"ip:{ip}", "question")
    return {"questions_left": max(0, min(lim["questions"] - used_ws, lim["ip_questions"] - used_ip)),
            "questions_limit": lim["questions"], "reset_at": reset_at()}


def check_and_count(ws_id: str | None, ip: str, kind: str = "question", byok: bool = False) -> None:
    lim = limits(byok)
    if kind == "question":
        if ws_id and repo.get_usage(f"ws:{ws_id}", kind) >= lim["questions"]:
            raise NovaError("QUOTA_EXCEEDED", f"Daily limit of {lim['questions']} questions reached.")
        if repo.get_usage(f"ip:{ip}", kind) >= lim["ip_questions"]:
            raise NovaError("QUOTA_EXCEEDED", "Daily question limit reached for this network.")
    elif kind == "upload":
        if repo.get_usage(f"ws:{ws_id}", kind) >= lim["uploads"] or repo.get_usage(f"ip:{ip}", kind) >= lim["uploads"] * 2:
            raise NovaError("QUOTA_EXCEEDED", f"Daily limit of {lim['uploads']} uploads reached.")
    if ws_id:
        repo.incr_usage(f"ws:{ws_id}", kind)
    repo.incr_usage(f"ip:{ip}", kind)
