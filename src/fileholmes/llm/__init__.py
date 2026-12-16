"""Local LLM client, RAG assistant, and contextual classifier modules."""

from fileholmes.llm.ollama_client import LLMProvider, LLMResult, OllamaClient

__all__ = ["LLMProvider", "LLMResult", "OllamaClient"]
