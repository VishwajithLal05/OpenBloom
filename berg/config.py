"""Where Berg keeps its files. Nothing here ever leaves the computer."""

from __future__ import annotations

import os
import sys
from pathlib import Path


def _usual(name: str) -> Path:
    if sys.platform == "win32":
        return Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming")) / name
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / name
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / name.lower()


def _chosen() -> Path | None:
    # OPENBLOOM_HOME is from before the app was renamed, and still counts for people who set it
    folder = os.environ.get("BERG_HOME") or os.environ.get("OPENBLOOM_HOME")
    return Path(folder).expanduser() if folder else None


def data_dir() -> Path:
    """Folder holding the book. Override it with the BERG_HOME variable."""
    base = _chosen() or _usual("Berg")
    base.mkdir(parents=True, exist_ok=True)
    if os.name == "posix":
        base.chmod(0o700)
    return base


def old_dir() -> Path:
    """Where the book was when the app was called OpenBloom."""
    return _chosen() or _usual("OpenBloom")


def book_path() -> Path:
    return data_dir() / "berg.db"


def backup_dir() -> Path:
    path = data_dir() / "backups"
    path.mkdir(exist_ok=True)
    return path
