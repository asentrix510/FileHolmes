"""Iterative filesystem walker with exclusions, symlink guards, and error isolation."""

from __future__ import annotations

import fnmatch
import logging
import os
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path

from fileholmes.config import Settings

logger = logging.getLogger("fileholmes.scanner.walker")


@dataclass(frozen=True, slots=True)
class DiscoveredFolder:
    """Represents an accessible directory discovered during traversal."""

    path: Path
    name: str
    parent_path: Path | None
    has_git: bool = False


@dataclass(frozen=True, slots=True)
class DiscoveredFile:
    """Represents an accessible file discovered during traversal with cached stat."""

    path: Path
    name: str
    parent_path: Path
    stat_result: os.stat_result


@dataclass(frozen=True, slots=True)
class ScanError:
    """Non-fatal filesystem access error captured during traversal."""

    path: Path
    error_type: str
    message: str


ScanEvent = DiscoveredFolder | DiscoveredFile | ScanError


def _is_link_or_junction(entry: os.DirEntry[str]) -> bool:
    """Return True if entry is a symbolic link or Windows NTFS directory junction."""
    if entry.is_symlink():
        return True
    is_junction = getattr(entry, "is_junction", None)
    return bool(is_junction and is_junction())


def _matches_any_pattern(name: str, path_str: str, patterns: tuple[str, ...]) -> bool:
    """Check case-insensitive glob patterns against entry name and normalized path."""
    name_lower = name.lower()
    norm_path_lower = path_str.replace("\\", "/").lower()
    for pattern in patterns:
        pat_lower = pattern.lower()
        target = norm_path_lower if ("/" in pat_lower or "**" in pat_lower) else name_lower
        if fnmatch.fnmatchcase(target, pat_lower):
            return True
    return False


def _dir_identity(path: Path, follow_symlinks: bool) -> tuple[int, int] | None:
    """Return `(st_dev, st_ino)` for cycle detection when inode is non-zero."""
    try:
        st = os.stat(path) if follow_symlinks else os.lstat(path)
    except OSError:
        return None
    if st.st_ino == 0:
        return None
    return (st.st_dev, st.st_ino)


def walk_roots(
    roots: Sequence[Path],
    settings: Settings,
) -> Iterator[ScanEvent]:
    """Traverse `roots` iteratively using `os.scandir`, yielding folders, files, and errors.

    Uses an explicit stack (O(depth) memory) rather than Python recursion, prunes excluded
    subtrees before descending, guards against symlink/junction loops, and isolates
    permission or TOCTOU `OSError` failures as `ScanError` events.
    """
    excluded_dirs = settings.all_excluded_dir_names()
    excluded_patterns = settings.all_excluded_patterns()
    follow_symlinks = settings.follow_symlinks
    visited_dirs: set[tuple[int, int]] = set()

    # Push in reverse so the first configured root is popped and scanned first.
    stack: list[tuple[Path, Path | None]] = [
        (root.expanduser().resolve(), None) for root in reversed(roots)
    ]

    while stack:
        current_dir, parent_dir = stack.pop()

        if follow_symlinks:
            identity = _dir_identity(current_dir, follow_symlinks=True)
            if identity is not None:
                if identity in visited_dirs:
                    logger.debug("Skipping already-visited directory cycle: %s", current_dir)
                    continue
                visited_dirs.add(identity)

        try:
            with os.scandir(current_dir) as entries:
                subdirs_to_push: list[tuple[Path, Path]] = []
                file_events: list[DiscoveredFile] = []
                error_events: list[ScanError] = []
                has_git = False

                for entry in entries:
                    try:
                        is_link = _is_link_or_junction(entry)
                        if is_link and not follow_symlinks:
                            logger.debug("Skipping symlink/junction: %s", entry.path)
                            continue

                        if entry.is_dir(follow_symlinks=follow_symlinks):
                            if entry.name.lower() == ".git":
                                has_git = True
                            if entry.name.lower() in excluded_dirs:
                                continue
                            if _matches_any_pattern(entry.name, entry.path, excluded_patterns):
                                continue
                            subdirs_to_push.append((Path(entry.path), current_dir))
                        elif entry.is_file(follow_symlinks=follow_symlinks):
                            if _matches_any_pattern(entry.name, entry.path, excluded_patterns):
                                continue
                            stat_result = entry.stat(follow_symlinks=follow_symlinks)
                            file_events.append(
                                DiscoveredFile(
                                    path=Path(entry.path),
                                    name=entry.name,
                                    parent_path=current_dir,
                                    stat_result=stat_result,
                                )
                            )
                    except OSError as exc:
                        error_events.append(
                            ScanError(
                                path=Path(entry.path),
                                error_type=type(exc).__name__,
                                message=str(exc),
                            )
                        )

                yield DiscoveredFolder(
                    path=current_dir,
                    name=current_dir.name or str(current_dir),
                    parent_path=parent_dir,
                    has_git=has_git,
                )
                yield from file_events
                yield from error_events

                # Reverse child folders so stack LIFO pops them in scandir order.
                for subdir in reversed(subdirs_to_push):
                    stack.append(subdir)
        except OSError as exc:
            logger.warning("Cannot scan directory %s: %s", current_dir, exc)
            yield ScanError(
                path=current_dir,
                error_type=type(exc).__name__,
                message=str(exc),
            )
