"""
PoC-02 — OpenRouter client (PROTOTYPE / NOT FOR PRODUCTION).

OpenRouter LLM client for the Agentic Intelligence Lab PoC-02.
- stdlib-only (urllib): throwaway by design, no dependencies to manage.
- Key comes ONLY from the environment (OPENROUTER_API_KEY) or the repo .env
  file. The key is NEVER written to logs, evidence files, or exceptions.
- Retry with exponential backoff on 429/5xx (honours Retry-After when present).

This module is disposable: the production orchestrator (ADR-0002) may reuse
the request/response shape but not this file.
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

API_URL = "https://openrouter.ai/api/v1/chat/completions"
MODELS_URL = "https://openrouter.ai/api/v1/models"
USER_AGENT = "AgiLab-PoC-02 (prototype; not production)"

# Mask any OpenRouter key that accidentally leaks into text we persist.
_KEY_RE = re.compile(r"sk-or-[A-Za-z0-9\-]{8,}")


def redact(text: str) -> str:
    """Mask OpenRouter keys anywhere in a string (defence in depth)."""
    return _KEY_RE.sub("sk-or-REDACTED", str(text))


class ConfigError(RuntimeError):
    """Missing/misconfigured environment (e.g. no API key)."""


def load_api_key() -> str:
    """Key from env first, then the repo .env. Never from code or argv."""
    key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if key:
        return key
    env_file = Path(__file__).resolve().parents[2] / ".env"
    if env_file.exists():
        for line in env_file.read_text().splitlines():
            line = line.strip()
            if line.startswith("OPENROUTER_API_KEY="):
                key = line.split("=", 1)[1].strip().strip('"').strip("'")
                if key:
                    return key
    raise ConfigError(
        "OPENROUTER_API_KEY not set (env) and not present in the repo .env. "
        "Add the real key to the repo .env (already gitignored) or the environment. "
        "No value will ever be printed."
    )


@dataclass
class CallResult:
    """One LLM call: timing, usage, cost, and the raw (redacted) payload."""
    model: str
    latency_ms: int
    status: str  # ok | http_error | network_error | config_error
    attempts: int = 1
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    cost_usd: float = 0.0
    error: str | None = None
    payload: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "model": self.model,
            "latency_ms": self.latency_ms,
            "status": self.status,
            "attempts": self.attempts,
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "total_tokens": self.total_tokens,
            "cost_usd": round(self.cost_usd, 8),
            "error": redact(self.error) if self.error else None,
            "payload": self.payload,
        }


class OpenRouterClient:
    """Minimal OpenRouter client: chat completions + tool calling."""

    def __init__(
        self,
        api_key: str | None = None,
        *,
        timeout_s: int = 120,
        max_attempts: int = 4,
        base_backoff_s: float = 2.0,
        prices: dict[str, tuple[float, float]] | None = None,
    ):
        self.api_key = api_key or load_api_key()
        self.timeout_s = timeout_s
        self.max_attempts = max_attempts
        self.base_backoff_s = base_backoff_s
        # model id -> (usd per 1M input, usd per 1M output). Fallback to a
        # conservative estimate when a model is missing.
        self.prices = prices or {}
        self._unknown_prices: set[str] = set()

    # ------------------------------------------------------------------ http
    def _post(self, body: dict[str, Any], url: str = API_URL) -> tuple[int, dict]:
        """POST JSON; returns (http_status, parsed_json). Raises on network error."""
        req = urllib.request.Request(
            url,
            data=json.dumps(body).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
                "User-Agent": USER_AGENT,
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))

    def _post_with_retry(self, body: dict[str, Any]) -> tuple[int, dict]:
        """Retry 429/5xx with exponential backoff. 4xx (auth etc.) are fatal."""
        last_err: Exception | None = None
        for attempt in range(1, self.max_attempts + 1):
            try:
                status, data = self._post(body)
                return status, data
            except urllib.error.HTTPError as e:
                detail = ""
                try:
                    detail = e.read().decode("utf-8", "replace")[:800]
                except Exception:
                    pass
                if e.code in (429, 500, 502, 503, 504) and attempt < self.max_attempts:
                    retry_after = e.headers.get("Retry-After")
                    delay = (
                        float(retry_after)
                        if retry_after and retry_after.isdigit()
                        else self.base_backoff_s * (2 ** (attempt - 1))
                    )
                    time.sleep(min(delay, 30.0))
                    last_err = e
                    continue
                raise RuntimeError(f"HTTP {e.code}: {redact(detail)}") from e
            except (urllib.error.URLError, TimeoutError, OSError) as e:
                if attempt < self.max_attempts:
                    time.sleep(self.base_backoff_s * (2 ** (attempt - 1)))
                    last_err = e
                    continue
                raise
        raise RuntimeError(f"retries exhausted: {last_err}")

    # ------------------------------------------------------------------ calls
    def chat(
        self,
        model: str,
        messages: list[dict[str, Any]],
        *,
        tools: list[dict[str, Any]] | None = None,
        max_tokens: int | None = None,
        temperature: float | None = None,
        models_fallback: list[str] | None = None,
    ) -> CallResult:
        """One chat completion (optionally with tool schemas). Measures everything."""
        body: dict[str, Any] = {
            "model": model,
            "messages": messages,
        }
        if tools:
            body["tools"] = tools
        if max_tokens is not None:
            body["max_tokens"] = max_tokens
        if temperature is not None:
            body["temperature"] = temperature
        if models_fallback:
            # OpenRouter native fallback: try each model in order.
            body["models"] = [model, *models_fallback]

        started = time.perf_counter()
        try:
            status, data = self._post_with_retry(body)
        except Exception as e:  # noqa: BLE001 — PoC: report, don't crash the matrix
            return CallResult(
                model=model,
                latency_ms=int((time.perf_counter() - started) * 1000),
                status="network_error" if "HTTP" not in str(e) else "http_error",
                error=str(e),
            )
        latency_ms = int((time.perf_counter() - started) * 1000)

        usage = data.get("usage", {}) if isinstance(data, dict) else {}
        prompt_tok = int(usage.get("prompt_tokens", 0) or 0)
        comp_tok = int(usage.get("completion_tokens", 0) or 0)

        if "error" in data and isinstance(data["error"], dict):
            return CallResult(
                model=model,
                latency_ms=latency_ms,
                status="http_error",
                prompt_tokens=prompt_tok,
                completion_tokens=comp_tok,
                total_tokens=prompt_tok + comp_tok,
                error=json.dumps(data["error"], ensure_ascii=False),
                payload=redacted(data),
            )

        cost = self._cost(model, prompt_tok, comp_tok)
        return CallResult(
            model=model,
            latency_ms=latency_ms,
            status="ok",
            prompt_tokens=prompt_tok,
            completion_tokens=comp_tok,
            total_tokens=prompt_tok + comp_tok,
            cost_usd=cost,
            payload=redacted(data),
        )

    def _cost(self, model: str, prompt_tok: int, comp_tok: int) -> float:
        pin, pout = self.prices.get(model, (0.02, 0.10))
        if model not in self.prices and model not in self._unknown_prices:
            self._unknown_prices.add(model)  # silence repeat; price table is authoritative in report
        return prompt_tok / 1e6 * pin + comp_tok / 1e6 * pout

    # ------------------------------------------------------------- utilities
    @staticmethod
    def redact_text(obj: Any) -> Any:
        return redacted(obj)

    def fetch_model_pricing(self, ids: list[str]) -> dict[str, tuple[float, float]]:
        """Pull live pricing for the given model ids from the public catalog
        (no API key needed). Used to keep the cost table real."""
        try:
            req = urllib.request.Request(MODELS_URL, headers={"User-Agent": USER_AGENT})
            data = json.loads(urllib.request.urlopen(req, timeout=60).read())
        except Exception:
            return {}
        out: dict[str, tuple[float, float]] = {}
        for m in data.get("data", []):
            mid = m.get("id")
            if mid in ids:
                p = m.get("pricing", {})
                try:
                    pin = float(p.get("prompt", 0))
                    pout = float(p.get("completion", 0))
                except (TypeError, ValueError):
                    continue
                if pin <= 0 or pout <= 0:
                    continue  # router/variable pricing ("-1"): not costable
                # Catalog is per-token; normalize to USD per 1M tokens so
                # _cost() (tokens/1e6 * price) and the default table agree.
                out[mid] = (pin * 1e6, pout * 1e6)
        return out


def redacted(obj: Any) -> Any:
    """Deep-copy with any sk-or-... key masked (applied to every persisted payload)."""

    def walk(o: Any) -> Any:
        if isinstance(o, str):
            return _KEY_RE.sub("sk-or-REDACTED", o)
        if isinstance(o, dict):
            return {k: walk(v) for k, v in o.items()}
        if isinstance(o, list):
            return [walk(v) for v in o]
        return o

    return walk(obj)
