"""Optional LLM-based contextual document classification for ambiguous files."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from typing import Literal

from fileholmes.llm.ollama_client import LLMProvider

DocumentTopic = Literal[
    "academic_material",
    "research_paper",
    "project_documentation",
    "resume",
    "financial_document",
    "personal_document",
    "other",
]

_VALID_TOPICS: frozenset[str] = frozenset(
    {
        "academic_material",
        "research_paper",
        "project_documentation",
        "resume",
        "financial_document",
        "personal_document",
        "other",
    }
)

_CLASSIFIER_SYSTEM_PROMPT = """You classify a document by its filename and excerpt.
Allowed categories:
- academic_material
- research_paper
- project_documentation
- resume
- financial_document
- personal_document
- other

Respond strictly as JSON:
{"category": "<one allowed category>", "confidence": 0.0-1.0, "reason": "<short reason>"}"""


@dataclass(frozen=True, slots=True)
class ContextualClassification:
    """Result of optional AI contextual document classification."""

    file_id: int
    topic: DocumentTopic
    confidence: float
    reason: str
    used_llm: bool


def classify_document_contextually(
    conn: sqlite3.Connection,
    file_id: int,
    llm: LLMProvider,
) -> ContextualClassification:
    """Classify an extracted document into a semantic sub-category using `llm`."""
    row = conn.execute(
        """
        SELECT f.name, f.extension, d.extracted_text, d.extraction_status
        FROM files f
        LEFT JOIN documents d ON d.file_id = f.id
        WHERE f.id = ? AND f.scan_status = 'indexed'
        """,
        (file_id,),
    ).fetchone()

    if row is None:
        raise ValueError(f"Indexed file {file_id} not found")

    text: str = row["extracted_text"] or ""
    if not text.strip():
        return ContextualClassification(
            file_id=file_id,
            topic="other",
            confidence=0.0,
            reason="No extracted text available for contextual classification.",
            used_llm=False,
        )

    excerpt = text[:1500].strip()
    user_prompt = f"Filename: {row['name']}\nExtension: {row['extension']}\n\nExcerpt:\n{excerpt}"
    res = llm.generate(_CLASSIFIER_SYSTEM_PROMPT, user_prompt, temperature=0.0, json_mode=True)
    if not res.ok:
        return ContextualClassification(
            file_id=file_id,
            topic="other",
            confidence=0.0,
            reason=res.error or "Local LLM unavailable.",
            used_llm=False,
        )

    try:
        parsed = json.loads(res.text)
        raw_cat = str(parsed.get("category", "other")).strip().lower()
        topic: DocumentTopic = raw_cat if raw_cat in _VALID_TOPICS else "other"  # type: ignore[assignment]
        confidence = max(0.0, min(1.0, float(parsed.get("confidence", 0.5))))
        reason = str(parsed.get("reason", "Classified from extracted document excerpt.")).strip()
        return ContextualClassification(
            file_id=file_id,
            topic=topic,
            confidence=round(confidence, 2),
            reason=reason or "Classified from extracted document excerpt.",
            used_llm=True,
        )
    except (ValueError, TypeError):
        return ContextualClassification(
            file_id=file_id,
            topic="other",
            confidence=0.0,
            reason="Could not parse structured JSON from local model.",
            used_llm=True,
        )
