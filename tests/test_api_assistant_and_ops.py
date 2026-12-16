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


def test_reveal_path_validates_opens_and_marks_missing(
    tmp_path: Path, monkeypatch
) -> None:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    dup1 = workspace / "copy1.bin"
    dup2 = workspace / "copy2.bin"
    dup1.write_bytes(b"same-content")
    dup2.write_bytes(b"same-content")
    outside = tmp_path / "outside.bin"
    outside.write_bytes(b"outside")

    revealed: list[Path] = []
    monkeypatch.setattr(
        "fileholmes.api.routes_ops.reveal_in_file_manager",
        lambda target: revealed.append(target),
    )

    app = create_app(Settings(data_dir=tmp_path / "app"), enable_file_logging=False)
    with TestClient(app) as client:
        assert client.post("/api/scan", json={"roots": [str(workspace)]}).status_code == 200

        bad = client.post("/api/ops/reveal", json={"path": str(outside)})
        assert bad.status_code == 400

        ok = client.post("/api/ops/reveal", json={"path": str(dup1)})
        assert ok.status_code == 200
        assert ok.json() == {"opened": True, "path": str(dup1.resolve()), "missing": False}
        assert revealed == [dup1.resolve()]

        dup2.unlink()
        missing = client.post("/api/ops/reveal", json={"path": str(dup2)})
        assert missing.status_code == 200
        assert missing.json() == {"opened": False, "path": str(dup2.resolve()), "missing": True}

        dups_after = client.get("/api/duplicates").json()
        assert dups_after["total_groups"] == 0


def test_safe_delete_enforces_guards_and_duplicate_safety(tmp_path: Path, monkeypatch) -> None:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    dup1 = workspace / "dup_a.bin"
    dup2 = workspace / "dup_b.bin"
    dup1.write_bytes(b"duplicate-bytes")
    dup2.write_bytes(b"duplicate-bytes")
    solo = workspace / "solo.txt"
    solo.write_text("only copy", encoding="utf-8")
    git_dir = workspace / ".git"
    git_dir.mkdir()
    git_cfg = git_dir / "config"
    git_cfg.write_text("core", encoding="utf-8")

    trashed: list[Path] = []

    def fake_recycle(target: Path) -> None:
        trashed.append(target)
        target.unlink()

    monkeypatch.setattr("fileholmes.ops.safe_ops.send_to_recycle_bin", fake_recycle)

    app = create_app(Settings(data_dir=tmp_path / "app"), enable_file_logging=False)
    with TestClient(app) as client:
        assert client.post("/api/scan", json={"roots": [str(workspace)]}).status_code == 200

        # Protected .git path is blocked even if scanned.
        bad_git = client.post(
            "/api/ops/safe-delete",
            json={"path": str(git_cfg), "require_duplicate": False},
        )
        assert bad_git.status_code == 400

        # First duplicate deletes cleanly when another copy exists.
        del1 = client.post(
            "/api/ops/safe-delete",
            json={"path": str(dup1), "require_duplicate": True},
        )
        assert del1.status_code == 200
        assert del1.json()["operation_type"] == "safe_delete"
        assert trashed == [dup1.resolve()]

        # Last remaining copy cannot be deleted when require_duplicate=True.
        del_last = client.post(
            "/api/ops/safe-delete",
            json={"path": str(dup2), "require_duplicate": True},
        )
        assert del_last.status_code == 400
        assert "no other existing duplicate" in del_last.json()["detail"].lower()

        # Solo file succeeds when require_duplicate=False (Explorer/Search mode).
        del_solo = client.post(
            "/api/ops/safe-delete",
            json={"path": str(solo), "require_duplicate": False},
        )
        assert del_solo.status_code == 200
        assert solo.resolve() in trashed


def test_safe_delete_batch_keeps_last_copy_and_reports_skipped(
    tmp_path: Path, monkeypatch
) -> None:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    copies = [workspace / f"copy_{i}.bin" for i in range(3)]
    for c in copies:
        c.write_bytes(b"batch-dup-bytes")

    trashed: list[Path] = []

    def fake_recycle(target: Path) -> None:
        trashed.append(target)
        target.unlink()

    monkeypatch.setattr("fileholmes.ops.safe_ops.send_to_recycle_bin", fake_recycle)

    app = create_app(Settings(data_dir=tmp_path / "app"), enable_file_logging=False)
    with TestClient(app) as client:
        assert client.post("/api/scan", json={"roots": [str(workspace)]}).status_code == 200

        res = client.post(
            "/api/ops/safe-delete-batch",
            json={"paths": [str(c) for c in copies], "require_duplicate": True},
        )
        assert res.status_code == 200
        body = res.json()
        assert len(body["deleted_paths"]) == 2
        assert len(body["skipped"]) == 1
        assert copies[2].exists()
        assert len(trashed) == 2
