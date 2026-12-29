"""Taking everything out again: a CSV of all entries, or one JSON file with the whole book."""

from __future__ import annotations

import csv
import io
import sqlite3
from typing import Any

from .money import exact
from .service import Ledger

TABLES = ("settings", "commodities", "accounts", "transactions", "splits", "prices", "budgets",
          "goals", "watchlist", "alerts")


def _safe(text: str) -> str:
    """Stop spreadsheets from running a description that starts like a formula."""
    return f"'{text}" if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def to_csv(ledger: Ledger) -> str:
    names = {r["id"]: r for r in ledger.conn.execute("SELECT id, name, parent_id FROM accounts")}

    def path(account_id: int) -> str:
        parts: list[str] = []
        current: int | None = account_id
        while current:
            parts.append(names[current]["name"])
            current = names[current]["parent_id"]
        return ":".join(reversed(parts))

    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["Transaction", "Date", "Number", "Description", "Notes", "Account", "Memo",
                     "Value", "Currency", "Quantity", "Commodity", "Reconciled"])
    for r in ledger.conn.execute(
        "SELECT t.*, s.account_id, s.memo, s.value, s.quantity, s.reconciled, tc.symbol AS currency,"
        " tc.fraction AS tf, c.symbol AS commodity, c.fraction AS af FROM splits s"
        " JOIN transactions t ON t.id = s.transaction_id JOIN accounts a ON a.id = s.account_id"
        " JOIN commodities tc ON tc.id = t.currency_id JOIN commodities c ON c.id = a.commodity_id"
        " ORDER BY t.date, t.id, s.id"):
        writer.writerow([r["id"], r["date"], _safe(r["num"]), _safe(r["description"]),
                         _safe(r["notes"]), _safe(path(r["account_id"])), _safe(r["memo"]),
                         exact(r["value"], r["tf"]), r["currency"], exact(r["quantity"], r["af"]),
                         r["commodity"], r["reconciled"]])
    return out.getvalue()


def to_json(conn: sqlite3.Connection) -> dict[str, Any]:
    return {"format": "openbloom", "version": conn.execute("PRAGMA user_version").fetchone()[0],
            "tables": {t: [dict(r) for r in conn.execute(f"SELECT * FROM {t}")] for t in TABLES}}
