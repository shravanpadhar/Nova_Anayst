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

# Reasoning tokens count toward max_tokens on thinking models, so leave headroom.
MAX_TOKENS = {"planner": 1500, "executor": 1000, "critic": 800, "reporter": 2500, "cleaner": 1200, "policy": 1000,
              "dashboard": 2000, "questions": 800, "ping": 400}
