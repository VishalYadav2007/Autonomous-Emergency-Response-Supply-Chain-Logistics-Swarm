import json
import logging
import re
import time
from dataclasses import dataclass

import httpx

log = logging.getLogger(__name__)


class ProviderError(Exception):
    pass


@dataclass
class Completion:
    data: dict
    provider: str
    model: str
    latency_ms: int


def _parse_json(text: str) -> dict:
    text = text.strip()
    # Some local models wrap output in <think> blocks or code fences.
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, flags=re.S)
    if fence:
        text = fence.group(1)
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        raise ProviderError("model did not return a JSON object")
    try:
        return json.loads(text[start:end + 1])
    except json.JSONDecodeError as e:
        raise ProviderError(f"invalid JSON from model: {e}") from e


class GeminiProvider:
    name = "gemini"
    url = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

    def __init__(self, api_key: str, model: str, timeout: float = 25):
        self.api_key = api_key
        self.model = model
        self.client = httpx.AsyncClient(timeout=timeout)

    @property
    def configured(self) -> bool:
        return bool(self.api_key)

    async def complete(self, system: str, prompt: str, schema: dict | None = None) -> Completion:
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.2, "responseMimeType": "application/json",
                                 "maxOutputTokens": 2048},
        }
        if schema:
            body["generationConfig"]["responseJsonSchema"] = schema
        if self.model.startswith("gemini-2.5"):
            # Short structured answers; skip the hidden reasoning budget to keep latency low.
            body["generationConfig"]["thinkingConfig"] = {"thinkingBudget": 0}
        t0 = time.perf_counter()
        try:
            r = await self.client.post(self.url.format(model=self.model), json=body,
                                       headers={"x-goog-api-key": self.api_key})
        except httpx.HTTPError as e:
            raise ProviderError(f"gemini unreachable: {e}") from e
        if r.status_code != 200:
            raise ProviderError(f"gemini HTTP {r.status_code}: {r.text[:200]}")
        try:
            text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
        except (KeyError, IndexError) as e:
            raise ProviderError("gemini returned no candidates") from e
        return Completion(_parse_json(text), self.name, self.model, int((time.perf_counter() - t0) * 1000))

    async def ping(self) -> bool:
        return self.configured


class OllamaProvider:
    name = "ollama"

    def __init__(self, base_url: str, model: str, timeout: float = 150):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.client = httpx.AsyncClient(timeout=timeout)

    @property
    def configured(self) -> bool:
        return bool(self.base_url and self.model)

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
            r = await self.client.post(f"{self.base_url}/api/chat", json=body)
        except httpx.HTTPError as e:
            raise ProviderError(f"ollama unreachable: {e}") from e
        if r.status_code != 200:
            raise ProviderError(f"ollama HTTP {r.status_code}: {r.text[:200]}")
        text = r.json().get("message", {}).get("content", "")
        return Completion(_parse_json(text), self.name, self.model, int((time.perf_counter() - t0) * 1000))

    async def ping(self) -> bool:
        try:
            r = await self.client.get(f"{self.base_url}/api/tags", timeout=2)
            names = {m["name"] for m in r.json().get("models", [])}
            return self.model in names or f"{self.model}:latest" in names
        except Exception:
            return False


class LLMRouter:
    """Tries providers in order. Returns None when every provider fails, so the
    caller can fall back to the rule-based answer."""

    def __init__(self, providers: list, mode: str = "auto"):
        self.providers = providers
        self.mode = mode
        self.available: dict[str, bool] = {}

    async def refresh(self) -> dict[str, bool]:
        for p in self.providers:
            self.available[p.name] = p.configured and await p.ping()
        return self.available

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
        errors = []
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
