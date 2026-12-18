"""Shared fixtures. Tests never call real AI APIs: provider keys are blanked and FakeLLM / respx are used."""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest

_CACHE = Path(tempfile.mkdtemp(prefix="nova-test-"))
os.environ.update({
    "CACHE_DIR": str(_CACHE),
    "ALLOW_LOCAL_UPLOADS": "1",
    "GEMINI_API_KEY": "",
    "GROQ_API_KEY": "",
    "OPENROUTER_API_KEY": "",
    "DATABASE_URL": "",
    "APP_SECRET": "test-secret",
    "CRON_SECRET": "cron-test",
    "LOG_LEVEL": "WARNING",
})

from backend.config import get_settings  # noqa: E402

get_settings.cache_clear()

from backend.data import governance, loader  # noqa: E402
from backend.data.session import DataSession  # noqa: E402
from backend.db import repo  # noqa: E402
from backend.llm import gateway  # noqa: E402


@pytest.fixture(autouse=True)
def _reset():
    repo.reset_memory()
    gateway.reset_state()
    yield


@pytest.fixture(scope="session")
def demo_tables():
    return loader.demo_tables()


@pytest.fixture()
def demo_session(demo_tables):
    s = DataSession(demo_tables, governance.demo_policy())
    yield s
    s.con.close()


@pytest.fixture()
def client():
    from fastapi.testclient import TestClient

    from backend.main import app

    with TestClient(app) as c:
        yield c
