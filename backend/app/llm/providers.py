import json
import logging
import re
import time
from dataclasses import dataclass

import httpx
from google import genai
from google.genai import types

log = logging.getLogger(__name__)
_SECRET_RE = re.compile(r"(AIza[0-9A-Za-z_-]{10,}|AQ\.[0-9A-Za-z_-]{10,}|(?<=key=)[^&\s]+)")


def _safe_err(exc: Exception) -> str:
    return _SECRET_RE.sub("[REDACTED]", str(exc))[:240]


class ProviderError(Exception):
    pass


@dataclass
class Completion:
    data: dict
    provider: str
    model: str
    latency_ms: int


def _parse_json(text: str) -> dict:
    text = _clean_text_regex(text.strip())
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, flags=re.DOTALL)
    if fence:
        text = fence.group(1)
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        raise ProviderError("model did not return a JSON object")
    try:
        return json.loads(text[start:end + 1])
    except json.JSONDecodeError as e:
        raise ProviderError(f"invalid JSON from model: {e}") from e


def _clean_text_regex(text: str) -> str:
    return re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()


class GeminiProvider:
    name = "gemini"

    def __init__(self, api_key: str, model: str, timeout: float = 25):
        self.api_key = api_key.strip()
        self.model = model
        self.timeout = timeout
        self._client = (
            genai.Client(
                api_key=self.api_key,
                http_options=types.HttpOptions(timeout=max(1000, int(timeout * 1000))),
            )
            if self.api_key
            else None
        )

    @property
    def configured(self) -> bool:
        return bool(self.api_key and self._client is not None)

    async def complete(self, system: str, prompt: str, schema: dict | None = None) -> Completion:
        if self._client is None or not self.configured:
            raise ProviderError("gemini not configured")
        cfg_kwargs: dict = {
            "system_instruction": system,
            "temperature": 0.2,
            "response_mime_type": "application/json",
            "max_output_tokens": 2048,
        }
        if schema:
            cfg_kwargs["response_json_schema"] = schema
        if self.model.startswith("gemini-2.5"):
            # Short structured answers; skip the hidden reasoning budget to keep latency low.
            cfg_kwargs["thinking_config"] = types.ThinkingConfig(thinking_budget=0)
        config = types.GenerateContentConfig(**cfg_kwargs)
        t0 = time.perf_counter()
        try:
            resp = await self._client.aio.models.generate_content(
                model=self.model,
                contents=prompt,
                config=config,
            )
        except Exception as e:
            raise ProviderError(f"gemini error ({type(e).__name__}): {_safe_err(e)}") from e
        text = getattr(resp, "text", None) or ""
        if not text:
            raise ProviderError("gemini returned empty response")
        return Completion(_parse_json(text), self.name, self.model, int((time.perf_counter() - t0) * 1000))

    async def ping(self) -> bool:
        return self.configured

    async def close(self) -> None:
        return None


class OllamaProvider:
    name = "ollama"

    def __init__(self, base_url: str, model: str, timeout: float = 150):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.client = httpx.AsyncClient(timeout=timeout)

    @property
    def configured(self) -> bool:
        return bool(self.base_url and self.model)

    def _http(self) -> httpx.AsyncClient:
        if self.client.is_closed:
            self.client = httpx.AsyncClient(timeout=self.client.timeout)
        return self.client

    async def complete(self, system: str, prompt: str, schema: dict | None = None) -> Completion:
        body = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
            "format": schema or "json",
            "stream": False,
            "think": False,
            "options": {"temperature": 0.2, "num_predict": 600},
        }
        t0 = time.perf_counter()
        try:
            r = await self._http().post(f"{self.base_url}/api/chat", json=body)
        except httpx.HTTPError as e:
            raise ProviderError(f"ollama unreachable: {e}") from e
        if r.status_code != 200:
            raise ProviderError(f"ollama HTTP {r.status_code}: {r.text[:200]}")
        text = r.json().get("message", {}).get("content", "")
        return Completion(_parse_json(text), self.name, self.model, int((time.perf_counter() - t0) * 1000))

    async def ping(self) -> bool:
        try:
            r = await self._http().get(f"{self.base_url}/api/tags", timeout=2)
            names = {m["name"] for m in r.json().get("models", [])}
            return self.model in names or f"{self.model}:latest" in names
        except (httpx.HTTPError, ValueError, KeyError, OSError):
            return False

    async def close(self) -> None:
        if not self.client.is_closed:
            await self.client.aclose()


class LLMRouter:
    """Tries providers in order. Returns None when every provider fails, so the
    caller can fall back to the rule-based answer."""

    def __init__(self, providers: list, mode: str = "auto"):
        self.providers = providers
        self.mode = mode
        self.available: dict[str, bool] = {}

    async def refresh(self) -> dict[str, bool]:
        if self.mode == "rules":
            self.available = {p.name: False for p in self.providers}
            return self.available
        for p in self.providers:
            # Skip redundant local Ollama probes when auto mode already has an active primary provider.
            if (
                self.mode == "auto"
                and p.name == "ollama"
                and any(self.available.get(prev.name) for prev in self.providers if prev is not p)
            ):
                self.available[p.name] = False
                continue
            self.available[p.name] = p.configured and await p.ping()
        return self.available

    async def close(self) -> None:
        for p in self.providers:
            close_fn = getattr(p, "close", None)
            if close_fn:
                await close_fn()

    def order(self) -> list:
        if self.mode == "rules":
            return []
        ps = [p for p in self.providers if self.available.get(p.name)]
        if self.mode in ("gemini", "ollama"):
            ps = [p for p in ps if p.name == self.mode]
        return ps

    @property
    def active(self) -> str:
        ps = self.order()
        return ps[0].name if ps else "rules"

    async def complete(self, system: str, prompt: str, schema: dict | None = None) -> tuple[Completion | None, list[str]]:
        errors: list[str] = []
        for p in self.order():
            try:
                return await p.complete(system, prompt, schema), errors
            except ProviderError as e:
                log.warning("%s failed: %s", p.name, e)
                errors.append(f"{p.name}: {e}")
        return None, errors

    def status(self) -> dict:
        return {
            "mode": self.mode,
            "active": self.active,
            "providers": [{"name": p.name, "model": p.model, "available": self.available.get(p.name, False)}
                          for p in self.providers],
        }
