"""AI Assistant RAG chat and optional contextual document classification routes."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

from fileholmes.api.deps import DbDep, EmbeddingProviderDep, LLMProviderDep
from fileholmes.api.schemas import (
    AssistantChatRequest,
    AssistantChatResponse,
    AssistantStatusResponse,
    CitationResponse,
    ContextualClassificationResponse,
)
from fileholmes.llm import OllamaClient, answer_question, classify_document_contextually
from fileholmes.search import SearchFilters

router = APIRouter(prefix="/api", tags=["assistant"])


@router.get("/assistant/status", response_model=AssistantStatusResponse)
def assistant_status(llm: LLMProviderDep) -> AssistantStatusResponse:
    available = llm.is_available()
    installed = llm.list_models() if isinstance(llm, OllamaClient) and available else []
    return AssistantStatusResponse(
        available=available,
        model=llm.model_name,
        installed_models=installed,
    )


@router.post("/assistant/chat", response_model=AssistantChatResponse)
def assistant_chat(
    payload: AssistantChatRequest,
    conn: DbDep,
    provider: EmbeddingProviderDep,
    llm: LLMProviderDep,
) -> AssistantChatResponse:
    filters = SearchFilters(category=payload.category, extension=payload.extension)
    res = answer_question(
        conn,
        payload.question,
        llm,
        embedding_provider=provider,
        filters=filters,
        top_k=payload.top_k,
    )
    return AssistantChatResponse(
        answer=res.answer,
        citations=[
            CitationResponse(
                source_index=c.source_index,
                file_id=c.file_id,
                path=str(c.path),
                name=c.name,
                category=c.category,
                excerpt=c.excerpt,
                score=c.score,
            )
            for c in res.citations
        ],
        unverified_warnings=list(res.unverified_warnings),
        model=res.model,
        used_fallback=res.used_fallback,
        llm_available=res.llm_available,
    )


@router.post("/classify/{file_id}", response_model=ContextualClassificationResponse)
def classify_file_contextually(
    file_id: int,
    conn: DbDep,
    llm: LLMProviderDep,
) -> ContextualClassificationResponse:
    try:
        res = classify_document_contextually(conn, file_id, llm)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    return ContextualClassificationResponse(
        file_id=res.file_id,
        topic=res.topic,
        confidence=res.confidence,
        reason=res.reason,
        used_llm=res.used_llm,
    )
