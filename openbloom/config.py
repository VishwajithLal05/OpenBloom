"""Where OpenBloom keeps its files. Nothing here ever leaves the computer."""

from __future__ import annotations

import os
import sys
from pathlib import Path


def data_dir() -> Path:
    """Folder holding the book. Override it with the OPENBLOOM_HOME variable."""
    override = os.environ.get("OPENBLOOM_HOME")
    if override:
        base = Path(override).expanduser()
    elif sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming")) / "OpenBloom"
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support" / "OpenBloom"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "openbloom"
    base.mkdir(parents=True, exist_ok=True)
    if os.name == "posix":
        base.chmod(0o700)
    return base


def book_path() -> Path:
    return data_dir() / "openbloom.db"


def backup_dir() -> Path:
    path = data_dir() / "backups"
    path.mkdir(exist_ok=True)
    return path
