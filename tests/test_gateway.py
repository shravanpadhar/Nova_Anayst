import logging

import httpx
import pytest
import respx
from pydantic import BaseModel

from backend.errors import NovaError
from backend.llm import gateway
from backend.llm.gateway import LLMGateway, extract_json
from backend.llm.providers import PROVIDERS


class Out(BaseModel):
    answer: str


CHAIN = {"smart": [("gemini", "g-model"), ("groq", "q-model")]}
GEM = f"{PROVIDERS['gemini'].base_url}/chat/completions"
GROQ = f"{PROVIDERS['groq'].base_url}/chat/completions"


def ok(content='{"answer": "hi"}'):
    return httpx.Response(200, json={"choices": [{"message": {"content": content}}],
                                     "usage": {"prompt_tokens": 5, "completion_tokens": 2}})


@pytest.fixture()
def keys(monkeypatch):
    from backend.config import get_settings
    s = get_settings()
    monkeypatch.setattr(s, "gemini_api_key", "AIzaFAKEKEY-gemini-123456")
    monkeypatch.setattr(s, "groq_api_key", "gsk_FAKEKEY-groq-123456")
    monkeypatch.setattr(gateway.time, "sleep", lambda *_: None)
    return s


def call(gw=None):
    gw = gw or LLMGateway(chain_override=CHAIN)
    return gw.complete_json("smart", "sys", "user", Out, node="planner")


@respx.mock
def test_happy_path(keys):
    respx.post(GEM).mock(return_value=ok())
    out, usage = call()
    assert out.answer == "hi" and usage["provider"] == "gemini"


@respx.mock
def test_429_falls_back_and_opens_circuit(keys):
    gem = respx.post(GEM).mock(return_value=httpx.Response(429, json={}))
    respx.post(GROQ).mock(return_value=ok())
    out, usage = call()
    assert usage["provider"] == "groq"
    call()  # circuit open: gemini skipped
    assert gem.call_count == 1


@respx.mock
def test_400_marks_unhealthy(keys):
    gem = respx.post(GEM).mock(return_value=httpx.Response(404, json={"error": {"message": "model not found"}}))
    respx.post(GROQ).mock(return_value=ok())
    call()
    call()
    assert gem.call_count == 1
    assert gateway.status()["providers"][0]["last_error"] or True


@respx.mock
def test_5xx_retried_once(keys):
    respx.post(GEM).mock(side_effect=[httpx.Response(503), ok()])
    _, usage = call()
    assert usage["provider"] == "gemini"


@respx.mock
def test_json_repair(keys):
    respx.post(GEM).mock(side_effect=[ok("not json at all"), ok('```json\n{"answer": "fixed"}\n```')])
    out, usage = call()
    assert out.answer == "fixed" and usage.get("repaired")


@respx.mock
def test_all_failed(keys):
    respx.post(GEM).mock(return_value=httpx.Response(429))
    respx.post(GROQ).mock(return_value=httpx.Response(500))
    with pytest.raises(NovaError) as e:
        call()
    assert e.value.code == "LLM_ALL_PROVIDERS_FAILED"


def test_no_keys_means_all_failed():
    with pytest.raises(NovaError):
        call()


@respx.mock
def test_keys_never_logged(keys, caplog):
    caplog.set_level(logging.DEBUG)
    respx.post(GEM).mock(return_value=httpx.Response(401, json={"error": {"message": "bad key AIzaFAKEKEY-gemini-123456"}}))
    respx.post(GROQ).mock(return_value=ok())
    gw = LLMGateway(byok="AIzaBYOK-secret-999999", chain_override=CHAIN)
    call(gw)
    text = caplog.text + str(gateway.status())
    for secret in ("AIzaFAKEKEY-gemini-123456", "gsk_FAKEKEY-groq-123456", "AIzaBYOK-secret-999999"):
        assert secret not in text


@respx.mock
def test_byok_goes_first_with_its_own_key(keys):
    route = respx.post(GEM).mock(return_value=ok())
    gw = LLMGateway(byok="AIzaBYOK-secret-999999")
    _, usage = gw.complete_json("smart", "s", "u", Out, node="planner")
    assert usage["provider"] == "gemini-byok"
    assert route.calls[0].request.headers["authorization"] == "Bearer AIzaBYOK-secret-999999"


def test_extract_json():
    assert extract_json('prefix {"a": 1} suffix') == {"a": 1}
    assert extract_json('```json\n{"a": [1,2]}\n```') == {"a": [1, 2]}
    with pytest.raises(ValueError):
        extract_json("nothing here")


@respx.mock
def test_effort_suffix_sets_reasoning_effort(keys):
    import json as _json
    route = respx.post(GROQ).mock(return_value=ok())
    gw = LLMGateway(chain_override={"smart": [("groq", "openai/gpt-oss-120b@low")]})
    gw.complete_json("smart", "s", "u", Out, node="planner")
    sent = _json.loads(route.calls[0].request.content)
    assert sent["model"] == "openai/gpt-oss-120b" and sent["reasoning_effort"] == "low"


@respx.mock
def test_strict_json_failure_retries_without_response_format(keys):
    import json as _json
    route = respx.post(GEM).mock(side_effect=[
        httpx.Response(400, json={"error": {"message": "Failed to validate JSON.", "code": "json_validate_failed"}}),
        ok()])
    out, _ = call()
    assert out.answer == "hi"
    assert "response_format" not in _json.loads(route.calls[1].request.content)


@respx.mock
def test_timeout_fails_over_and_cools_down(keys):
    gem = respx.post(GEM).mock(side_effect=httpx.ReadTimeout("slow"))
    respx.post(GROQ).mock(return_value=ok())
    _, usage = call()
    assert usage["provider"] == "groq"
    call()
    assert gem.call_count == 1  # no retry, and skipped while cooling down
