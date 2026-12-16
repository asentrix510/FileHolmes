"""Unit and grounding tests for RAG answer_question and optional LLM classifier."""

from __future__ import annotations

from pathlib import Path

from fileholmes.config import Settings
from fileholmes.db import FileRepository, connect_db, initialize_schema
from fileholmes.extract import ingest_documents
from fileholmes.llm import LLMResult, answer_question, classify_document_contextually
from fileholmes.scanner import scan_and_index
from fileholmes.search import sync_fts_index


class FakeLLMProvider:
    def __init__(self, reply: str = "", *, ok: bool = True, available: bool = True) -> None:
        self.model_name = "fake-llama3.2"
        self._reply = reply
        self._ok = ok
        self._available = available
        self.calls: int = 0

    def is_available(self) -> bool:
        return self._available

    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        temperature: float = 0.1,
        json_mode: bool = False,
    ) -> LLMResult:
        self.calls += 1
        if not self._ok:
            return LLMResult(
                ok=False,
                text="",
                model=self.model_name,
                available=self._available,
                error="Offline test error",
            )
        return LLMResult(ok=True, text=self._reply, model=self.model_name, available=True)


def test_answer_question_grounds_citations_and_handles_no_match_and_offline(
    tmp_path: Path,
) -> None:
    workspace = tmp_path / "docs"
    workspace.mkdir()
    notes = workspace / "os_notes.txt"
    notes.write_text("Round robin uses a fixed time quantum for CPU scheduling.", encoding="utf-8")

    settings = Settings(data_dir=tmp_path / "app")
    conn = connect_db(settings.resolved_db_path)

    try:
        initialize_schema(conn)
        scan_and_index([workspace], settings, FileRepository(conn))
        ingest_documents(conn)
        sync_fts_index(conn)

        # 1. Grounded answer cites [1] and returns verified file reference.
        good_llm = FakeLLMProvider("Round robin uses a fixed time quantum [1].")
        res_ok = answer_question(conn, "How does round robin scheduling work?", good_llm)
        assert res_ok.used_fallback is False
        assert res_ok.unverified_warnings == ()
        assert len(res_ok.citations) == 1
        assert res_ok.citations[0].name == "os_notes.txt"

        # 2. Unrelated query skips LLM call altogether (zero hallucination risk).
        res_none = answer_question(conn, "chocolate banana smoothie recipe", good_llm)
        assert res_none.used_fallback is True
        assert res_none.citations == ()
        assert good_llm.calls == 1  # NOT incremented!

        # 3. Offline LLM still returns relevant file fallback.
        offline_llm = FakeLLMProvider(ok=False, available=False)
        res_off = answer_question(conn, "round robin", offline_llm)
        assert res_off.used_fallback is True
        assert res_off.llm_available is False
        assert len(res_off.citations) == 1
        assert "os_notes.txt" in res_off.answer
    finally:
        conn.close()


def test_contextual_classifier_parses_structured_json_and_handles_invalid_topic(
    tmp_path: Path,
) -> None:
    workspace = tmp_path / "files"
    workspace.mkdir()
    cv = workspace / "document1.txt"
    cv.write_text("Experience: 2 years Python, FastAPI, SQLite, React.", encoding="utf-8")

    settings = Settings(data_dir=tmp_path / "app")
    conn = connect_db(settings.resolved_db_path)
    try:
        initialize_schema(conn)
        scan_and_index([workspace], settings, FileRepository(conn))
        ingest_documents(conn)

        file_id = int(conn.execute("SELECT id FROM files").fetchone()["id"])
        llm = FakeLLMProvider(
            '{"category": "resume", "confidence": 0.94, "reason": "Lists job experience."}'
        )
        classified = classify_document_contextually(conn, file_id, llm)

        assert classified.used_llm is True
        assert classified.topic == "resume"
        assert classified.confidence == 0.94
        assert "experience" in classified.reason.lower()

        bad_json_llm = FakeLLMProvider("not-json")
        fallback = classify_document_contextually(conn, file_id, bad_json_llm)
        assert fallback.topic == "other"
        assert fallback.confidence == 0.0
    finally:
        conn.close()
