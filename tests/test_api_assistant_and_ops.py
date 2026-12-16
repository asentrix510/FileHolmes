"""FastAPI integration tests for AI assistant, classification, recommendations, and safe ops."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from fileholmes.api import create_app
from fileholmes.config import Settings
from fileholmes.llm import LLMResult


class MockBackendLLM:
    model_name = "mock-llama"

    def is_available(self) -> bool:
        return True

    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        temperature: float = 0.1,
        json_mode: bool = False,
    ) -> LLMResult:
        if json_mode:
            return LLMResult(
                ok=True,
                text=(
                    '{"category": "project_documentation", "confidence": 0.91, '
                    '"reason": "Architecture guide."}'
                ),
                model=self.model_name,
            )
        return LLMResult(
            ok=True,
            text="FileHolmes uses SQLite WAL mode for concurrent reads and writes [1].",
            model=self.model_name,
        )


def test_assistant_recommendations_and_safe_ops_endpoints(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    doc = workspace / "architecture.md"
    doc.write_text("FileHolmes stores its index in SQLite WAL mode.", encoding="utf-8")
    (workspace / "dup1.bin").write_bytes(b"dup-payload-123")
    (workspace / "dup2.bin").write_bytes(b"dup-payload-123")

    app = create_app(
        Settings(data_dir=tmp_path / "app"),
        llm_provider=MockBackendLLM(),
        enable_file_logging=False,
    )

    with TestClient(app) as client:
        assert client.post("/api/scan", json={"roots": [str(workspace)]}).status_code == 200

        # 1. Assistant status & RAG chat
        status_res = client.get("/api/assistant/status")
        assert status_res.status_code == 200
        assert status_res.json()["available"] is True

        chat_res = client.post(
            "/api/assistant/chat",
            json={"question": "How does FileHolmes store its index?"},
        )
        assert chat_res.status_code == 200
        chat_body = chat_res.json()
        assert "SQLite WAL" in chat_body["answer"]
        assert len(chat_body["citations"]) == 1
        assert chat_body["citations"][0]["name"] == "architecture.md"

        # 2. Contextual classification
        arch_id = chat_body["citations"][0]["file_id"]
        cls_res = client.post(f"/api/classify/{arch_id}")
        assert cls_res.status_code == 200
        assert cls_res.json()["topic"] == "project_documentation"

        # 3. Recommendations generate & dismiss
        recs = client.post("/api/recommendations/generate").json()
        assert len(recs) >= 1
        rec_id = recs[0]["id"]
        dismissed = client.post(
            f"/api/recommendations/{rec_id}/status",
            json={"status": "dismissed"},
        )
        assert dismissed.status_code == 200
        assert dismissed.json()["status"] == "dismissed"

        # 4. Safe file ops preview, execute, history, undo, and outside-root rejection
        outside = tmp_path / "outside.txt"
        outside.write_text("no", encoding="utf-8")
        bad_exec = client.post(
            "/api/ops/execute",
            json={
                "operation_type": "rename",
                "source_path": str(outside),
                "destination_path": str(tmp_path / "outside2.txt"),
            },
        )
        assert bad_exec.status_code == 400

        renamed = workspace / "arch_guide.md"
        prev = client.post(
            "/api/ops/preview",
            json={
                "operation_type": "rename",
                "source_path": str(doc),
                "destination_path": str(renamed),
            },
        )
        assert prev.status_code == 200
        assert prev.json()["valid"] is True

        executed = client.post(
            "/api/ops/execute",
            json={
                "operation_type": "rename",
                "source_path": str(doc),
                "destination_path": str(renamed),
            },
        )
        assert executed.status_code == 200
        op_id = executed.json()["id"]
        assert renamed.exists()

        undone = client.post(f"/api/ops/undo/{op_id}")
        assert undone.status_code == 200
        assert undone.json()["status"] == "undone"
        assert doc.exists()

        history = client.get("/api/ops/history")
        assert history.status_code == 200
        assert len(history.json()) == 1
