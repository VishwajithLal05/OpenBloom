"""SQLite storage: schema, migrations and connections."""

from __future__ import annotations

import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

# Each entry upgrades the book by one version. Never edit a released entry; add a new one.
MIGRATIONS: list[str] = [
    """
    CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);

    CREATE TABLE commodities (
        id        INTEGER PRIMARY KEY,
        kind      TEXT NOT NULL CHECK (kind IN ('currency', 'security')),
        symbol    TEXT NOT NULL,
        name      TEXT NOT NULL DEFAULT '',
        fraction  INTEGER NOT NULL CHECK (fraction > 0),
        currency  TEXT,
        UNIQUE (kind, symbol)
    );

    CREATE TABLE accounts (
        id           INTEGER PRIMARY KEY,
        parent_id    INTEGER REFERENCES accounts(id),
        name         TEXT NOT NULL CHECK (length(trim(name)) > 0),
        type         TEXT NOT NULL CHECK (type IN
                       ('asset','bank','cash','stock','liability','credit','income','expense','equity')),
        commodity_id INTEGER NOT NULL REFERENCES commodities(id),
        code         TEXT NOT NULL DEFAULT '',
        notes        TEXT NOT NULL DEFAULT '',
        placeholder  INTEGER NOT NULL DEFAULT 0,
        hidden       INTEGER NOT NULL DEFAULT 0
    );
    CREATE UNIQUE INDEX accounts_unique_name ON accounts (ifnull(parent_id, 0), name);

    CREATE TABLE transactions (
        id          INTEGER PRIMARY KEY,
        date        TEXT NOT NULL,
        description TEXT NOT NULL DEFAULT '',
        num         TEXT NOT NULL DEFAULT '',
        notes       TEXT NOT NULL DEFAULT '',
        currency_id INTEGER NOT NULL REFERENCES commodities(id),
        import_key  TEXT UNIQUE,
        created_at  TEXT NOT NULL
    );
    CREATE INDEX transactions_date ON transactions (date);

    -- value: smallest unit of the transaction currency; the values of one transaction add up to 0.
    -- quantity: smallest unit of the account's own commodity (shares, or a foreign currency).
    CREATE TABLE splits (
        id             INTEGER PRIMARY KEY,
        transaction_id INTEGER NOT NULL REFERENCES transactions(id) ON DELETE CASCADE,
        account_id     INTEGER NOT NULL REFERENCES accounts(id),
        value          INTEGER NOT NULL,
        quantity       INTEGER NOT NULL,
        memo           TEXT NOT NULL DEFAULT '',
        reconciled     TEXT NOT NULL DEFAULT 'n' CHECK (reconciled IN ('n','c','y'))
    );
    CREATE INDEX splits_account ON splits (account_id);
    CREATE INDEX splits_transaction ON splits (transaction_id);

    CREATE TABLE prices (
        commodity_id INTEGER NOT NULL REFERENCES commodities(id),
        currency     TEXT NOT NULL,
        date         TEXT NOT NULL,
        price        REAL NOT NULL CHECK (price > 0),
        source       TEXT NOT NULL,
        PRIMARY KEY (commodity_id, currency, date)
    );

    CREATE TABLE budgets (
        account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
        month      TEXT NOT NULL,
        amount     INTEGER NOT NULL CHECK (amount >= 0),
        PRIMARY KEY (account_id, month)
    );

    CREATE TABLE goals (
        id          INTEGER PRIMARY KEY,
        name        TEXT NOT NULL,
        target      INTEGER NOT NULL CHECK (target > 0),
        target_date TEXT,
        account_id  INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE
    );

    CREATE TABLE watchlist (symbol TEXT PRIMARY KEY, position INTEGER NOT NULL);

    CREATE TABLE alerts (
        id           INTEGER PRIMARY KEY,
        symbol       TEXT NOT NULL,
        direction    TEXT NOT NULL CHECK (direction IN ('above','below')),
        level        REAL NOT NULL CHECK (level > 0),
        triggered_at TEXT,
        trigger_price REAL
    );
    """,
]


def connect(path: Path | str) -> sqlite3.Connection:
    new = str(path) != ":memory:" and not Path(path).exists()
    conn = sqlite3.connect(path, isolation_level=None, check_same_thread=False, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    if new and os.name == "posix":
        os.chmod(path, 0o600)
    return conn


def migrate(conn: sqlite3.Connection) -> None:
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    if version > len(MIGRATIONS):
        raise RuntimeError(
            "This book was last opened by a newer version of OpenBloom. Update OpenBloom to open it."
        )
    for number, script in enumerate(MIGRATIONS[version:], start=version + 1):
        conn.executescript(f"BEGIN; {script}; PRAGMA user_version = {number}; COMMIT;")


@contextmanager
def atomic(conn: sqlite3.Connection) -> Iterator[None]:
    """Run a block as one unit: everything is saved, or nothing is. Safe to nest."""
    if conn.in_transaction:
        yield
        return
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    conn.execute("COMMIT")


def get_setting(conn: sqlite3.Connection, key: str, default: str = "") -> str:
    row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else default


def set_setting(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute(
        "INSERT INTO settings (key, value) VALUES (?, ?) "
        "ON CONFLICT (key) DO UPDATE SET value = excluded.value",
        (key, value),
    )


def backup(conn: sqlite3.Connection, folder: Path, keep: int = 20) -> Path:
    """Copy the live book to a timestamped file, keeping the newest `keep` copies."""
    target = folder / f"openbloom-{datetime.now():%Y%m%d-%H%M%S-%f}.db"
    copy = connect(target)
    try:
        conn.backup(copy)
    finally:
        copy.close()
    for old in sorted(folder.glob("openbloom-*.db"))[:-keep]:
        old.unlink()
    return target
