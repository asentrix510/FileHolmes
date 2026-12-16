"""O(N) intelligent file grouping by messy-folder categories and shared topic keywords."""

from __future__ import annotations

import re
import sqlite3
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

GroupType = Literal["folder_category", "topic"]

_EXCLUDED_PATH_PARTS: frozenset[str] = frozenset(
    {
        ".git",
        ".venv",
        "venv",
        "node_modules",
        "site-packages",
        "__pycache__",
        ".dart_tool",
        ".gradle",
        ".m2",
        ".npm",
        ".cargo",
        ".rustup",
        ".nuget",
        ".vscode",
        ".cache",
        ".gemini",
        ".antigravity",
        ".antigravity-ide",
        ".cloakbrowser",
        ".webcmd",
        "appdata",
        "anaconda3",
        "miniconda3",
        "win-unpacked",
        "packman-repo",
        "mingw",
        "msys",
        "browser_recordings",
        "system.sav",
        "flutter",
        "flutter_windows_3.38.5-stable",
    }
)

_STOPWORDS: frozenset[str] = frozenset(
    {
        "the",
        "and",
        "for",
        "with",
        "from",
        "that",
        "this",
        "into",
        "your",
        "file",
        "files",
        "copy",
        "new",
        "old",
        "final",
        "draft",
        "version",
        "untitled",
        "document",
        "documents",
        "notes",
        "note",
        "page",
        "pages",
        "img",
        "image",
        "screenshot",
        "screen",
        "shot",
        "video",
        "audio",
        "archive",
        "download",
        "downloads",
        "setup",
        "installer",
        "windows",
        "win64",
        "win32",
        "x64",
        "x86",
        "arm64",
        "readme",
        "license",
        "index",
        "main",
        "app",
        "src",
        "test",
        "tests",
        "config",
        "data",
        "build",
        "dist",
        "release",
        "debug",
        "output",
        "part",
        "lecture",
        "chapter",
        "unit",
        "module",
        "assignment",
        "lab",
        "report",
        "project",
        "pdf",
        "docx",
        "xlsx",
        "pptx",
        "txt",
        "csv",
    }
)

_CATEGORY_FOLDER_NAMES: dict[str, str] = {
    "document": "Documents",
    "code": "Code",
    "image": "Images",
    "video": "Videos",
    "audio": "Audio",
    "archive": "Archives",
    "installer": "Installers",
    "other": "Other",
}

_TOKEN_RE = re.compile(r"[a-zA-Z][a-zA-Z0-9]{2,}")


@dataclass(frozen=True, slots=True)
class GroupedFile:
    """Metadata for one file inside an organization group."""

    file_id: int
    path: str
    name: str
    category: str
    size_bytes: int
    modified_at: str


@dataclass(frozen=True, slots=True)
class FileGroup:
    """Cohesive group of files with a suggested destination folder."""

    group_id: str
    group_type: GroupType
    title: str
    reason: str
    suggested_folder: str
    total_bytes: int
    file_count: int
    files: tuple[GroupedFile, ...]


@dataclass(frozen=True, slots=True)
class GroupingSummary:
    """Result returned by `build_file_groups`."""

    groups: tuple[FileGroup, ...]
    total_groups: int
    total_files_grouped: int
    total_bytes_grouped: int


def _get_root_paths(conn: sqlite3.Connection) -> tuple[Path, ...]:
    rows = conn.execute(
        "SELECT path FROM folders WHERE parent_id IS NULL ORDER BY path ASC"
    ).fetchall()
    return tuple(Path(str(r["path"])) for r in rows)


def _has_excluded_part(
    raw_path: str,
    roots: tuple[Path, ...] = (),
    *,
    allow_hidden: bool = False,
) -> bool:
    target = Path(raw_path)
    parts_to_check = target.parts
    for root in roots:
        if target.is_relative_to(root):
            parts_to_check = target.relative_to(root).parts
            break
    for part in parts_to_check:
        low = part.lower()
        if low in _EXCLUDED_PATH_PARTS:
            return True
        if not allow_hidden and part.startswith("."):
            return True
    return False


def _extract_topic_token(name: str, text_head: str | None) -> str | None:
    """Pick one clean topic keyword from the filename stem (reinforced by extracted text)."""
    stem = Path(name).stem
    # Strip copy suffixes like "(1)" or "_v2" before tokenizing.
    stem_clean = re.sub(r"\(\d+\)$", "", stem).strip()
    name_tokens = [
        tok.lower()
        for tok in _TOKEN_RE.findall(stem_clean)
        if tok.lower() not in _STOPWORDS and not tok.isdigit()
    ]
    if not name_tokens:
        if not text_head:
            return None
        body_tokens = [
            tok.lower()
            for tok in _TOKEN_RE.findall(text_head[:350])
            if tok.lower() not in _STOPWORDS
        ]
        if not body_tokens:
            return None
        return Counter(body_tokens).most_common(1)[0][0]

    # Prefer the first meaningful domain token in the filename; boost if also in text_head.
    if text_head:
        lower_head = text_head[:400].lower()
        for tok in name_tokens:
            if tok in lower_head:
                return tok
    return name_tokens[0]


def _common_parent_suggestion(paths: list[str], title: str) -> str:
    """Suggest a sensible parent folder for a cross-folder topic group."""
    parents = [Path(p).parent for p in paths]
    folder_counts = Counter(parents)
    top_parent, top_count = folder_counts.most_common(1)[0]
    if top_count >= len(paths) / 2 and len(top_parent.parts) > 1:
        return str(top_parent / f"Grouped_{title}")

    parts_lists = [p.parts for p in parents]
    common_len = 0
    for items in zip(*parts_lists, strict=False):
        if len({x.lower() for x in items}) == 1:
            common_len += 1
        else:
            break
    if common_len >= 2:
        anchor = Path(*parts_lists[0][:common_len])
        if len(anchor.parts) >= 2:
            return str(anchor / "Grouped" / title)
    return str(top_parent / f"Grouped_{title}")


def _build_folder_category_groups(
    conn: sqlite3.Connection,
    *,
    roots: tuple[Path, ...],
    path_filter: str | None,
    min_folder_files: int,
    min_group_files: int,
    limit: int,
) -> list[FileGroup]:
    clauses = ["f.scan_status = 'indexed'"]
    params: list[object] = []
    if path_filter:
        clauses.append("LOWER(f.path) LIKE ?")
        params.append(f"%{path_filter.strip().lower()}%")

    where_sql = " AND ".join(clauses)
    cluttered = conn.execute(
        f"""
        SELECT fo.id AS folder_id, fo.path AS folder_path, fo.name AS folder_name
        FROM folders fo
        JOIN files f ON f.folder_id = fo.id
        WHERE {where_sql}
        GROUP BY fo.id
        HAVING COUNT(f.id) >= ? AND COUNT(DISTINCT COALESCE(f.category, 'other')) >= 2
        ORDER BY COUNT(f.id) DESC
        LIMIT 80
        """,
        (*params, min_folder_files),
    ).fetchall()

    groups: list[FileGroup] = []
    for folder in cluttered:
        folder_path = str(folder["folder_path"])
        if _has_excluded_part(
            folder_path, roots, allow_hidden=bool(path_filter)
        ) or Path(folder_path).parent == Path(folder_path):
            continue
        folder_id = int(folder["folder_id"])
        cat_rows = conn.execute(
            """
            SELECT id, path, name, COALESCE(category, 'other') AS category, size, modified_at
            FROM files
            WHERE folder_id = ? AND scan_status = 'indexed'
            ORDER BY size DESC, name ASC
            """,
            (folder_id,),
        ).fetchall()

        by_cat: dict[str, list[GroupedFile]] = defaultdict(list)
        for r in cat_rows:
            cat = str(r["category"])
            by_cat[cat].append(
                GroupedFile(
                    file_id=int(r["id"]),
                    path=str(r["path"]),
                    name=str(r["name"]),
                    category=cat,
                    size_bytes=int(r["size"]),
                    modified_at=str(r["modified_at"]),
                )
            )

        for cat, items in by_cat.items():
            if len(items) < min_group_files:
                continue
            if not path_filter and cat == "other":
                continue
            cat_label = _CATEGORY_FOLDER_NAMES.get(cat, cat.title())
            total_bytes = sum(i.size_bytes for i in items)
            capped = tuple(items[:100])
            groups.append(
                FileGroup(
                    group_id=f"folder:{folder_id}:{cat}",
                    group_type="folder_category",
                    title=f"{folder['folder_name']} → {cat_label}",
                    reason=(
                        f"{len(items)} {cat_label.lower()} files mixed inside "
                        f"cluttered folder '{folder['folder_name']}'."
                    ),
                    suggested_folder=str(Path(folder_path) / "Organized" / cat_label),
                    total_bytes=total_bytes,
                    file_count=len(items),
                    files=capped,
                )
            )

    groups.sort(key=lambda g: (g.total_bytes, g.file_count), reverse=True)
    return groups[:limit]


def _build_topic_groups(
    conn: sqlite3.Connection,
    *,
    roots: tuple[Path, ...],
    path_filter: str | None,
    min_group_files: int,
    limit: int,
) -> list[FileGroup]:
    clauses = ["f.scan_status = 'indexed'", "f.size > 0"]
    params: list[object] = []
    if path_filter:
        clauses.append("LOWER(f.path) LIKE ?")
        params.append(f"%{path_filter.strip().lower()}%")
    else:
        # Focus default cross-drive topic clustering on user-facing file categories.
        clauses.append("COALESCE(f.category, 'other') IN ('document', 'video', 'audio', 'archive')")

    where_sql = " AND ".join(clauses)
    # Query `files` in index order without sorting 124k rows so topic clustering stays fast.
    rows = conn.execute(
        f"""
        SELECT f.id, f.path, f.name, COALESCE(f.category, 'other') AS category,
               f.size, f.modified_at, f.sha256
        FROM files f
        WHERE {where_sql}
        LIMIT 25000
        """,
        params,
    ).fetchall()

    buckets: dict[str, list[tuple[GroupedFile, str | None]]] = defaultdict(list)
    for r in rows:
        raw_path = str(r["path"])
        if _has_excluded_part(raw_path, roots, allow_hidden=bool(path_filter)):
            continue
        token = _extract_topic_token(str(r["name"]), None)
        if not token:
            continue
        buckets[token].append(
            (
                GroupedFile(
                    file_id=int(r["id"]),
                    path=raw_path,
                    name=str(r["name"]),
                    category=str(r["category"]),
                    size_bytes=int(r["size"]),
                    modified_at=str(r["modified_at"]),
                ),
                str(r["sha256"]) if r["sha256"] else None,
            )
        )

    groups: list[FileGroup] = []
    for token, entries in buckets.items():
        if len(entries) < min_group_files or len(entries) > 120:
            continue
        distinct_hashes = {sha for _, sha in entries if sha is not None}
        distinct_sizes = {item.size_bytes for item, _ in entries}
        # Skip pure exact-duplicate sets (already handled by Duplicate Finder).
        if len(distinct_sizes) == 1 and len(distinct_hashes) == 1:
            continue

        items = [item for item, _ in entries]
        items.sort(key=lambda i: (i.modified_at, i.name), reverse=True)
        folder_spread = len({Path(i.path).parent for i in items})
        topic_title = token.upper() if len(token) <= 4 else token.title()
        suggested = _common_parent_suggestion([i.path for i in items], topic_title)
        groups.append(
            FileGroup(
                group_id=f"topic:{token}",
                group_type="topic",
                title=f"Topic: {topic_title}",
                reason=(
                    f"{len(items)} related files sharing topic '{token}' "
                    f"across {folder_spread} folder{'s' if folder_spread == 1 else ''}."
                ),
                suggested_folder=suggested,
                total_bytes=sum(i.size_bytes for i in items),
                file_count=len(items),
                files=tuple(items[:100]),
            )
        )

    groups.sort(key=lambda g: (g.file_count, g.total_bytes), reverse=True)
    return groups[:limit]


def build_file_groups(
    conn: sqlite3.Connection,
    *,
    path_filter: str | None = None,
    group_type: GroupType | None = None,
    min_folder_files: int = 6,
    min_group_files: int = 3,
    limit: int = 60,
) -> GroupingSummary:
    """Build actionable file groups for organization without mutating any files."""
    roots = _get_root_paths(conn)
    groups: list[FileGroup] = []
    if group_type in (None, "topic"):
        groups.extend(
            _build_topic_groups(
                conn,
                roots=roots,
                path_filter=path_filter,
                min_group_files=min_group_files,
                limit=limit,
            )
        )
    if group_type in (None, "folder_category"):
        groups.extend(
            _build_folder_category_groups(
                conn,
                roots=roots,
                path_filter=path_filter,
                min_folder_files=min_folder_files,
                min_group_files=min_group_files,
                limit=limit,
            )
        )

    if group_type is None:
        groups.sort(key=lambda g: (g.file_count, g.total_bytes), reverse=True)
        groups = groups[:limit]

    seen_files: set[int] = set()
    total_bytes = 0
    for g in groups:
        for f in g.files:
            if f.file_id not in seen_files:
                seen_files.add(f.file_id)
                total_bytes += f.size_bytes

    return GroupingSummary(
        groups=tuple(groups),
        total_groups=len(groups),
        total_files_grouped=len(seen_files),
        total_bytes_grouped=total_bytes,
    )
