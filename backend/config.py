"""Settings from environment variables (and .env.local / .env for local dev)."""
from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parent.parent
DEV_SECRET = "dev-secret-change-me"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(ROOT / ".env", ROOT / ".env.local"), extra="ignore")

    gemini_api_key: str = ""
    groq_api_key: str = ""
    openrouter_api_key: str = ""
    openrouter_free_model: str = ""
    llm_chain_smart: str = "groq:openai/gpt-oss-120b@medium,gemini:gemini-flash-latest@low,openrouter:$OPENROUTER_FREE_MODEL"
    llm_chain_fast: str = "gemini:gemini-3.5-flash-lite,groq:openai/gpt-oss-20b@low,openrouter:$OPENROUTER_FREE_MODEL"
    llm_budgets_json: str = ""

    database_url: str = ""
    blob_read_write_token: str = ""
    app_secret: str = ""
    cron_secret: str = ""
    ip_hash_salt: str = "nova-dev-salt"
    next_public_app_url: str = "http://localhost:3000"

    questions_per_day: int = 15
    uploads_per_day: int = 5
    max_upload_mb: int = 25
    sql_timeout_s: float = 8.0
    sql_max_rows: int = 5000
    log_level: str = "INFO"
    allow_local_uploads: bool = False  # dev/tests only: lets the UI upload straight to the backend without Blob

    demo_dir: str = str(ROOT / "data" / "demo")
    cache_dir: str = ""
    duckdb_memory_limit: str = "1GB"

    @property
    def secret(self) -> str:
        return self.app_secret or DEV_SECRET

    @property
    def cache_root(self) -> Path:
        if self.cache_dir:
            return Path(self.cache_dir)
        base = "/tmp" if os.name != "nt" else os.environ.get("TEMP", str(ROOT / ".cache"))
        return Path(base) / "nova-cache"

    @property
    def budgets(self) -> dict:
        try:
            return json.loads(self.llm_budgets_json) if self.llm_budgets_json else {}
        except json.JSONDecodeError:
            return {}

    def chain(self, tier: str) -> list[tuple[str, str]]:
        raw = self.llm_chain_smart if tier == "smart" else self.llm_chain_fast
        raw = raw.replace("$OPENROUTER_FREE_MODEL", self.openrouter_free_model)
        out = []
        for item in raw.split(","):
            item = item.strip()
            if ":" not in item:
                continue
            provider, model = item.split(":", 1)
            if model.strip():
                out.append((provider.strip(), model.strip()))
        return out


@lru_cache
def get_settings() -> Settings:
    return Settings()
