"""Integration tests for explorer, analytics, duplicates, projects, and search API routes."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import numpy as np
from fastapi.testclient import TestClient

from fileholmes.api import create_app
from fileholmes.config import Settings
from fileholmes.search import normalize_rows


class FakeSearchEmbedder:
    model_name = "fake-api-3d"
    dimension = 3

    def embed_texts(self, texts: Sequence[str]) -> np.ndarray:
        rows = []
        for text in texts:
            t = text.lower()
            rows.append(
                [
                    1.0 if any(w in t for w in ("cpu", "scheduling", "process")) else 0.0,
                    1.0 if "python" in t else 0.0,
                    0.1,
                ]
            )
        return normalize_rows(np.array(rows, dtype=np.float32))


def test_explorer_analytics_duplicates_projects_and_search_routes(tmp_path: Path) -> None:
    workspace = tmp_path / "repo"
    sub = workspace / "notes"
    sub.mkdir(parents=True)
    (workspace / "pyproject.toml").write_text("[project]\nname='demo'\n", encoding="utf-8")
    (sub / "os.txt").write_text("CPU scheduling uses time slices.", encoding="utf-8")
    (sub / "copy1.bin").write_bytes(b"duplicate-bytes")
    (workspace / "copy2.bin").write_bytes(b"duplicate-bytes")

    app = create_app(
        Settings(data_dir=tmp_path / "app"),
        embedding_provider=FakeSearchEmbedder(),
        enable_file_logging=False,
    )

    with TestClient(app) as client:
        scan = client.post(
            "/api/scan",
            json={
                "roots": [str(workspace)],
                "extract_documents": True,
                "sync_fts": True,
                "generate_embeddings": True,
            },
        )
        assert scan.status_code == 200
        assert scan.json()["embeddings_created"] >= 1

        # 1. Folders & Files Explorer
        roots = client.get("/api/folders").json()
        assert len(roots) == 1
        assert roots[0]["name"] == "repo"

        children = client.get("/api/folders", params={"parent_id": roots[0]["id"]}).json()
        assert len(children) == 1
        assert children[0]["name"] == "notes"

        files_page = client.get("/api/files", params={"limit": 2, "offset": 0}).json()
        assert files_page["total_count"] == 4
        assert len(files_page["items"]) == 2

        os_file = next(
            f
            for f in client.get("/api/files", params={"category": "document"}).json()["items"]
            if f["name"] == "os.txt"
        )
        detail = client.get(f"/api/files/{os_file['id']}")
        assert detail.status_code == 200
        assert detail.json()["extraction_status"] == "extracted"
        assert "CPU scheduling" in detail.json()["text_preview"]

        assert client.get("/api/files/999999").status_code == 404

        # 2. Duplicates, Analytics, and Projects
        dups = client.get("/api/duplicates").json()
        assert dups["total_groups"] == 1
        assert dups["total_wasted_bytes"] == len(b"duplicate-bytes")

        analytics = client.get("/api/analytics").json()
        assert analytics["total_files"] == 4
        assert analytics["cached_duplicate_wasted_bytes"] == len(b"duplicate-bytes")

        projects = client.get("/api/projects").json()
        assert len(projects) == 1
        assert projects[0]["project_type"] == "python"

        # 3. Unified Search across keyword, semantic, and hybrid modes
        for mode in ("keyword", "semantic", "hybrid"):
            res = client.get("/api/search", params={"q": "CPU scheduling", "mode": mode})
            assert res.status_code == 200
            body = res.json()
            assert body["total_count"] >= 1
            assert body["hits"][0]["name"] == "os.txt"
