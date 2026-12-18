"""Provider-agnostic LLM gateway: ordered fallback chain, retries, Retry-After, budgets, JSON validation + repair.

    complete_json(tier, system, user, schema) -> (pydantic model, usage dict)

Never logs prompts with user data or API keys (including the BYOK header).
"""
from __future__ import annotations

import json
import logging
import re
import sys
import threading
import time
from typing import Any

import httpx
from pydantic import BaseModel, ValidationError

from ..config import get_settings
from ..errors import NovaError
from .budget import Budget
from .providers import MAX_TOKENS, PROVIDERS

log = logging.getLogger("nova.llm")

TIMEOUT_S = 25.0
CIRCUIT_429_S = 60
UNHEALTHY_S = 600

_state_lock = threading.Lock()
_circuit: dict[str, float] = {}  # "provider:model" -> until (epoch)
_unhealthy: dict[str, float] = {}
_last_error: dict[str, dict] = {}
_no_json_mode: set[str] = set()
_budget: Budget | None = None


def budget() -> Budget:
    global _budget
    if _budget is None:
        _budget = Budget()
    return _budget


def reset_state() -> None:
    """Tests only."""
    global _budget
    with _state_lock:
        _circuit.clear()
        _unhealthy.clear()
        _last_error.clear()
        _no_json_mode.clear()
    _budget = None


class _ProviderFailed(Exception):
    def __init__(self, kind: str, status: int | None = None, detail: str = "", retry_after: float | None = None):
        super().__init__(kind)
        self.kind = kind
        self.status = status
        self.detail = detail
        self.retry_after = retry_after


def extract_json(text: str) -> Any:
    """Strip code fences and parse the first balanced {...} block."""
    if not text:
        raise ValueError("empty response")
    t = re.sub(r"```(?:json)?", "", text).strip()
    start = t.find("{")
    if start < 0:
        raise ValueError("no JSON object found")
    depth, in_str, esc = 0, False, False
    for i in range(start, len(t)):
        ch = t[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
        elif ch == '"':
            in_str = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return json.loads(t[start:i + 1])
    raise ValueError("unbalanced JSON object")


def _retry_after(resp: httpx.Response) -> float | None:
    for h in ("retry-after", "x-ratelimit-reset-requests", "x-ratelimit-reset-tokens", "x-ratelimit-reset"):
        v = resp.headers.get(h)
        if not v:
            continue
        try:
            return float(re.sub(r"[^0-9.]", "", v) or "nan")
        except ValueError:
            continue
    return None


class LLMGateway:
    provider_label = "gateway"

    def __init__(self, byok: str | None = None, client: httpx.Client | None = None,
                 chain_override: dict[str, list[tuple[str, str]]] | None = None):
        self.byok = byok
        self.chain_override = chain_override
        self.client = client or httpx.Client(timeout=TIMEOUT_S)
        self.calls: list[dict] = []

    # ------------------------------------------------------------------ chain
    def chain(self, tier: str) -> list[tuple[str, str]]:
        if self.chain_override is not None:
            return list(self.chain_override.get(tier, []))
        chain = get_settings().chain(tier)
        if self.byok:
            gem = [c for c in chain if c[0] == "gemini"] or [("gemini", "gemini-3.5-flash-lite")]
            chain = [("gemini-byok", gem[0][1])] + chain
        return chain

    def configured(self) -> list[str]:
        return [p for p, prov in PROVIDERS.items() if prov.api_key()]

    # ------------------------------------------------------------------ main entry
    def complete_json(self, tier: str, system: str, user: str, schema: type[BaseModel], node: str = "",
                      ctx: dict | None = None) -> tuple[BaseModel, dict]:
        errors = []
        chain = self.chain(tier)
        for idx, (pname, model) in enumerate(chain):
            is_last = idx == len(chain) - 1
            byok = pname == "gemini-byok"
            provider = PROVIDERS["gemini" if byok else pname] if (byok or pname in PROVIDERS) else None
            if provider is None:
                continue
            key = provider.api_key(self.byok if byok else None)
            ck = f"{pname}:{model}"
            if not key:
                continue
            now = time.time()
            with _state_lock:
                if _circuit.get(ck, 0) > now or _unhealthy.get(ck, 0) > now:
                    errors.append(f"{ck}: skipped (cooling down)")
                    continue
            if not byok and budget().near_limit(pname, model):
                errors.append(f"{ck}: skipped (near budget)")
                continue
            try:
                return self._try_provider(provider, pname, model, key, system, user, schema, node, is_last)
            except _ProviderFailed as e:
                errors.append(f"{ck}: {e.kind}")
                self._note_error(ck, e)
                continue
        log.warning("all providers failed node=%s: %s", node, "; ".join(errors))
        raise NovaError("LLM_ALL_PROVIDERS_FAILED", "No AI provider could answer right now.")

    # ------------------------------------------------------------------ one provider
    def _try_provider(self, provider, pname, model, key, system, user, schema, node, is_last):
        messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        text, usage = self._call(provider, pname, model, key, messages, node, is_last)
        try:
            return self._validate(text, schema), usage
        except (ValueError, ValidationError) as e:
            err = str(e)[:600]
            repair = messages + [
                {"role": "assistant", "content": text[:4000]},
                {"role": "user", "content": f"Your last reply was not valid JSON for this schema: {err}. "
                                            f"Reply with JSON only."},
            ]
            text2, usage2 = self._call(provider, pname, model, key, repair, node, is_last)
            try:
                usage["prompt_tokens"] += usage2["prompt_tokens"]
                usage["completion_tokens"] += usage2["completion_tokens"]
                usage["repaired"] = True
                return self._validate(text2, schema), usage
            except (ValueError, ValidationError) as e2:
                raise _ProviderFailed("bad_output", detail=str(e2)[:200]) from e2

    @staticmethod
    def _validate(text: str, schema: type[BaseModel]) -> BaseModel:
        return schema.model_validate(extract_json(text))

    def _call(self, provider, pname, model, key, messages, node, is_last) -> tuple[str, dict]:
        ck = f"{pname}:{model}"
        # "model@effort" in LLM_CHAIN_* sets reasoning_effort for thinking models (e.g. gpt-oss@low).
        api_model, _, effort = model.partition("@")
        body: dict[str, Any] = {"model": api_model, "messages": messages, "temperature": 0.1,
                                "max_tokens": MAX_TOKENS.get(node, 800)}
        if effort:
            body["reasoning_effort"] = effort
        if provider.json_mode and ck not in _no_json_mode:
            body["response_format"] = {"type": "json_object"}
        url = f"{provider.base_url}/chat/completions"
        attempts_5xx = 0
        waited_429 = False
        while True:
            start = time.perf_counter()
            if not pname.endswith("byok"):
                budget().record(pname, model)
            try:
                resp = self.client.post(url, headers=provider.headers(key), json=body, timeout=TIMEOUT_S)
            except httpx.TimeoutException as e:
                # a slow model fails over at once (and cools down) instead of burning another 25 s on a retry
                raise _ProviderFailed("timeout", detail=type(e).__name__) from e
            except httpx.TransportError as e:
                if attempts_5xx == 0:
                    attempts_5xx += 1
                    time.sleep(1)
                    continue
                raise _ProviderFailed("timeout", detail=type(e).__name__) from e
            ms = int((time.perf_counter() - start) * 1000)
            status = resp.status_code
            log.info("llm call provider=%s model=%s node=%s status=%s ms=%s", pname, model, node, status, ms)
            if status == 200:
                data = resp.json()
                text = (data.get("choices") or [{}])[0].get("message", {}).get("content") or ""
                u = data.get("usage") or {}
                usage = {"provider": pname, "model": model, "prompt_tokens": int(u.get("prompt_tokens") or 0),
                         "completion_tokens": int(u.get("completion_tokens") or 0), "ms": ms}
                self.calls.append({"node": node, **usage})
                return text, usage
            low = resp.text.lower() if status == 400 else ""
            if status == 400 and "response_format" in body and (
                    "failed to validate json" in low or "json_validate_failed" in low):
                body.pop("response_format", None)  # model produced invalid JSON in strict mode: retry once in plain mode
                continue
            if status == 400 and "response_format" in body and "response_format" in low:
                _no_json_mode.add(ck)
                body.pop("response_format", None)
                continue
            if status == 429:
                ra = _retry_after(resp)
                if is_last and not waited_429 and ra is not None and ra <= 3:
                    waited_429 = True
                    time.sleep(ra)
                    continue
                raise _ProviderFailed("rate_limited", status, retry_after=ra)
            if status >= 500:
                if attempts_5xx == 0:
                    attempts_5xx += 1
                    time.sleep(1)
                    continue
                raise _ProviderFailed("server_error", status)
            if status in (400, 401, 402, 403, 404):
                raise _ProviderFailed("unhealthy", status, detail=_safe_detail(resp))
            raise _ProviderFailed("http_error", status)

    @staticmethod
    def _note_error(ck: str, e: _ProviderFailed) -> None:
        now = time.time()
        with _state_lock:
            if e.kind in ("rate_limited", "timeout"):
                _circuit[ck] = now + CIRCUIT_429_S
            elif e.kind == "unhealthy":
                _unhealthy[ck] = now + UNHEALTHY_S
            _last_error[ck.split(":")[0]] = {"model": ck.split(":", 1)[1], "kind": e.kind, "status": e.status,
                                             "detail": e.detail[:160], "at": int(now)}


def _safe_detail(resp: httpx.Response) -> str:
    try:
        msg = resp.json().get("error", {})
        msg = msg.get("message", "") if isinstance(msg, dict) else str(msg)
    except Exception:
        msg = resp.text
    return re.sub(r"(AIza|gsk_|sk-or-)[\w-]+", "***", str(msg))[:160]


def status() -> dict:
    s = get_settings()
    now = time.time()
    out = []
    for name, prov in PROVIDERS.items():
        models = sorted({m for tier in ("smart", "fast") for p, m in s.chain(tier) if p == name})
        out.append({
            "name": name, "label": prov.label, "configured": bool(prov.api_key()), "models": models,
            "cooling_down": [m for m in models if max(_circuit.get(f"{name}:{m}", 0),
                                                      _unhealthy.get(f"{name}:{m}", 0)) > now],
            "last_error": _last_error.get(name),
        })
    return {"providers": out, "usage": budget().usage(), "chains": {t: s.chain(t) for t in ("smart", "fast")}}


# ---------------------------------------------------------------- CLI: python -m backend.llm.gateway --ping
class _Hello(BaseModel):
    hello: str


def _ping() -> int:
    gw = LLMGateway()
    ok = True
    for name, prov in PROVIDERS.items():
        key = prov.api_key()
        if not key:
            print(f"{name:11s} not configured")
            continue
        model = next((m for t in ("fast", "smart") for p, m in get_settings().chain(t) if p == name), None)
        if not model:
            print(f"{name:11s} no model in LLM_CHAIN_*")
            continue
        try:
            text, usage = gw._call(prov, name, model, key, [
                {"role": "system", "content": 'Reply with JSON only: {"hello": "<one word>"}'},
                {"role": "user", "content": "Say hello."}], "ping", True)
            print(f"{name:11s} {model:32s} OK {usage['ms']} ms -> {extract_json(text)}")
        except Exception as e:
            ok = False
            print(f"{name:11s} {model:32s} FAILED: {getattr(e, 'kind', type(e).__name__)} "
                  f"{getattr(e, 'status', '')} {getattr(e, 'detail', '')}")
    return 0 if ok else 1


if __name__ == "__main__":
    if "--ping" in sys.argv:
        sys.exit(_ping())
    print("usage: python -m backend.llm.gateway --ping")
