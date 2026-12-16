"""Heuristic software project discovery from indexed files and `.git` markers."""

from __future__ import annotations

import sqlite3
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

_PROJECT_MARKER_TYPES: dict[str, str] = {
    "pyproject.toml": "python",
    "setup.py": "python",
    "requirements.txt": "python",
    "package.json": "javascript/typescript",
    "cargo.toml": "rust",
    "go.mod": "go",
    "pom.xml": "java",
    "build.gradle": "java",
}


@dataclass(frozen=True, slots=True)
class DetectedProject:
    """Represents a likely development project root discovered in the index."""

    root_path: Path
    name: str
    project_type: str
    markers: tuple[str, ...]
    has_git: bool


def detect_projects(
    conn: sqlite3.Connection, *, check_git_dir: bool = True
) -> list[DetectedProject]:
    """Identify development project roots using indexed manifest files and `.git` flags."""
    marker_names = tuple(_PROJECT_MARKER_TYPES.keys())
    placeholders = ", ".join("?" for _ in marker_names)

    rows = conn.execute(
        f"""
        SELECT fo.id AS folder_id, fo.path AS folder_path, fo.name AS folder_name,
               COALESCE(fo.has_git, 0) AS has_git, LOWER(f.name) AS marker_name
        FROM files f
        JOIN folders fo ON fo.id = f.folder_id
        WHERE f.scan_status = 'indexed'
          AND LOWER(f.name) IN ({placeholders})
        ORDER BY fo.path ASC
        """,
        marker_names,
    ).fetchall()

    folder_markers: dict[str, list[str]] = defaultdict(list)
    folder_names: dict[str, str] = {}

    for row in rows:
        folder_path = str(row["folder_path"])
        folder_names[folder_path] = str(row["folder_name"])
        marker = str(row["marker_name"])
        if marker not in folder_markers[folder_path]:
            folder_markers[folder_path].append(marker)
        if int(row["has_git"]) == 1 and ".git" not in folder_markers[folder_path]:
            folder_markers[folder_path].append(".git")

    # Include git-only repositories detected during directory traversal (`has_git = 1`).
    git_rows = conn.execute("SELECT path, name FROM folders WHERE has_git = 1").fetchall()
    for row in git_rows:
        folder_path = str(row["path"])
        folder_names.setdefault(folder_path, str(row["name"]))
        if ".git" not in folder_markers[folder_path]:
            folder_markers[folder_path].append(".git")

    # For small/legacy indexes without `has_git` populated, check `.git` on candidate folders only.
    if check_git_dir:
        for folder_path in list(folder_markers.keys()):
            if ".git" not in folder_markers[folder_path] and (Path(folder_path) / ".git").exists():
                folder_markers[folder_path].append(".git")

    projects: list[DetectedProject] = []
    for folder_path, markers in sorted(folder_markers.items()):
        has_git = ".git" in markers
        types = [_PROJECT_MARKER_TYPES[m] for m in markers if m in _PROJECT_MARKER_TYPES]
        project_type = types[0] if types else "git"
        projects.append(
            DetectedProject(
                root_path=Path(folder_path),
                name=folder_names[folder_path],
                project_type=project_type,
                markers=tuple(markers),
                has_git=has_git,
            )
        )

    return projects
