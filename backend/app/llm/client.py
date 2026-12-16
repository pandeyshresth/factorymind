"""Chhota sa provider-agnostic LLM client (sirf httpx, koi SDK nahi).

- provider="offline": koi API call nahi. `available()` False return karta hai aur
  baaki code deterministic fallback use karta hai (extractive answers, rule-based SQL).
  Isse project bina API key ke bhi demo aur test ho jata hai.
- provider="anthropic" / "openai": real LLM.

Har call ka latency/tokens/cost `llm_traces` table me jata hai.
"""
import json
import logging
import time
from dataclasses import dataclass

import httpx

from app.core.config import get_settings
from app.db.models import LLMTrace
from app.db.session import SessionLocal

log = logging.getLogger(__name__)

DEFAULT_MODELS = {"anthropic": "claude-haiku-5-5", "openai": "gpt-4o-mini"}
# USD per 1M tokens (input, output) — apne model ke hisaab se update karo
PRICES = {"anthropic": (1.0, 5.0), "openai": (0.15, 0.60)}


class LLMError(RuntimeError):
    pass


@dataclass
class LLMResult:
    text: str
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: float = 0.0


def available() -> bool:
    s = get_settings()
    if s.llm_provider == "anthropic":
        return bool(s.anthropic_api_key)
    if s.llm_provider == "openai":
        return bool(s.openai_api_key)
    return False


def _record(kind: str, provider: str, model: str, r: LLMResult) -> None:
    pin, pout = PRICES.get(provider, (0, 0))
    cost = (r.input_tokens * pin + r.output_tokens * pout) / 1_000_000
    try:
        with SessionLocal() as db:
            db.add(LLMTrace(kind=kind, provider=provider, model=model, latency_ms=r.latency_ms,
                            input_tokens=r.input_tokens, output_tokens=r.output_tokens, cost_usd=cost))
            db.commit()
    except Exception:  # tracing kabhi main request ko fail na kare
        log.exception("failed to record llm trace")


def complete(system: str, user: str, *, kind: str = "chat", max_tokens: int = 1024,
             temperature: float = 0.1) -> LLMResult:
    s = get_settings()
    if not available():
        raise LLMError("LLM provider not configured (offline mode)")
    model = s.llm_model or DEFAULT_MODELS[s.llm_provider]
    t0 = time.perf_counter()
    try:
        with httpx.Client(timeout=s.llm_timeout_s) as client:
            if s.llm_provider == "anthropic":
                resp = client.post(
                    "https://api.anthropic.com/v1/messages",
                    headers={"x-api-key": s.anthropic_api_key, "anthropic-version": "2023-06-01",
                             "content-type": "application/json"},
                    json={"model": model, "max_tokens": max_tokens, "temperature": temperature,
                          "system": system, "messages": [{"role": "user", "content": user}]},
                )
                resp.raise_for_status()
                data = resp.json()
                text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
                usage = data.get("usage", {})
                r = LLMResult(text, usage.get("input_tokens", 0), usage.get("output_tokens", 0))
            else:
                resp = client.post(
                    "https://api.openai.com/v1/chat/completions",
                    headers={"Authorization": f"Bearer {s.openai_api_key}"},
                    json={"model": model, "max_tokens": max_tokens, "temperature": temperature,
                          "messages": [{"role": "system", "content": system},
                                       {"role": "user", "content": user}]},
                )
                resp.raise_for_status()
                data = resp.json()
                text = data["choices"][0]["message"]["content"] or ""
                usage = data.get("usage", {})
                r = LLMResult(text, usage.get("prompt_tokens", 0), usage.get("completion_tokens", 0))
    except httpx.HTTPError as e:
        raise LLMError(f"LLM request failed: {e}") from e
    r.latency_ms = (time.perf_counter() - t0) * 1000
    _record(kind, s.llm_provider, model, r)
    return r


def complete_json(system: str, user: str, **kw) -> dict:
    """LLM se JSON maango aur parse karo (```json fences bhi handle)."""
    text = complete(system + "\nRespond with ONLY a valid JSON object.", user, **kw).text.strip()
    if text.startswith("```"):
        text = text.strip("`")
        text = text[text.find("{"):]
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        raise LLMError("LLM did not return JSON")
    try:
        return json.loads(text[start:end + 1])
    except json.JSONDecodeError as e:
        raise LLMError(f"Invalid JSON from LLM: {e}") from e
