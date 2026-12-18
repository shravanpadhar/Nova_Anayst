"""Load prompt templates from backend/llm/prompts/*.md."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

DIR = Path(__file__).parent / "prompts"


@lru_cache
def load(name: str) -> str:
    return (DIR / f"{name}.md").read_text(encoding="utf-8")


def render(name: str, **kw) -> str:
    text = load(name)
    for k, v in kw.items():
        text = text.replace("{" + k + "}", str(v))
    return text
