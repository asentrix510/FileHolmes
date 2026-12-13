"""Unit tests for SQL storage analytics and development project detection."""

from __future__ import annotations

import os
from pathlib import Path

from fileholmes.config import Settings
from fileholmes.db import FileRepository, connect_db, initialize_schema
from fileholmes.intel import detect_projects, find_duplicates, get_storage_summary
from fileholmes.scanner import scan_and_index


def test_get_storage_summary_aggregates_categories_folders_and_oldest_files(
    tmp_path: Path,
) -> None:
    root = tmp_path / "drive"
    downloads = root / "Downloads"
    sub = downloads / "nested"
    sub.mkdir(parents=True)

    big_video = downloads / "movie.mp4"
    old_doc = sub / "old_notes.pdf"
    dup1 = root / "a.txt"
    dup2 = downloads / "b.txt"

    big_video.write_bytes(b"v" * 1000)
    old_doc.write_bytes(b"p" * 200)
    dup1.write_bytes(b"same1234")
    dup2.write_bytes(b"same1234")

    # Give old_doc an older mtime so oldest_files ordering is deterministic.
    os.utime(old_doc, (1_500_000_000, 1_500_000_000))

    settings = Settings(data_dir=tmp_path / "app")
    conn = connect_db(settings.resolved_db_path)
    try:
        initialize_schema(conn)
        scan_and_index([root], settings, FileRepository(conn))
        find_duplicates(conn)

        summary = get_storage_summary(conn, top_n=5)
        assert summary.total_files == 4
        assert summary.total_folders == 3
        assert summary.total_bytes == 1216
        assert summary.cached_duplicate_wasted_bytes == 8

        categories = {c.category: c for c in summary.by_category}
        assert categories["video"].total_bytes == 1000
        assert categories["document"].total_bytes == 216
        assert categories["document"].file_count == 3

        assert summary.largest_files[0].name == "movie.mp4"
        assert summary.oldest_files[0].name == "old_notes.pdf"

        folders = {f.name: f for f in summary.largest_folders}
        assert folders["Downloads"].direct_bytes == 1008
        assert folders["Downloads"].subtree_bytes == 1208
        assert folders["drive"].subtree_bytes == 1216
    finally:
        conn.close()


def test_detect_projects_finds_python_js_and_git_only_projects(tmp_path: Path) -> None:
    workspace = tmp_path / "code"
    py_proj = workspace / "my-python-app"
    js_proj = workspace / "my-web-app"
    git_only = workspace / "notes-repo"
    plain_dir = workspace / "random"

    (py_proj / ".git").mkdir(parents=True)
    js_proj.mkdir(parents=True)
    (git_only / ".git").mkdir(parents=True)
    plain_dir.mkdir(parents=True)

    (py_proj / "pyproject.toml").write_text("[project]\nname='x'\n", encoding="utf-8")
    (py_proj / "requirements.txt").write_text("pydantic\n", encoding="utf-8")
    (js_proj / "package.json").write_text('{"name":"web"}', encoding="utf-8")
    (git_only / "README.md").write_text("# notes", encoding="utf-8")
    (plain_dir / "photo.png").write_bytes(b"png")

    settings = Settings(data_dir=tmp_path / "app")
    conn = connect_db(settings.resolved_db_path)
    try:
        initialize_schema(conn)
        scan_and_index([workspace], settings, FileRepository(conn))

        projects = detect_projects(conn)
        by_name = {p.name: p for p in projects}

        assert set(by_name.keys()) == {"my-python-app", "my-web-app", "notes-repo"}
        assert by_name["my-python-app"].project_type == "python"
        assert by_name["my-python-app"].has_git is True
        assert "pyproject.toml" in by_name["my-python-app"].markers

        assert by_name["my-web-app"].project_type == "javascript/typescript"
        assert by_name["my-web-app"].has_git is False

        assert by_name["notes-repo"].project_type == "git"
        assert by_name["notes-repo"].has_git is True
    finally:
        conn.close()
