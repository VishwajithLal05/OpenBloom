"""Which book is open, and how a request reaches it."""

from __future__ import annotations

import shutil
import sqlite3
import threading
from collections.abc import Iterator
from datetime import date
from pathlib import Path
from typing import Annotated, Any

from fastapi import Depends, Request

from .. import config, db, demo_book
from ..ledger.reports import Reports
from ..ledger.service import Ledger
from ..market.service import Market


class State:
    def __init__(self) -> None:
        self.market = Market()
        self.demo = False
        self.lock = threading.RLock()  # held while the book file itself is being replaced
        self.demo_path = config.data_dir() / "demo.db"
        conn = db.connect(config.book_path())
        try:
            db.migrate(conn)
            self.market.use(db.get_setting(conn, "market_source", "off"))
        finally:
            conn.close()

    @property
    def path(self) -> Path:
        return self.demo_path if self.demo else config.book_path()

    def set_demo(self, on: bool) -> None:
        with self.lock:
            if on:
                self.demo_path.unlink(missing_ok=True)
                conn = db.connect(self.demo_path)
                try:
                    db.migrate(conn)
                    demo_book.build(conn)
                finally:
                    conn.close()
                self.demo = True
                self.market.use("demo")
            else:
                self.demo = False
                self.demo_path.unlink(missing_ok=True)
                conn = db.connect(config.book_path())
                try:
                    self.market.use(db.get_setting(conn, "market_source", "off"))
                finally:
                    conn.close()

    def restore(self, source: Path) -> None:
        """Replace the open book with a backup, after checking that it is one and keeping a copy."""
        with self.lock:
            candidate = config.data_dir() / "restore.tmp"
            shutil.copyfile(source, candidate)
            try:
                check = db.connect(candidate)
                try:
                    if check.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                        raise ValueError("That backup is damaged.")
                    check.execute("SELECT 1 FROM splits LIMIT 1")
                    db.migrate(check)
                    conn = db.connect(config.book_path())
                    try:
                        db.backup(conn, config.backup_dir())
                        check.backup(conn)
                    finally:
                        conn.close()
                except sqlite3.DatabaseError:
                    raise ValueError("That file is not an OpenBloom backup.") from None
                finally:
                    check.close()
            finally:
                candidate.unlink(missing_ok=True)


def get_state(request: Request) -> State:
    return request.app.state.bloom


def get_conn(state: Annotated[State, Depends(get_state)]) -> Iterator[sqlite3.Connection]:
    with state.lock:
        conn = db.connect(state.path)
    try:
        yield conn
    finally:
        conn.close()


def get_ledger(conn: Annotated[sqlite3.Connection, Depends(get_conn)]) -> Ledger:
    return Ledger(conn)


def get_reports(ledger: Annotated[Ledger, Depends(get_ledger)]) -> Reports:
    return Reports(ledger)


def get_market(state: Annotated[State, Depends(get_state)]) -> Market:
    return state.market


StateDep = Annotated[State, Depends(get_state)]
Conn = Annotated[sqlite3.Connection, Depends(get_conn)]
LedgerDep = Annotated[Ledger, Depends(get_ledger)]
ReportsDep = Annotated[Reports, Depends(get_reports)]
MarketDep = Annotated[Market, Depends(get_market)]


def today() -> str:
    return date.today().isoformat()


Json = dict[str, Any]
