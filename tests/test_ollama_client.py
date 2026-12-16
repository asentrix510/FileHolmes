"""Unit tests for OllamaClient using httpx.MockTransport (offline & deterministic)."""

from __future__ import annotations

import json

import httpx

from fileholmes.llm import OllamaClient


def test_ollama_client_lists_models_and_generates_response() -> None:
    captured_payload: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "llama3.2:3b"}]})
        if request.url.path == "/api/chat":
            captured_payload.update(json.loads(request.content.decode("utf-8")))
            return httpx.Response(
                200,
                json={"message": {"role": "assistant", "content": '{"ok": true}'}},
            )
        return httpx.Response(404)

    client = OllamaClient(
        model="llama3.2:3b",
        transport=httpx.MockTransport(handler),
    )

    assert client.is_available() is True
    assert client.list_models() == ["llama3.2:3b"]

    result = client.generate("System rules", "User query", temperature=0.0, json_mode=True)
    assert result.ok is True
    assert result.available is True
    assert result.text == '{"ok": true}'
    assert captured_payload["format"] == "json"
    assert captured_payload["stream"] is False


def test_ollama_client_handles_offline_timeout_and_missing_model() -> None:
    def offline_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Connection refused", request=request)

    offline = OllamaClient(transport=httpx.MockTransport(offline_handler))
    assert offline.is_available() is False
    assert offline.list_models() == []
    res_off = offline.generate("sys", "hi")
    assert res_off.ok is False
    assert res_off.available is False
    assert "not running" in (res_off.error or "")

    def timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("Timed out", request=request)

    slow = OllamaClient(timeout_seconds=5.0, transport=httpx.MockTransport(timeout_handler))
    res_timeout = slow.generate("sys", "hi")
    assert res_timeout.ok is False
    assert res_timeout.available is True
    assert "timed out" in (res_timeout.error or "").lower()

    def missing_model_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, text="model not found")

    missing = OllamaClient(model="unknown:1b", transport=httpx.MockTransport(missing_model_handler))
    res_404 = missing.generate("sys", "hi")
    assert res_404.ok is False
    assert "404" in (res_404.error or "")


def test_ollama_client_resolves_latest_tag_on_404() -> None:
    seen_models: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "llama3.2:latest"}]})
        if request.url.path == "/api/chat":
            payload = json.loads(request.content.decode("utf-8"))
            seen_models.append(payload["model"])
            if payload["model"] == "llama3.2:3b":
                return httpx.Response(404, text="model 'llama3.2:3b' not found")
            return httpx.Response(
                200,
                json={"message": {"role": "assistant", "content": "Resolved cleanly."}},
            )
        return httpx.Response(404)

    client = OllamaClient(model="llama3.2:3b", transport=httpx.MockTransport(handler))
    res = client.generate("sys", "hi")
    assert res.ok is True
    assert res.model == "llama3.2:latest"
    assert client.model_name == "llama3.2:latest"
    assert seen_models == ["llama3.2:3b", "llama3.2:latest"]
