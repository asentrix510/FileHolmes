"""Unit tests for drive discovery and iterative filesystem traversal."""

from __future__ import annotations

import os
from collections import namedtuple
from pathlib import Path

import pytest

from fileholmes.config import Settings
from fileholmes.scanner import (
    DiscoveredFile,
    DiscoveredFolder,
    ScanError,
    discover_drives,
    walk_roots,
)

_DiskUsage = namedtuple("usage", ["total", "used", "free"])


def test_discover_drives_handles_ready_and_unready_drives(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("fileholmes.scanner.drives._list_raw_drives", lambda: ["C:\\", "E:\\"])
    monkeypatch.setattr(
        "fileholmes.scanner.drives._classify_drive",
        lambda root: "fixed" if root == "C:\\" else "cdrom",
    )

    def fake_disk_usage(root: str) -> _DiskUsage:
        if root == "E:\\":
            raise OSError("Device not ready")
        return _DiskUsage(total=500, used=300, free=200)

    monkeypatch.setattr("fileholmes.scanner.drives.shutil.disk_usage", fake_disk_usage)

    drives = discover_drives()
    assert len(drives) == 2

    c_drive, e_drive = drives
    assert c_drive.path == Path("C:\\")
    assert c_drive.drive_type == "fixed"
    assert c_drive.is_accessible is True
    assert c_drive.free_bytes == 200

    assert e_drive.path == Path("E:\\")
    assert e_drive.drive_type == "cdrom"
    assert e_drive.is_accessible is False
    assert e_drive.total_bytes is None


def test_walk_roots_discovers_unicode_no_ext_and_empty_dirs(tmp_path: Path) -> None:
    (tmp_path / "empty_folder").mkdir()
    notes_dir = tmp_path / "notes"
    notes_dir.mkdir()
    (notes_dir / "README").write_text("hello", encoding="utf-8")
    (notes_dir / "résumé_日本語.txt").write_text("cv", encoding="utf-8")

    events = list(walk_roots([tmp_path], Settings(data_dir=tmp_path)))

    folder_names = {e.name for e in events if isinstance(e, DiscoveredFolder)}
    file_names = {e.name for e in events if isinstance(e, DiscoveredFile)}
    errors = [e for e in events if isinstance(e, ScanError)]

    assert errors == []
    assert "empty_folder" in folder_names
    assert "notes" in folder_names
    assert file_names == {"README", "résumé_日本語.txt"}


def test_walk_roots_prunes_excluded_dirs_and_patterns(tmp_path: Path) -> None:
    (tmp_path / "node_modules" / "pkg").mkdir(parents=True)
    (tmp_path / "node_modules" / "pkg" / "index.js").write_text("x", encoding="utf-8")
    (tmp_path / ".git" / "objects").mkdir(parents=True)
    (tmp_path / ".git" / "objects" / "abc").write_text("blob", encoding="utf-8")

    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "draft.tmp").write_text("temp", encoding="utf-8")
    (docs / "secret_notes.txt").write_text("private", encoding="utf-8")
    (docs / "report.pdf").write_bytes(b"%PDF-1.4")

    settings = Settings(data_dir=tmp_path, user_excluded_patterns=("secret_*",))
    events = list(walk_roots([tmp_path], settings))

    folder_names = {e.name for e in events if isinstance(e, DiscoveredFolder)}
    file_names = {e.name for e in events if isinstance(e, DiscoveredFile)}

    assert "node_modules" not in folder_names
    assert ".git" not in folder_names
    assert file_names == {"report.pdf"}


def test_walk_roots_isolates_permission_errors_and_continues(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    locked = tmp_path / "locked"
    healthy = tmp_path / "healthy"
    locked.mkdir()
    healthy.mkdir()
    (healthy / "ok.txt").write_text("ok", encoding="utf-8")

    real_scandir = os.scandir

    def fake_scandir(path: Path | str):
        if Path(path) == locked:
            raise PermissionError("Access is denied")
        return real_scandir(path)

    monkeypatch.setattr("fileholmes.scanner.walker.os.scandir", fake_scandir)

    events = list(walk_roots([tmp_path], Settings(data_dir=tmp_path)))

    errors = [e for e in events if isinstance(e, ScanError)]
    file_names = [e.name for e in events if isinstance(e, DiscoveredFile)]

    assert len(errors) == 1
    assert errors[0].path == locked.resolve()
    assert errors[0].error_type == "PermissionError"
    assert file_names == ["ok.txt"]


def test_walk_roots_skips_symlinks_and_junctions_when_disabled(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    linked_dir = tmp_path / "shortcut_dir"
    linked_dir.mkdir()
    (linked_dir / "inside.txt").write_text("should not be scanned", encoding="utf-8")

    normal_dir = tmp_path / "normal_dir"
    normal_dir.mkdir()
    (normal_dir / "keep.txt").write_text("keep", encoding="utf-8")

    monkeypatch.setattr(
        "fileholmes.scanner.walker._is_link_or_junction",
        lambda entry: entry.name == "shortcut_dir",
    )

    events = list(walk_roots([tmp_path], Settings(data_dir=tmp_path, follow_symlinks=False)))

    folder_names = {e.name for e in events if isinstance(e, DiscoveredFolder)}
    file_names = {e.name for e in events if isinstance(e, DiscoveredFile)}

    assert "shortcut_dir" not in folder_names
    assert "inside.txt" not in file_names
    assert "keep.txt" in file_names


def test_walk_roots_breaks_directory_cycles_when_following_links(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sub = tmp_path / "sub"
    sub.mkdir()
    (sub / "file.txt").write_text("data", encoding="utf-8")

    # Simulate `sub` having the same OS file identity as `tmp_path` (a cycle).
    monkeypatch.setattr(
        "fileholmes.scanner.walker._dir_identity",
        lambda path, follow_symlinks: (1, 999),
    )

    events = list(walk_roots([tmp_path], Settings(data_dir=tmp_path, follow_symlinks=True)))
    folders = [e for e in events if isinstance(e, DiscoveredFolder)]

    # Root is visited once; `sub` shares its (1, 999) identity so it is skipped.
    assert len(folders) == 1
