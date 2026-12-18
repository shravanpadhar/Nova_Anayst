"""SSE event models + encoder (mirrored in src/lib/api-types.ts)."""
from __future__ import annotations

import json
from typing import Any

EVENT_TYPES = {"run_started", "plan", "step_started", "tool_call", "tool_result", "critic", "chart", "report",
               "usage", "error", "done", "status"}


def encode(event: str, data: Any) -> str:
    assert event in EVENT_TYPES, event
    return f"event: {event}\ndata: {json.dumps(data, default=str, separators=(',', ':'))}\n\n"


PING = ": ping\n\n"
