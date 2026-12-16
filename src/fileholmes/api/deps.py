"""FastAPI dependency providers for settings, SQLite connections, embeddings, and LLM."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Request

from fileholmes.config import Settings, get_settings
from fileholmes.db import connect_db
from fileholmes.llm import LLMProvider, OllamaClient
from fileholmes.search import EmbeddingProvider, SentenceTransformerProvider


def get_app_settings(request: Request) -> Settings:
    """Return app-scoped Settings if attached to `app.state`, else default Settings."""
    settings = getattr(request.app.state, "settings", None)
    return settings if isinstance(settings, Settings) else get_settings()


SettingsDep = Annotated[Settings, Depends(get_app_settings)]


def get_db(settings: SettingsDep) -> Iterator[sqlite3.Connection]:
    """Yield a thread-local SQLite connection per request and close it afterward."""
    conn = connect_db(settings.resolved_db_path)
    try:
        yield conn
    finally:
        conn.close()


def get_embedding_provider(request: Request) -> EmbeddingProvider:
    """Return shared lazy-loaded embedding provider from `app.state`."""
    provider = getattr(request.app.state, "embedding_provider", None)
    if provider is None:
        provider = SentenceTransformerProvider()
        request.app.state.embedding_provider = provider
    return provider


def get_llm_provider(request: Request, settings: SettingsDep) -> LLMProvider:
    """Return shared OllamaClient or injected LLMProvider from `app.state`."""
    provider = getattr(request.app.state, "llm_provider", None)
    if provider is None:
        provider = OllamaClient(
            base_url=settings.ollama_base_url,
            model=settings.ollama_model,
            timeout_seconds=settings.ollama_timeout_seconds,
        )
        request.app.state.llm_provider = provider
    return provider


DbDep = Annotated[sqlite3.Connection, Depends(get_db)]
EmbeddingProviderDep = Annotated[EmbeddingProvider, Depends(get_embedding_provider)]
LLMProviderDep = Annotated[LLMProvider, Depends(get_llm_provider)]
