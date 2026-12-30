"""Brings over the book of someone who used the app when it was called OpenBloom."""

from __future__ import annotations

import os
import shutil

from . import config, db


def carry_over() -> bool:
    """Copy the old book, its backups and the window's memory, once. The originals stay as they were.

    The book is put in place last, so if this is interrupted it starts again next time.
    """
    old, new = config.old_dir(), config.data_dir()
    book = old / "openbloom.db"
    if config.book_path().exists() or not book.is_file():
        return False
    for file in (old / "backups").glob("openbloom-*.db"):
        shutil.copy2(file, config.backup_dir() / file.name.replace("openbloom-", "berg-", 1))
    if old != new and (old / "window").is_dir():
        try:
            shutil.copytree(old / "window", new / "window", dirs_exist_ok=True)
        except (OSError, shutil.Error) as error:  # only the panel layout, and busy while the old app is open
            print(f"The window layout was not brought over: {error}")
    part = new / "carry-over.tmp"
    part.unlink(missing_ok=True)
    source, copy = db.connect(book), db.connect(part)
    try:
        source.backup(copy)  # complete even if the old app is open
    finally:
        copy.close()
        source.close()
    os.replace(part, config.book_path())
    return True
