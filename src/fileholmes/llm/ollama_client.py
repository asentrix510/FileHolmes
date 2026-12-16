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

    def _resolve_fallback_model(self) -> tuple[str | None, list[str]]:
        """Find a matching installed tag (for example `llama3.2:latest` for `llama3.2:3b`)."""
        installed = self.list_models()
        base = self._model.split(":", 1)[0]
        latest = f"{base}:latest"
        if latest in installed and latest != self._model:
            return latest, installed
        for candidate in installed:
            if (candidate == base or candidate.startswith(f"{base}:")) and candidate != self._model:
                return candidate, installed
        return None, installed

    def _post_chat(self, body: dict[str, Any]) -> dict[str, Any]:
        with self._make_client(timeout=self._timeout) as client:
            resp = client.post("/api/chat", json=body)
            resp.raise_for_status()
            return resp.json()

    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        temperature: float = 0.1,
        json_mode: bool = False,
    ) -> LLMResult:
        """Send a non-streaming chat completion request to Ollama with safe fallbacks."""
        active_model = self._model
        body: dict[str, Any] = {
            "model": active_model,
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
            data = self._post_chat(body)
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 404:
                fallback, installed = self._resolve_fallback_model()
                if fallback is not None:
                    logger.info(
                        "Resolved Ollama model '%s' to installed '%s'",
                        active_model,
                        fallback,
                    )
                    active_model = fallback
                    self._model = fallback
                    body["model"] = fallback
                    try:
                        data = self._post_chat(body)
                    except httpx.TimeoutException:
                        logger.warning(
                            "Ollama request timed out after %.1fs on '%s'",
                            self._timeout,
                            fallback,
                        )
                        return LLMResult(
                            ok=False,
                            text="",
                            model=fallback,
                            available=True,
                            error=f"Local model timed out after {self._timeout:.0f}s.",
                        )
                    except (httpx.HTTPError, ValueError) as retry_exc:
                        return LLMResult(
                            ok=False,
                            text="",
                            model=fallback,
                            available=True,
                            error=f"Ollama error while calling '{fallback}': {retry_exc}",
                        )
                else:
                    detail = exc.response.text[:200] if exc.response is not None else str(exc)
                    logger.warning("Ollama HTTP error %s: %s", exc.response.status_code, detail)
                    hint = f" Installed: {', '.join(installed)}." if installed else ""
                    return LLMResult(
                        ok=False,
                        text="",
                        model=active_model,
                        available=True,
                        error=(
                            f"Ollama error ({exc.response.status_code}): "
                            f"model '{active_model}' may not be pulled.{hint}"
                        ),
                    )
            else:
                detail = exc.response.text[:200] if exc.response is not None else str(exc)
                logger.warning("Ollama HTTP error %s: %s", exc.response.status_code, detail)
                return LLMResult(
                    ok=False,
                    text="",
                    model=active_model,
                    available=True,
                    error=(
                        f"Ollama error ({exc.response.status_code}): "
                        f"model '{active_model}' may not be pulled."
                    ),
                )
        except httpx.ConnectError:
            logger.warning("Ollama server is unreachable at %s", self._base_url)
            return LLMResult(
                ok=False,
                text="",
                model=active_model,
                available=False,
                error="Local Ollama server is not running. Start Ollama to enable AI answers.",
            )
        except httpx.TimeoutException:
            logger.warning("Ollama request timed out after %.1fs", self._timeout)
            return LLMResult(
                ok=False,
                text="",
                model=active_model,
                available=True,
                error=f"Local model timed out after {self._timeout:.0f}s.",
            )
        except (httpx.HTTPError, ValueError) as exc:
            return LLMResult(
                ok=False,
                text="",
                model=active_model,
                available=False,
                error=f"Unexpected Ollama communication error: {exc}",
            )

        message = data.get("message") if isinstance(data, dict) else None
        content = message.get("content", "") if isinstance(message, dict) else ""
        if not isinstance(content, str) or not content.strip():
            return LLMResult(
                ok=False,
                text="",
                model=active_model,
                available=True,
                error="Ollama returned an empty response.",
            )

        return LLMResult(ok=True, text=content.strip(), model=active_model, available=True)
