"""Windows and cross-platform drive discovery utilities."""

from __future__ import annotations

import ctypes
import logging
import os
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

logger = logging.getLogger("fileholmes.scanner.drives")

DriveType = Literal["fixed", "removable", "network", "cdrom", "ramdisk", "unknown"]

_WIN_DRIVE_TYPES: dict[int, DriveType] = {
    2: "removable",
    3: "fixed",
    4: "network",
    5: "cdrom",
    6: "ramdisk",
}


@dataclass(frozen=True, slots=True)
class DriveInfo:
    """Metadata describing a discovered storage drive or mount root."""

    path: Path
    drive_type: DriveType
    total_bytes: int | None
    used_bytes: int | None
    free_bytes: int | None
    is_accessible: bool


def _list_raw_drives() -> list[str]:
    """Return raw drive root strings from the OS."""
    if sys.platform == "win32" and hasattr(os, "listdrives"):
        return list(os.listdrives())
    return ["/"]


def _classify_drive(drive_root: str) -> DriveType:
    """Determine drive type using Win32 GetDriveTypeW on Windows."""
    if sys.platform != "win32":
        return "fixed"
    try:
        code = ctypes.windll.kernel32.GetDriveTypeW(drive_root)
        return _WIN_DRIVE_TYPES.get(int(code), "unknown")
    except (AttributeError, OSError):
        return "unknown"


def _read_disk_usage(drive_root: str) -> tuple[int, int, int] | None:
    """Return `(total, used, free)` bytes or `None` if the drive is not ready."""
    try:
        usage = shutil.disk_usage(drive_root)
        return usage.total, usage.used, usage.free
    except OSError as exc:
        logger.warning("Drive %s is inaccessible: %s", drive_root, exc)
        return None


def discover_drives() -> list[DriveInfo]:
    """Discover mounted drives and collect capacity stats without raising on unready drives."""
    drives: list[DriveInfo] = []
    for raw_root in _list_raw_drives():
        drive_type = _classify_drive(raw_root)
        usage = _read_disk_usage(raw_root)
        if usage is None:
            drives.append(
                DriveInfo(
                    path=Path(raw_root),
                    drive_type=drive_type,
                    total_bytes=None,
                    used_bytes=None,
                    free_bytes=None,
                    is_accessible=False,
                )
            )
        else:
            total, used, free = usage
            drives.append(
                DriveInfo(
                    path=Path(raw_root),
                    drive_type=drive_type,
                    total_bytes=total,
                    used_bytes=used,
                    free_bytes=free,
                    is_accessible=True,
                )
            )
    return drives
