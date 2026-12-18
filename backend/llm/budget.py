"""Per-provider RPM/RPD trackers. Providers near their cap (≥ 90 %) are skipped by the gateway."""
from __future__ import annotations

import threading
import time
from collections import deque

from ..config import get_settings

DEFAULTS = {
    "gemini:gemini-flash-latest": {"rpm": 5},
    "gemini:gemini-3.5-flash-lite": {"rpm": 15},
    "gemini:*": {"rpm": 5},
    "groq:*": {"rpm": 30, "rpd": 1000},
    "openrouter:*": {"rpm": 20, "rpd": 50},
}


class Budget:
    def __init__(self, overrides: dict | None = None):
        self.limits = {**DEFAULTS, **(overrides if overrides is not None else get_settings().budgets)}
        self.minute: dict[str, deque] = {}
        self.day: dict[str, deque] = {}
        self.lock = threading.Lock()

    def limit(self, provider: str, model: str) -> dict:
        model = model.split("@", 1)[0]
        return self.limits.get(f"{provider}:{model}") or self.limits.get(f"{provider}:*") or {}

    def _prune(self, key: str, now: float) -> None:
        m = self.minute.setdefault(key, deque())
        d = self.day.setdefault(key, deque())
        while m and now - m[0] > 60:
            m.popleft()
        while d and now - d[0] > 86400:
            d.popleft()

    def near_limit(self, provider: str, model: str, ratio: float = 0.9) -> bool:
        lim = self.limit(provider, model)
        key = f"{provider}:{model}"
        now = time.time()
        with self.lock:
            self._prune(key, now)
            if lim.get("rpm") and len(self.minute[key]) >= max(1, int(lim["rpm"] * ratio)):
                return True
            if lim.get("rpd") and len(self.day[key]) >= max(1, int(lim["rpd"] * ratio)):
                return True
        return False

    def record(self, provider: str, model: str) -> None:
        key = f"{provider}:{model}"
        now = time.time()
        with self.lock:
            self._prune(key, now)
            self.minute[key].append(now)
            self.day[key].append(now)

    def usage(self) -> dict:
        now = time.time()
        out = {}
        with self.lock:
            for key in list(self.minute):
                self._prune(key, now)
                p, m = key.split(":", 1)
                out[key] = {"last_minute": len(self.minute[key]), "today": len(self.day[key]),
                            "limit": self.limit(p, m)}
        return out
