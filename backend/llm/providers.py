"""OpenAI-compatible provider configs (Gemini, Groq, OpenRouter)."""
from __future__ import annotations

from dataclasses import dataclass

from ..config import get_settings


@dataclass(frozen=True)
class Provider:
    name: str
    base_url: str
    key_env: str
    json_mode: bool = True
    label: str = ""

    def api_key(self, byok: str | None = None) -> str:
        if byok and self.name == "gemini":
            return byok
        s = get_settings()
        return {"gemini": s.gemini_api_key, "groq": s.groq_api_key, "openrouter": s.openrouter_api_key}.get(
            self.name, "")

    def headers(self, key: str) -> dict:
        h = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
        if self.name == "openrouter":
            h["HTTP-Referer"] = get_settings().next_public_app_url
            h["X-Title"] = "Nova Analyst"
        return h


PROVIDERS: dict[str, Provider] = {
    "gemini": Provider("gemini", "https://generativelanguage.googleapis.com/v1beta/openai", "GEMINI_API_KEY",
                       label="Gemini"),
    "groq": Provider("groq", "https://api.groq.com/openai/v1", "GROQ_API_KEY", label="Groq"),
    "openrouter": Provider("openrouter", "https://openrouter.ai/api/v1", "OPENROUTER_API_KEY", label="OpenRouter"),
}

MAX_TOKENS = {"planner": 700, "executor": 500, "critic": 400, "reporter": 1400, "cleaner": 800, "policy": 600,
              "dashboard": 1400, "questions": 400, "ping": 50}
