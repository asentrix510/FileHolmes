"""Safe, dry-run-previewed, and undoable filesystem operations with path validation."""

from __future__ import annotations

import ctypes
import ctypes.wintypes
import shutil
import sqlite3
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from fileholmes.intel.hasher import compute_sha256

OperationType = Literal["move", "rename", "mkdir", "safe_delete"]

_SYSTEM_DIR_NAMES: frozenset[str] = frozenset(
    {
        "windows",
        "program files",
        "program files (x86)",
        "programdata",
        "$recycle.bin",
        "system volume information",
    }
)

_PROTECTED_PROJECT_DIRS: frozenset[str] = frozenset(
    {
        ".git",
        ".venv",
        "venv",
        "node_modules",
        "site-packages",
        "__pycache__",
        ".dart_tool",
    }
)


class UnsafePathError(ValueError):
    """Raised when a requested path escapes allowed roots or targets protected locations."""


@dataclass(frozen=True, slots=True)
class OperationPreview:
    """Dry-run summary describing what an approved operation would do."""

    operation_type: OperationType
    source_path: Path
    destination_path: Path | None
    valid: bool
    summary: str
    error: str | None = None


@dataclass(frozen=True, slots=True)
class OperationRecord:
    """Persisted audit record for an executed or undone filesystem operation."""

    id: int
    operation_type: OperationType
    source_path: str
    destination_path: str | None
    status: str
    created_at: str
    undone_at: str | None


def validate_safe_path(
    raw_path: str | Path,
    allowed_roots: Sequence[Path],
    *,
    allow_root_itself: bool = False,
) -> Path:
    """Resolve `raw_path` and verify it stays strictly within `allowed_roots`."""
    if not allowed_roots:
        raise UnsafePathError("No allowed workspace roots configured for file operations.")

    resolved = Path(raw_path).expanduser().resolve()
    norm_roots = [r.expanduser().resolve() for r in allowed_roots]

    # Reject paths inside Windows protected directories.
    if any(part.lower() in _SYSTEM_DIR_NAMES for part in resolved.parts):
        raise UnsafePathError(f"Protected system path is not allowed: {resolved}")

    for root in norm_roots:
        if resolved == root:
            if allow_root_itself:
                return resolved
            raise UnsafePathError(f"Cannot modify or move root directory itself: {resolved}")
        if resolved.is_relative_to(root):
            return resolved

    raise UnsafePathError(f"Path is outside allowed workspace roots: {resolved}")


def preview_operation(
    operation_type: OperationType,
    source_path: str | Path,
    destination_path: str | Path | None,
    allowed_roots: Sequence[Path],
) -> OperationPreview:
    """Validate and describe a proposed move, rename, or mkdir without touching disk."""
    try:
        src = validate_safe_path(source_path, allowed_roots, allow_root_itself=False)
    except UnsafePathError as exc:
        return OperationPreview(
            operation_type=operation_type,
            source_path=Path(source_path),
            destination_path=Path(destination_path) if destination_path else None,
            valid=False,
            summary="Blocked unsafe source path.",
            error=str(exc),
        )

    if operation_type == "mkdir":
        if src.exists():
            return OperationPreview(
                operation_type="mkdir",
                source_path=src,
                destination_path=None,
                valid=False,
                summary="Directory already exists.",
                error=f"Path already exists: {src}",
            )
        return OperationPreview(
            operation_type="mkdir",
            source_path=src,
            destination_path=None,
            valid=True,
            summary=f"Create directory '{src.name}' at {src}",
        )

    if not destination_path:
        return OperationPreview(
            operation_type=operation_type,
            source_path=src,
            destination_path=None,
            valid=False,
            summary="Missing destination path.",
            error="destination_path is required for move and rename operations.",
        )

    try:
        dst = validate_safe_path(destination_path, allowed_roots, allow_root_itself=False)
    except UnsafePathError as exc:
        return OperationPreview(
            operation_type=operation_type,
            source_path=src,
            destination_path=Path(destination_path),
            valid=False,
            summary="Blocked unsafe destination path.",
            error=str(exc),
        )

    if not src.exists():
        return OperationPreview(
            operation_type=operation_type,
            source_path=src,
            destination_path=dst,
            valid=False,
            summary="Source does not exist.",
            error=f"Source path not found: {src}",
        )

    if operation_type == "rename" and src.parent != dst.parent:
        return OperationPreview(
            operation_type="rename",
            source_path=src,
            destination_path=dst,
            valid=False,
            summary="Rename must stay in the same directory.",
            error="Use 'move' to change parent directory.",
        )

    if dst.exists():
        return OperationPreview(
            operation_type=operation_type,
            source_path=src,
            destination_path=dst,
            valid=False,
            summary="Destination collision.",
            error=f"Destination already exists (refusing overwrite): {dst}",
        )

    verb = "Rename" if operation_type == "rename" else "Move"
    return OperationPreview(
        operation_type=operation_type,
        source_path=src,
        destination_path=dst,
        valid=True,
        summary=f"{verb} '{src.name}' -> '{dst}'",
    )


def _row_to_op(row: sqlite3.Row) -> OperationRecord:
    return OperationRecord(
        id=int(row["id"]),
        operation_type=str(row["operation_type"]),  # type: ignore[arg-type]
        source_path=str(row["source_path"]),
        destination_path=str(row["destination_path"]) if row["destination_path"] else None,
        status=str(row["status"]),
        created_at=str(row["created_at"]),
        undone_at=str(row["undone_at"]) if row["undone_at"] else None,
    )


def _sync_moved_file_in_db(conn: sqlite3.Connection, old_path: Path, new_path: Path) -> None:
    """Keep indexed file path and name accurate when a tracked file is moved/renamed."""
    conn.execute(
        """
        UPDATE files
        SET path = ?, name = ?, extension = ?
        WHERE path = ?
        """,
        (str(new_path), new_path.name, new_path.suffix.lower(), str(old_path)),
    )


def execute_operation(
    conn: sqlite3.Connection,
    operation_type: OperationType,
    source_path: str | Path,
    destination_path: str | Path | None,
    allowed_roots: Sequence[Path],
) -> OperationRecord:
    """Execute an explicitly approved move, rename, or mkdir and record audit history."""
    check = preview_operation(operation_type, source_path, destination_path, allowed_roots)
    if not check.valid:
        raise UnsafePathError(check.error or check.summary)

    src = check.source_path
    dst = check.destination_path

    if operation_type == "mkdir":
        src.mkdir(parents=True, exist_ok=False)
    else:
        assert dst is not None
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(dst))

    now_iso = datetime.now(tz=UTC).isoformat()
    with conn:
        if operation_type in ("move", "rename") and dst is not None:
            _sync_moved_file_in_db(conn, src, dst)
        cur = conn.execute(
            """
            INSERT INTO operation_history (
                operation_type, source_path, destination_path, status, created_at
            )
            VALUES (?, ?, ?, 'executed', ?)
            """,
            (operation_type, str(src), str(dst) if dst is not None else None, now_iso),
        )
        row = conn.execute(
            "SELECT * FROM operation_history WHERE id = ?", (cur.lastrowid,)
        ).fetchone()
    assert row is not None
    return _row_to_op(row)


def undo_operation(
    conn: sqlite3.Connection,
    operation_id: int,
    allowed_roots: Sequence[Path],
) -> OperationRecord:
    """Reverse a previously executed operation if safe and not already undone."""
    row = conn.execute(
        "SELECT * FROM operation_history WHERE id = ?", (operation_id,)
    ).fetchone()
    if row is None:
        raise ValueError(f"Operation {operation_id} not found")
    if row["status"] != "executed":
        raise ValueError(f"Operation {operation_id} cannot be undone (status={row['status']})")

    op_type: OperationType = str(row["operation_type"])  # type: ignore[assignment]
    if op_type == "safe_delete":
        raise ValueError("Files sent to the Recycle Bin must be restored from your Recycle Bin.")
    src = validate_safe_path(str(row["source_path"]), allowed_roots)

    if op_type == "mkdir":
        if not src.exists():
            raise UnsafePathError(f"Directory no longer exists: {src}")
        if any(src.iterdir()):
            raise UnsafePathError(f"Cannot undo mkdir because directory is not empty: {src}")
        src.rmdir()
    else:
        dst_raw = row["destination_path"]
        if not dst_raw:
            raise ValueError("Missing destination_path on historical move/rename")
        dst = validate_safe_path(str(dst_raw), allowed_roots)
        if not dst.exists():
            raise UnsafePathError(f"Cannot undo: moved target no longer exists at {dst}")
        if src.exists():
            raise UnsafePathError(f"Cannot undo: original path already occupied at {src}")
        src.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(dst), str(src))

    now_iso = datetime.now(tz=UTC).isoformat()
    with conn:
        if op_type in ("move", "rename") and row["destination_path"]:
            _sync_moved_file_in_db(conn, Path(str(row["destination_path"])), src)
        conn.execute(
            "UPDATE operation_history SET status = 'undone', undone_at = ? WHERE id = ?",
            (now_iso, operation_id),
        )
        updated = conn.execute(
            "SELECT * FROM operation_history WHERE id = ?", (operation_id,)
        ).fetchone()
    assert updated is not None
    return _row_to_op(updated)


def list_operation_history(conn: sqlite3.Connection, *, limit: int = 50) -> list[OperationRecord]:
    """Return recent file operations ordered newest first."""
    rows = conn.execute(
        "SELECT * FROM operation_history ORDER BY id DESC LIMIT ?", (limit,)
    ).fetchall()
    return [_row_to_op(r) for r in rows]


def send_to_recycle_bin(target: Path) -> None:
    """Move a single existing file to the OS Recycle Bin / Trash safely."""
    if sys.platform == "win32":
        class _SHFILEOPSTRUCTW(ctypes.Structure):
            _fields_ = [
                ("hwnd", ctypes.wintypes.HWND),
                ("wFunc", ctypes.wintypes.UINT),
                ("pFrom", ctypes.wintypes.LPCWSTR),
                ("pTo", ctypes.wintypes.LPCWSTR),
                ("fFlags", ctypes.wintypes.WORD),
                ("fAnyOperationsAborted", ctypes.wintypes.BOOL),
                ("hNameMappings", ctypes.wintypes.LPVOID),
                ("lpszProgressTitle", ctypes.wintypes.LPCWSTR),
            ]

        fo_delete = 3
        fof_silent = 0x0004
        fof_noconfirmation = 0x0010
        fof_allowundo = 0x0040
        op = _SHFILEOPSTRUCTW(
            hwnd=None,
            wFunc=fo_delete,
            pFrom=f"{target}\0\0",
            pTo=None,
            fFlags=fof_allowundo | fof_noconfirmation | fof_silent,
            fAnyOperationsAborted=False,
            hNameMappings=None,
            lpszProgressTitle=None,
        )
        rc = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
        if rc != 0 or op.fAnyOperationsAborted:
            raise OSError(f"Windows Recycle Bin transfer failed (code={rc}) for {target}")
        return

    trash_dir = Path.home() / ".local" / "share" / "Trash" / "files"
    trash_dir.mkdir(parents=True, exist_ok=True)
    dest = trash_dir / target.name
    if dest.exists():
        dest = trash_dir / f"{target.stem}_{int(datetime.now(tz=UTC).timestamp())}{target.suffix}"
    shutil.move(str(target), str(dest))


def _has_other_duplicate_copy(conn: sqlite3.Connection, src: Path) -> bool:
    """Return True if at least one other existing indexed copy matches `src` by SHA-256."""
    row = conn.execute(
        "SELECT sha256, size FROM files WHERE path = ? AND scan_status = 'indexed'",
        (str(src),),
    ).fetchone()
    if row is None:
        return False

    sha = str(row["sha256"]) if row["sha256"] else ""
    if sha:
        siblings = conn.execute(
            "SELECT path FROM files WHERE sha256 = ? AND scan_status = 'indexed' AND path != ?",
            (sha, str(src)),
        ).fetchall()
        return any(Path(str(s["path"])).is_file() for s in siblings)

    target_hash = compute_sha256(src)
    same_size = conn.execute(
        "SELECT path, sha256 FROM files WHERE size = ? AND scan_status = 'indexed' AND path != ?",
        (int(row["size"]), str(src)),
    ).fetchall()
    for sibling in same_size:
        sib_path = Path(str(sibling["path"]))
        if not sib_path.is_file():
            continue
        sib_hash = str(sibling["sha256"]) if sibling["sha256"] else compute_sha256(sib_path)
        if sib_hash == target_hash:
            return True
    return False


def safe_delete_file(
    conn: sqlite3.Connection,
    raw_path: str | Path,
    allowed_roots: Sequence[Path],
    *,
    require_duplicate: bool = True,
) -> OperationRecord:
    """Safely send a single file to Recycle Bin after validating path and duplicate guards."""
    src = validate_safe_path(raw_path, allowed_roots, allow_root_itself=False)

    if any(part.lower() in _PROTECTED_PROJECT_DIRS for part in src.parts):
        raise UnsafePathError(
            f"Safe delete refuses files inside protected code/VCS directories: {src}"
        )
    if not src.exists():
        raise UnsafePathError(f"File does not exist on disk: {src}")
    if not src.is_file():
        raise UnsafePathError(f"Safe delete only supports individual files, not folders: {src}")

    if require_duplicate:
        if not _has_other_duplicate_copy(conn, src):
            raise UnsafePathError(
                f"Refused safe delete: no other existing duplicate copy remains for {src.name}"
            )

    send_to_recycle_bin(src)
    now_iso = datetime.now(tz=UTC).isoformat()
    with conn:
        conn.execute(
            "UPDATE files SET scan_status = 'deleted' WHERE path = ?",
            (str(src),),
        )
        cur = conn.execute(
            """
            INSERT INTO operation_history (
                operation_type, source_path, destination_path, status, created_at
            ) VALUES (?, ?, ?, 'executed', ?)
            """,
            ("safe_delete", str(src), "Recycle Bin", now_iso),
        )
        op_id = int(cur.lastrowid)
        rec_row = conn.execute(
            "SELECT * FROM operation_history WHERE id = ?", (op_id,)
        ).fetchone()
    assert rec_row is not None
    return _row_to_op(rec_row)
