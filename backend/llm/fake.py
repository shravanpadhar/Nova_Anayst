"""FakeLLM: scripted responses for tests, offline dev and the keyless demo mode.

Each script entry is a dict (returned as-is) or a callable(ctx) -> dict, where ctx = {"node", "state", "user"}.
"""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel

from ..errors import NovaError


class FakeLLM:
    provider_label = "fake"

    def __init__(self, script: list[Any], name: str = "fake:scripted"):
        self.script = list(script)
        self.calls: list[dict] = []
        self.name = name

    def complete_json(self, tier: str, system: str, user: str, schema: type[BaseModel], node: str = "",
                      ctx: dict | None = None) -> tuple[BaseModel, dict]:
        if not self.script:
            raise NovaError("LLM_ALL_PROVIDERS_FAILED", "FakeLLM script exhausted.")
        item = self.script.pop(0)
        if callable(item):
            item = item({"node": node, "state": ctx or {}, "user": user})
        if isinstance(item, Exception):
            raise item
        self.calls.append({"tier": tier, "node": node, "system": system[:200], "user": user})
        provider, _, model = self.name.partition(":")
        usage = {"provider": provider, "model": model, "prompt_tokens": len(system + user) // 4,
                 "completion_tokens": 50, "ms": 1}
        return schema.model_validate(item), usage
