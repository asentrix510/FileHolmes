"""Integration tests for core FastAPI endpoints (health, drives, scan)."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from fileholmes.api import create_app
from fileholmes.config import Settings


def test_health_drives_and_scan_endpoints(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    (workspace / "notes.txt").write_text("FastAPI dependency injection notes.", encoding="utf-8")

    settings = Settings(data_dir=tmp_path / "app")
    app = create_app(settings, enable_file_logging=False)

    with TestClient(app) as client:
        health_before = client.get("/api/health")
        assert health_before.status_code == 200
        body = health_before.json()
        assert body["status"] == "ok"
        assert body["indexed_files"] == 0

        drives_res = client.get("/api/drives")
        assert drives_res.status_code == 200
        assert isinstance(drives_res.json(), list)

        scan_res = client.post(
            "/api/scan",
            json={
                "roots": [str(workspace)],
                "extract_documents": True,
                "sync_fts": True,
                "generate_embeddings": False,
            },
        )
        assert scan_res.status_code == 200
        scan_body = scan_res.json()
        assert scan_body["files_added"] == 1
        assert scan_body["documents_extracted"] == 1
        assert scan_body["chunks_created"] == 1
        assert scan_body["fts_files_indexed"] == 1
        assert scan_body["fts_chunks_indexed"] == 1

        health_after = client.get("/api/health")
        assert health_after.json()["indexed_files"] == 1


def test_scan_rejects_missing_directory_with_400(tmp_path: Path) -> None:
    app = create_app(Settings(data_dir=tmp_path / "app"), enable_file_logging=False)
    missing = tmp_path / "does_not_exist"

    with TestClient(app) as client:
        res = client.post("/api/scan", json={"roots": [str(missing)]})
        assert res.status_code == 400
        assert "does not exist" in res.json()["detail"]


def test_connect_db_supports_cross_thread_close_for_fastapi_threadpool(tmp_path: Path) -> None:
    from concurrent.futures import ThreadPoolExecutor

    from fileholmes.db import connect_db, initialize_schema

    db_path = tmp_path / "threaded.db"
    init_conn = connect_db(db_path)
    initialize_schema(init_conn)
    init_conn.close()

    # Open on main thread, close on worker thread (mirrors AnyIO contextmanager_in_threadpool).
    conn = connect_db(db_path)
    assert conn.execute("SELECT COUNT(*) FROM files").fetchone()[0] == 0
    with ThreadPoolExecutor(1) as pool:
        pool.submit(conn.close).result()


def test_background_scan_start_and_status_polling(tmp_path: Path) -> None:
    import time

    workspace = tmp_path / "drive_sim"
    workspace.mkdir()
    (workspace / "hello.txt").write_text("Background C drive scan test", encoding="utf-8")

    app = create_app(Settings(data_dir=tmp_path / "app"), enable_file_logging=False)
    with TestClient(app) as client:
        start = client.post("/api/scan/start", json={"roots": [str(workspace)]})
        assert start.status_code == 200
        assert start.json()["status"] in ("running", "completed")

        final = start.json()
        for _ in range(50):
            final = client.get("/api/scan/status").json()
            if final["status"] in ("completed", "failed"):
                break
            time.sleep(0.05)

        assert final["status"] == "completed"
        assert final["result"]["files_added"] == 1
        assert final["result"]["chunks_created"] == 1
