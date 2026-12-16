"""Tests for O(N) topic/folder file grouping and undoable group organization."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from fileholmes.api import create_app
from fileholmes.config import Settings
from fileholmes.db import FileRepository, connect_db, initialize_schema
from fileholmes.intel import build_file_groups
from fileholmes.scanner import scan_and_index


def test_build_file_groups_detects_topic_and_folder_category_groups(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    downloads = workspace / "Downloads"
    notes = workspace / "Notes"
    downloads.mkdir(parents=True)
    notes.mkdir(parents=True)

    # Cluttered Downloads: 3 installers + 3 archives + 3 documents -> folder_category groups
    for i in range(3):
        (downloads / f"tool_{i}.exe").write_bytes(b"exe" * (i + 1))
        (downloads / f"bundle_{i}.zip").write_bytes(b"zip" * (i + 1))

    # Cross-folder distinct documents sharing topic "quantum"
    (downloads / "quantum_part1.txt").write_text("quantum mechanics basics", encoding="utf-8")
    (downloads / "quantum_part2.txt").write_text("quantum entanglement notes", encoding="utf-8")
    (notes / "quantum_summary.md").write_text("quantum lecture summary", encoding="utf-8")

    settings = Settings(data_dir=tmp_path / "app")
    conn = connect_db(settings.resolved_db_path)
    try:
        initialize_schema(conn)
        scan_and_index([workspace], settings, FileRepository(conn))

        summary = build_file_groups(conn, min_folder_files=6, min_group_files=3)
        titles = {g.title for g in summary.groups}
        assert "Topic: Quantum" in titles
        assert "Downloads → Installers" in titles
        assert "Downloads → Archives" in titles

        topic_only = build_file_groups(
            conn, group_type="topic", min_folder_files=6, min_group_files=3
        )
        assert all(g.group_type == "topic" for g in topic_only.groups)
    finally:
        conn.close()


def test_groups_api_and_undoable_organize_group(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    messy = workspace / "Downloads"
    messy.mkdir(parents=True)
    docs = []
    for i in range(3):
        f = messy / f"os_notes_{i}.txt"
        f.write_text(f"operating system unit {i}", encoding="utf-8")
        docs.append(f)
    for i in range(3):
        (messy / f"setup_{i}.exe").write_bytes(b"MZ" * (i + 2))

    app = create_app(Settings(data_dir=tmp_path / "app"), enable_file_logging=False)
    with TestClient(app) as client:
        assert client.post("/api/scan", json={"roots": [str(workspace)]}).status_code == 200

        res = client.get("/api/groups", params={"path_filter": "Downloads"})
        assert res.status_code == 200
        body = res.json()
        assert body["total_groups"] >= 1

        dest_folder = messy / "Organized" / "OS_Notes"
        org_res = client.post(
            "/api/ops/organize-group",
            json={
                "destination_folder": str(dest_folder),
                "paths": [str(p.resolve()) for p in docs],
            },
        )
        assert org_res.status_code == 200
        org_body = org_res.json()
        assert len(org_body["moved_paths"]) == 3
        assert len(org_body["operation_ids"]) == 4  # 1 mkdir + 3 moves
        assert all((dest_folder / p.name).exists() for p in docs)
        assert all(not p.exists() for p in docs)

        # Undo in reverse restores files back to Downloads and removes created empty dir.
        for op_id in reversed(org_body["operation_ids"]):
            undo_res = client.post(f"/api/ops/undo/{op_id}")
            assert undo_res.status_code == 200
        assert all(p.exists() for p in docs)
        assert not dest_folder.exists()
