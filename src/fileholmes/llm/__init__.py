"""Local LLM client, RAG assistant, and contextual classifier modules."""

from fileholmes.llm.ollama_client import LLMProvider, LLMResult, OllamaClient
from fileholmes.llm.rag import (
    RagResponse,
    RetrievedSource,
    answer_question,
    build_rag_context,
    verify_citations,
)

__all__ = [
    "LLMProvider",
    "LLMResult",
    "OllamaClient",
    "RagResponse",
    "RetrievedSource",
    "answer_question",
    "build_rag_context",
    "verify_citations",
]
