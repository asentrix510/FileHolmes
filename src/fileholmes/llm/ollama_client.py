"""Local LLM client wrapper for Ollama with timeouts and offline fallback."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Protocol

import httpx

logger = logging.getLogger("fileholmes.llm.ollama")


@dataclass(frozen=True, slots=True)
class LLMResult:
    """Normalized response returned by any local LLM provider."""

    ok: bool
    text: str
    model: str
    available: bool = True
    error: str | None = None


class LLMProvider(Protocol):
    """Protocol implemented by OllamaClient and deterministic test fakes."""

    @property
    def model_name(self) -> str: ...

    def is_available(self) -> bool: ...

    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        temperature: float = 0.1,
        json_mode: bool = False,
    ) -> LLMResult: ...


class OllamaClient:
    """HTTP client talking to a local Ollama runtime (`127.0.0.1:11434` by default)."""

    def __init__(
        self,
        *,
        base_url: str = "http://127.0.0.1:11434",
        model: str = "llama3.2:3b",
        timeout_seconds: float = 30.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._timeout = timeout_seconds
        self._transport = transport

    @property
    def model_name(self) -> str:
        return self._model

    def _make_client(self, timeout: float) -> httpx.Client:
        return httpx.Client(
            base_url=self._base_url,
            timeout=timeout,
            transport=self._transport,
        )

    def list_models(self) -> list[str]:
        """Return installed Ollama model names, or `[]` if Ollama is unreachable."""
        try:
            with self._make_client(timeout=min(3.0, self._timeout)) as client:
                resp = client.get("/api/tags")
                resp.raise_for_status()
                payload = resp.json()
                models = payload.get("models", [])
                return [str(m["name"]) for m in models if isinstance(m, dict) and "name" in m]
        except (httpx.HTTPError, ValueError) as exc:
            logger.debug("Ollama unavailable while listing models: %s", exc)
            return []

    def is_available(self) -> bool:
        """Check quickly whether the local Ollama server responds."""
        try:
            with self._make_client(timeout=min(2.0, self._timeout)) as client:
                resp = client.get("/api/tags")
                return resp.status_code == 200
        except httpx.HTTPError:
            return False

    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        temperature: float = 0.1,
        json_mode: bool = False,
    ) -> LLMResult:
        """Send a non-streaming chat completion request to Ollama with safe fallbacks."""
        body: dict[str, Any] = {
            "model": self._model,
            "stream": False,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "options": {"temperature": temperature},
        }
        if json_mode:
            body["format"] = "json"

        try:
            with self._make_client(timeout=self._timeout) as client:
                resp = client.post("/api/chat", json=body)
                resp.raise_for_status()
                data = resp.json()
        except httpx.ConnectError:
            logger.warning("Ollama server is unreachable at %s", self._base_url)
            return LLMResult(
                ok=False,
                text="",
                model=self._model,
                available=False,
                error="Local Ollama server is not running. Start Ollama to enable AI answers.",
            )
        except httpx.TimeoutException:
            logger.warning("Ollama request timed out after %.1fs", self._timeout)
            return LLMResult(
                ok=False,
                text="",
                model=self._model,
                available=True,
                error=f"Local model timed out after {self._timeout:.0f}s.",
            )
        except httpx.HTTPStatusError as exc:
            detail = exc.response.text[:200] if exc.response is not None else str(exc)
            logger.warning("Ollama HTTP error %s: %s", exc.response.status_code, detail)
            return LLMResult(
                ok=False,
                text="",
                model=self._model,
                available=True,
                error=(
                    f"Ollama error ({exc.response.status_code}): "
                    f"model '{self._model}' may not be pulled."
                ),
            )
        except (httpx.HTTPError, ValueError) as exc:
            return LLMResult(
                ok=False,
                text="",
                model=self._model,
                available=False,
                error=f"Unexpected Ollama communication error: {exc}",
            )

        message = data.get("message") if isinstance(data, dict) else None
        content = message.get("content", "") if isinstance(message, dict) else ""
        if not isinstance(content, str) or not content.strip():
            return LLMResult(
                ok=False,
                text="",
                model=self._model,
                available=True,
                error="Ollama returned an empty response.",
            )

        return LLMResult(ok=True, text=content.strip(), model=self._model, available=True)
