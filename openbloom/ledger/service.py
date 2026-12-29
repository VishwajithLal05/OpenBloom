"""Accounts and transactions. Every write goes through here, so every entry balances."""

from __future__ import annotations

import sqlite3
from collections import defaultdict
from datetime import UTC, date, datetime
from typing import Any

from .. import db
from .money import (
    CRYPTO_FRACTION,
    SECURITY_FRACTION,
    LedgerError,
    currency_fraction,
    from_units,
    to_units,
)

ASSETS = ("asset", "bank", "cash", "stock")
LIABILITIES = ("liability", "credit")
# Types that naturally carry a credit balance are shown with the sign flipped.
CREDIT_TYPES = (*LIABILITIES, "income", "equity")
GROUPS = {
    "asset": ASSETS, "bank": ASSETS, "cash": ASSETS, "stock": ASSETS,
    "liability": LIABILITIES, "credit": LIABILITIES,
    "income": ("income",), "expense": ("expense",), "equity": ("equity",),
}

STARTER: dict[str, tuple[str, list[Any]]] = {
    "Assets": ("asset", [("Checking", "bank"), ("Savings", "bank"), ("Cash", "cash"),
                         ("Investments", "asset")]),
    "Liabilities": ("liability", [("Credit card", "credit"), ("Loans", "liability")]),
    "Income": ("income", [("Salary", "income"), ("Interest", "income"), ("Dividends", "income"),
                          ("Gifts received", "income"), ("Other income", "income")]),
    "Expenses": ("expense", [(n, "expense") for n in (
        "Housing", "Groceries", "Eating out", "Transport", "Utilities", "Health", "Insurance",
        "Shopping", "Entertainment", "Subscriptions", "Travel", "Education", "Gifts and charity",
        "Fees and interest", "Taxes", "Other")]),
    "Equity": ("equity", [("Opening balances", "equity")]),
}


def parse_date(text: str) -> str:
    try:
        return date.fromisoformat(str(text)[:10]).isoformat()
    except ValueError:
        raise LedgerError(f"“{text}” is not a date. Use the form 2026-01-31.") from None


class Ledger:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    # Commodities -----------------------------------------------------------------

    @property
    def base(self) -> str:
        return db.get_setting(self.conn, "base_currency", "USD")

    def currency(self, code: str) -> sqlite3.Row:
        code = code.strip().upper()
        if len(code) != 3 or not code.isalpha() or not code.isascii():
            raise LedgerError(f"“{code}” is not a three-letter currency code.")
        self.conn.execute(
            "INSERT OR IGNORE INTO commodities (kind, symbol, fraction) VALUES ('currency', ?, ?)",
            (code, currency_fraction(code)),
        )
        return self.conn.execute(
            "SELECT * FROM commodities WHERE kind = 'currency' AND symbol = ?", (code,)
        ).fetchone()

    def security(self, symbol: str, currency: str, name: str = "") -> sqlite3.Row:
        symbol = symbol.strip().upper()
        if not symbol or len(symbol) > 32:
            raise LedgerError("Enter the ticker symbol of the investment.")
        self.currency(currency)
        crypto = "-" in symbol and symbol.rsplit("-", 1)[1] == currency
        self.conn.execute(
            "INSERT OR IGNORE INTO commodities (kind, symbol, name, fraction, currency) "
            "VALUES ('security', ?, ?, ?, ?)",
            (symbol, name, CRYPTO_FRACTION if crypto else SECURITY_FRACTION, currency.upper()),
        )
        return self.conn.execute(
            "SELECT * FROM commodities WHERE kind = 'security' AND symbol = ?", (symbol,)
        ).fetchone()

    # Accounts --------------------------------------------------------------------

    def setup(self, currency: str) -> None:
        """Create the starter accounts for a new book."""
        with db.atomic(self.conn):
            if self.conn.execute("SELECT 1 FROM accounts LIMIT 1").fetchone():
                raise LedgerError("This book already has accounts.")
            code = self.currency(currency)["symbol"]
            db.set_setting(self.conn, "base_currency", code)
            for name, (kind, children) in STARTER.items():
                top = self.add_account(name, kind, placeholder=True)
                for child, child_kind in children:
                    self.add_account(child, child_kind, parent_id=top,
                                     placeholder=child == "Investments")

    def account(self, account_id: int) -> sqlite3.Row:
        row = self.conn.execute(
            "SELECT a.*, c.kind AS commodity_kind, c.symbol AS commodity, c.fraction, "
            "ifnull(c.currency, c.symbol) AS currency "
            "FROM accounts a JOIN commodities c ON c.id = a.commodity_id WHERE a.id = ?",
            (account_id,),
        ).fetchone()
        if not row:
            raise LedgerError("That account no longer exists.")
        return row

    def add_account(self, name: str, kind: str, parent_id: int | None = None,
                    currency: str | None = None, symbol: str | None = None,
                    placeholder: bool = False, notes: str = "", code: str = "") -> int:
        name = name.strip()
        if not name:
            raise LedgerError("Give the account a name.")
        if kind not in GROUPS:
            raise LedgerError(f"“{kind}” is not an account type.")
        if parent_id is not None:
            self._check_parent(kind, parent_id)
        if kind == "stock":
            if not symbol:
                raise LedgerError("An investment account needs a ticker symbol.")
            commodity = self.security(symbol, currency or self.base)
        else:
            commodity = self.currency(currency or self.base)
        try:
            return self.conn.execute(
                "INSERT INTO accounts (parent_id, name, type, commodity_id, placeholder, notes, code)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                (parent_id, name, kind, commodity["id"], int(placeholder), notes, code),
            ).lastrowid
        except sqlite3.IntegrityError:
            raise LedgerError(f"There is already an account called “{name}” there.") from None

    def _check_parent(self, kind: str, parent_id: int, moving: int | None = None) -> None:
        parent = self.account(parent_id)
        if parent["type"] not in GROUPS[kind]:
            raise LedgerError(f"“{parent['name']}” holds a different kind of account.")
        while parent is not None:
            if parent["id"] == moving:
                raise LedgerError("An account can’t be placed inside itself.")
            parent = self.account(parent["parent_id"]) if parent["parent_id"] else None

    def update_account(self, account_id: int, changes: dict[str, Any]) -> None:
        account = self.account(account_id)
        if "name" in changes:
            changes["name"] = str(changes["name"]).strip()
            if not changes["name"]:
                raise LedgerError("Give the account a name.")
        if changes.get("parent_id") is not None:
            self._check_parent(account["type"], changes["parent_id"], moving=account_id)
        allowed = {k: v for k, v in changes.items()
                   if k in ("name", "parent_id", "notes", "code", "hidden", "placeholder")}
        if not allowed:
            return
        try:
            self.conn.execute(
                f"UPDATE accounts SET {', '.join(f'{k} = ?' for k in allowed)} WHERE id = ?",
                (*allowed.values(), account_id),
            )
        except sqlite3.IntegrityError:
            raise LedgerError("There is already an account with that name there.") from None

    def delete_account(self, account_id: int) -> None:
        self.account(account_id)
        if self.conn.execute("SELECT 1 FROM accounts WHERE parent_id = ?", (account_id,)).fetchone():
            raise LedgerError("Move or delete the accounts inside this one first.")
        if self.conn.execute("SELECT 1 FROM splits WHERE account_id = ?", (account_id,)).fetchone():
            raise LedgerError("This account has transactions. Hide it instead, so your history stays.")
        self.conn.execute("DELETE FROM accounts WHERE id = ?", (account_id,))

    def find(self, *path: str) -> int | None:
        parent: int | None = None
        for name in path:
            row = self.conn.execute(
                "SELECT id FROM accounts WHERE name = ? AND ifnull(parent_id, 0) = ?",
                (name, parent or 0),
            ).fetchone()
            if not row:
                return None
            parent = row["id"]
        return parent

    def special(self, kind: str, name: str, currency: str) -> int:
        """An account OpenBloom needs for itself, created the first time it is used."""
        row = self.conn.execute(
            "SELECT a.id FROM accounts a JOIN commodities c ON c.id = a.commodity_id "
            "WHERE a.type = ? AND a.placeholder = 0 AND c.symbol = ? AND a.name IN (?, ?) LIMIT 1",
            (kind, currency, name, f"{name} ({currency})"),
        ).fetchone()
        if row:
            return row["id"]
        parent = self.conn.execute(
            "SELECT id FROM accounts WHERE type = ? AND parent_id IS NULL ORDER BY id LIMIT 1", (kind,)
        ).fetchone()
        parent_id = parent["id"] if parent else None
        taken = self.conn.execute(
            "SELECT 1 FROM accounts WHERE name = ? AND ifnull(parent_id, 0) = ?", (name, parent_id or 0)
        ).fetchone()
        return self.add_account(f"{name} ({currency})" if taken else name, kind, parent_id, currency)

    # Transactions ----------------------------------------------------------------

    def _prepare(self, data: dict[str, Any]) -> tuple[sqlite3.Row, list[tuple]]:
        currency = self.currency(data.get("currency") or self.base)
        rows, total = [], 0
        for split in data["splits"]:
            account = self.account(split["account_id"])
            if account["placeholder"]:
                raise LedgerError(f"“{account['name']}” is only a heading. Choose an account inside it.")
            value = to_units(split["value"], currency["fraction"])
            if split.get("quantity") is not None:
                quantity = to_units(split["quantity"], account["fraction"])
            elif account["commodity_id"] == currency["id"]:
                quantity = value
            elif account["commodity_kind"] == "security":
                raise LedgerError(f"Enter the number of shares for “{account['name']}”.")
            else:
                raise LedgerError(f"Enter the {account['commodity']} amount for “{account['name']}”.")
            if account["commodity_id"] == currency["id"] and quantity != value:
                raise LedgerError(f"The two amounts for “{account['name']}” must match.")
            if value * quantity < 0:
                raise LedgerError(f"The two amounts for “{account['name']}” must have the same sign.")
            reconciled = split.get("reconciled") or "n"
            if reconciled not in ("n", "c", "y"):
                raise LedgerError("Unknown reconciliation state.")
            total += value
            rows.append((account, value, quantity, split.get("memo") or "", reconciled))
        if len(rows) < 2:
            raise LedgerError("A transaction needs at least two accounts: where money left and where it went.")
        if total:
            off = from_units(abs(total), currency["fraction"])
            raise LedgerError(f"The two sides differ by {off:g} {currency['symbol']}. They must match.")
        return currency, rows

    def save_transaction(self, data: dict[str, Any], transaction_id: int | None = None) -> int:
        day = parse_date(data["date"])
        with db.atomic(self.conn):
            currency, rows = self._prepare(data)
            fields = (day, (data.get("description") or "").strip(), data.get("num") or "",
                      data.get("notes") or "", currency["id"])
            if transaction_id is None:
                transaction_id = self.conn.execute(
                    "INSERT INTO transactions (date, description, num, notes, currency_id, import_key,"
                    " created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (*fields, data.get("import_key"), datetime.now(UTC).isoformat()),
                ).lastrowid
            else:
                self._require(transaction_id)
                self.conn.execute(
                    "UPDATE transactions SET date=?, description=?, num=?, notes=?, currency_id=?"
                    " WHERE id=?", (*fields, transaction_id))
                self.conn.execute("DELETE FROM splits WHERE transaction_id = ?", (transaction_id,))
            for account, value, quantity, memo, reconciled in rows:
                self.conn.execute(
                    "INSERT INTO splits (transaction_id, account_id, value, quantity, memo, reconciled)"
                    " VALUES (?, ?, ?, ?, ?, ?)",
                    (transaction_id, account["id"], value, quantity, memo, reconciled))
                if account["commodity_id"] != currency["id"] and value and quantity:
                    price = (value / currency["fraction"]) / (quantity / account["fraction"])
                    self.record_price(account["commodity_id"], currency["symbol"], day, price,
                                      "transaction", overwrite=False)
            return transaction_id

    def _require(self, transaction_id: int) -> None:
        if not self.conn.execute(
            "SELECT 1 FROM transactions WHERE id = ?", (transaction_id,)
        ).fetchone():
            raise LedgerError("That transaction no longer exists.")

    def delete_transaction(self, transaction_id: int) -> None:
        self._require(transaction_id)
        self.conn.execute("DELETE FROM transactions WHERE id = ?", (transaction_id,))

    def record_price(self, commodity_id: int, currency: str, day: str, price: float,
                     source: str, overwrite: bool = True) -> None:
        action = "DO UPDATE SET price = excluded.price, source = excluded.source" if overwrite \
            else "DO NOTHING"
        self.conn.execute(
            "INSERT INTO prices (commodity_id, currency, date, price, source) VALUES (?, ?, ?, ?, ?)"
            f" ON CONFLICT (commodity_id, currency, date) {action}",
            (commodity_id, currency, day, price, source))

    def transactions(self, account_id: int | None = None, query: str = "", start: str = "",
                     end: str = "", limit: int = 200, offset: int = 0) -> list[dict[str, Any]]:
        where, args = ["1 = 1"], []
        if account_id is not None:
            where.append("t.id IN (SELECT transaction_id FROM splits WHERE account_id = ?)")
            args.append(account_id)
        if query:
            where.append("(t.description LIKE ? OR t.notes LIKE ? OR t.id IN (SELECT s.transaction_id"
                         " FROM splits s JOIN accounts a ON a.id = s.account_id"
                         " WHERE s.memo LIKE ? OR a.name LIKE ?))")
            args += [f"%{query}%"] * 4
        if start:
            where.append("t.date >= ?")
            args.append(parse_date(start))
        if end:
            where.append("t.date <= ?")
            args.append(parse_date(end))
        found = self.conn.execute(
            "SELECT t.*, c.symbol AS currency, c.fraction FROM transactions t"
            " JOIN commodities c ON c.id = t.currency_id"
            f" WHERE {' AND '.join(where)} ORDER BY t.date DESC, t.id DESC LIMIT ? OFFSET ?",
            (*args, limit, offset)).fetchall()
        return self._with_splits(found)

    def _with_splits(self, found: list[sqlite3.Row]) -> list[dict[str, Any]]:
        splits: dict[int, list[dict]] = defaultdict(list)
        ids = [t["id"] for t in found]
        for i in range(0, len(ids), 500):
            chunk = ids[i:i + 500]
            for s in self.conn.execute(
                "SELECT s.*, a.name AS account, a.type, c.symbol AS commodity, c.fraction"
                " FROM splits s JOIN accounts a ON a.id = s.account_id"
                " JOIN commodities c ON c.id = a.commodity_id"
                f" WHERE s.transaction_id IN ({','.join('?' * len(chunk))}) ORDER BY s.id", chunk):
                splits[s["transaction_id"]].append(dict(s))
        out = []
        for t in found:
            out.append({
                "id": t["id"], "date": t["date"], "description": t["description"], "num": t["num"],
                "notes": t["notes"], "currency": t["currency"],
                "splits": [{
                    "id": s["id"], "account_id": s["account_id"], "account": s["account"],
                    "type": s["type"], "commodity": s["commodity"], "memo": s["memo"],
                    "reconciled": s["reconciled"],
                    "value": from_units(s["value"], t["fraction"]),
                    "quantity": from_units(s["quantity"], s["fraction"]),
                } for s in splits[t["id"]]],
            })
        return out

    def register(self, account_id: int, limit: int = 300, offset: int = 0) -> dict[str, Any]:
        """An account's lines, newest first, each with the balance after it."""
        account = self.account(account_id)
        sign = -1 if account["type"] in CREDIT_TYPES else 1
        rows = self.conn.execute(
            "SELECT t.id, sum(s.quantity) AS change,"
            " sum(sum(s.quantity)) OVER (ORDER BY t.date, t.id) AS balance,"
            " min(s.reconciled) AS state"
            " FROM splits s JOIN transactions t ON t.id = s.transaction_id WHERE s.account_id = ?"
            " GROUP BY t.id ORDER BY t.date DESC, t.id DESC LIMIT ? OFFSET ?",
            (account_id, limit, offset)).fetchall()
        details = {}
        if rows:
            marks = ",".join("?" * len(rows))
            details = {t["id"]: t for t in self._with_splits(self.conn.execute(
                "SELECT t.*, c.symbol AS currency, c.fraction FROM transactions t"
                f" JOIN commodities c ON c.id = t.currency_id WHERE t.id IN ({marks})",
                [r["id"] for r in rows]).fetchall())}
        totals = self.conn.execute(
            "SELECT count(DISTINCT transaction_id) AS n, ifnull(sum(quantity), 0) AS balance,"
            " ifnull(sum(CASE WHEN reconciled != 'n' THEN quantity END), 0) AS cleared"
            " FROM splits WHERE account_id = ?", (account_id,)).fetchone()
        scale = account["fraction"]
        return {
            "account": {k: account[k] for k in ("id", "name", "type", "commodity", "currency",
                                                "commodity_kind", "placeholder", "notes")},
            "count": totals["n"],
            "balance": sign * from_units(totals["balance"], scale),
            "cleared": sign * from_units(totals["cleared"], scale),
            "rows": [details[r["id"]] | {
                "change": sign * from_units(r["change"], scale),
                "balance": sign * from_units(r["balance"], scale),
                "state": r["state"],
            } for r in rows],
        }

    def set_cleared(self, transaction_id: int, account_id: int, state: str) -> None:
        if state not in ("n", "c", "y"):
            raise LedgerError("Unknown reconciliation state.")
        self._require(transaction_id)
        self.conn.execute(
            "UPDATE splits SET reconciled = ? WHERE transaction_id = ? AND account_id = ?",
            (state, transaction_id, account_id))

    def reconcile(self, account_id: int, statement_balance: Any) -> int:
        """Lock in ticked lines once they add up to the statement."""
        account = self.account(account_id)
        sign = -1 if account["type"] in CREDIT_TYPES else 1
        cleared = self.conn.execute(
            "SELECT ifnull(sum(quantity), 0) FROM splits WHERE account_id = ? AND reconciled != 'n'",
            (account_id,)).fetchone()[0] * sign
        target = to_units(statement_balance, account["fraction"])
        if cleared != target:
            off = from_units(abs(cleared - target), account["fraction"])
            raise LedgerError(f"Ticked lines differ from the statement by {off:g} {account['commodity']}.")
        return self.conn.execute(
            "UPDATE splits SET reconciled = 'y' WHERE account_id = ? AND reconciled = 'c'",
            (account_id,)).rowcount

    def set_opening_balance(self, account_id: int, amount: Any, day: str) -> None:
        account = self.account(account_id)
        sign = -1 if account["type"] in CREDIT_TYPES else 1
        equity = self.special("equity", "Opening balances", account["currency"])
        value = sign * to_units(amount, account["fraction"])
        if value:
            exact = from_units(value, account["fraction"])
            self.save_transaction({
                "date": day, "description": "Opening balance", "currency": account["currency"],
                "splits": [{"account_id": account_id, "value": exact},
                           {"account_id": equity, "value": -exact}]})
