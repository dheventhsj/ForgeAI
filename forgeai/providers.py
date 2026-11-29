"""Model-provider abstraction with a bounded local-only Ollama adapter."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from functools import lru_cache
from typing import Protocol


@dataclass(frozen=True)
class ProviderResult:
    content: str
    prompt_tokens: int
    completion_tokens: int
    provider: str
    model: str


class ModelProvider(Protocol):
    name: str
    model: str

    def chat(self, system: str, user: str) -> ProviderResult: ...


class ProviderError(RuntimeError):
    """A bounded model call failed or returned invalid data."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class OllamaProvider:
    name = "ollama"

    def __init__(self, base_url: str = "http://127.0.0.1:11434", model: str = "qwen2.5:3b", timeout: float = 45.0, context_length: int = 4096):
        parsed = urllib.parse.urlparse(base_url)
        if parsed.scheme != "http" or parsed.hostname not in {"localhost", "127.0.0.1", "::1"} or parsed.port != 11434:
            raise ValueError("Ollama must use the local HTTP endpoint on port 11434")
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = min(max(float(timeout), 1.0), 120.0)
        self.context_length = min(max(int(context_length), 512), 32768)
        self._preflight_status: bool | None = None

    def preflight(self) -> None:
        if self._preflight_status is True:
            return
        if self._preflight_status is False:
            raise ProviderError("Ollama endpoint or configured model is unavailable")
        request = urllib.request.Request(self.base_url + "/api/tags", method="GET")
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())
        try:
            with opener.open(request, timeout=min(3.0, self.timeout)) as response:
                data = json.loads(response.read(500_000))
            models = {entry.get("name") for entry in data.get("models", []) if isinstance(entry, dict)}
            self._preflight_status = self.model in models
        except (OSError, TimeoutError, urllib.error.URLError, json.JSONDecodeError):
            self._preflight_status = False
        if not self._preflight_status:
            raise ProviderError("Ollama endpoint or configured model is unavailable; check the local service and pull the model")

    def chat(self, system: str, user: str) -> ProviderResult:
        self.preflight()
        payload = {"model": self.model, "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}], "stream": False, "format": "json", "options": {"temperature": 0, "num_ctx": self.context_length}}
        request = urllib.request.Request(self.base_url + "/api/chat", data=json.dumps(payload).encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST")
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())
        try:
            with opener.open(request, timeout=self.timeout) as response:
                data = json.loads(response.read(2_000_000))
        except (OSError, TimeoutError, urllib.error.URLError, json.JSONDecodeError) as exc:
            raise ProviderError(f"Local Ollama request failed: {type(exc).__name__}") from exc
        content = data.get("message", {}).get("content")
        if not isinstance(content, str) or not content.strip():
            raise ProviderError("Local Ollama returned no message content")
        return ProviderResult(content, int(data.get("prompt_eval_count", 0)), int(data.get("eval_count", 0)), self.name, self.model)


@lru_cache(maxsize=8)
def _cached_ollama(base_url: str, model: str, timeout: float, context_length: int) -> OllamaProvider:
    return OllamaProvider(base_url, model, timeout, context_length)


def provider_from_environment() -> ModelProvider | None:
    name = os.getenv("FORGEAI_MODEL_PROVIDER", "deterministic").strip().lower()
    if name in {"", "deterministic", "none"}:
        return None
    if name != "ollama":
        raise ValueError("FORGEAI_MODEL_PROVIDER must be deterministic or ollama")
    return _cached_ollama(
        os.getenv("FORGEAI_OLLAMA_BASE_URL", "http://127.0.0.1:11434"),
        os.getenv("FORGEAI_OLLAMA_MODEL", "qwen2.5:3b"),
        float(os.getenv("FORGEAI_OLLAMA_TIMEOUT", "45")),
        int(os.getenv("FORGEAI_OLLAMA_CONTEXT", "4096")),
    )


def provider_profile(provider_name: str | None = None) -> dict[str, object]:
    name = (provider_name or os.getenv("FORGEAI_MODEL_PROVIDER", "deterministic")).strip().lower()
    if name in {"", "deterministic", "none"}:
        return {"provider": "deterministic-evidence-runtime", "model": "none", "temperature": 0, "fallback": "abstain"}
    if name != "ollama":
        raise ValueError("Model provider must be deterministic or ollama")
    return {"provider": "ollama", "model": os.getenv("FORGEAI_OLLAMA_MODEL", "qwen2.5:3b"), "temperature": 0, "context_length": min(max(int(os.getenv("FORGEAI_OLLAMA_CONTEXT", "4096")), 512), 32768), "timeout_seconds": min(max(float(os.getenv("FORGEAI_OLLAMA_TIMEOUT", "45")), 1.0), 120.0), "fallback": "abstain"}

