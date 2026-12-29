"""Reading other programs' files: bank CSV, OFX/QFX, QIF, PDF statements (see pdf.py) and GnuCash books."""

from __future__ import annotations

import csv
import gzip
import hashlib
import html
import io
import re
import sqlite3
import tempfile
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from pathlib import Path
from typing import Any

from .. import db
from .pdf import read_pdf
from .service import GROUPS, Ledger, LedgerError

MAX_BYTES = 200 * 1024 * 1024

# Bank statements ------------------------------------------------------------------


def decode(raw: bytes) -> str:
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1")


def parse_amount(text: str) -> Decimal | None:
    """Understands 1,234.56 / 1.234,56 / (12.00) / 12.00- / 12.00 DR."""
    raw = text.strip()
    if not raw:
        return None
    negative = raw.startswith("(") or "-" in raw or "−" in raw or raw.upper().endswith("DR")
    digits = re.sub(r"[^\d.,]", "", raw).strip(".,")
    if not digits:
        return None
    dot, comma = digits.rfind("."), digits.rfind(",")
    if dot >= 0 and comma >= 0:
        thousands = "," if dot > comma else "."
        digits = digits.replace(thousands, "").replace(",", ".")
    elif comma >= 0:
        # A lone comma followed by three digits separates thousands; otherwise it is the decimal mark.
        grouped = digits.count(",") > 1 or len(digits) - comma - 1 == 3
        digits = digits.replace(",", "" if grouped else ".")
    elif digits.count(".") > 1:
        digits = digits.replace(".", "")
    try:
        value = Decimal(digits)
    except InvalidOperation:
        return None
    return -value if negative else value


_FORMATS = {
    "ymd": ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d", "%Y%m%d"),
    "dmy": ("%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%d/%m/%y", "%d-%m-%y", "%d.%m.%y"),
    "mdy": ("%m/%d/%Y", "%m-%d-%Y", "%m/%d/%y", "%m-%d-%y"),
    "text": ("%d %b %Y", "%d-%b-%Y", "%d-%b-%y", "%d %B %Y", "%b %d, %Y", "%B %d, %Y", "%d %b %y"),
}


def parse_day(text: str, order: str) -> str | None:
    text = text.strip()
    candidates = [text] + ([text[:10]] if re.match(r"\d{4}-\d\d-\d\d[T ]", text) else [])
    for candidate in candidates:
        for pattern in (*_FORMATS["ymd"], *_FORMATS.get(order, ()), *_FORMATS["text"]):
            try:
                return datetime.strptime(candidate, pattern).date().isoformat()
            except ValueError:
                continue
    return None


def guess_order(samples: list[str]) -> str:
    """Tell day/month from month/day by which reading fits more of the dates."""
    fits = {o: sum(parse_day(s, o) is not None for s in samples) for o in ("dmy", "mdy")}
    return "mdy" if fits["mdy"] > fits["dmy"] else "dmy"


def date_is_ambiguous(samples: list[str]) -> bool:
    slashed = [s for s in samples if re.match(r"\s*\d{1,2}[/.-]\d{1,2}[/.-]\d", s)]
    return bool(slashed) and all(parse_day(s, "dmy") and parse_day(s, "mdy") for s in slashed)


_HEADERS = {
    "date": ("date", "posted", "datum", "fecha", "data"),
    "description": ("description", "payee", "narration", "details", "merchant", "memo", "particulars",
                    "reference", "name", "text", "remarks"),
    "debit": ("debit", "withdraw", "money out", "paid out", "spent"),
    "credit": ("credit", "deposit", "money in", "paid in", "received"),
    "amount": ("amount", "value", "betrag", "importe", "sum"),
}


def read_csv(text: str) -> tuple[list[str], list[list[str]]]:
    sample = text[:20000]
    try:
        dialect: Any = csv.Sniffer().sniff(sample, delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    rows = [[c.strip() for c in r] for r in csv.reader(io.StringIO(text), dialect) if any(map(str.strip, r))]
    if len(rows) < 2:
        raise LedgerError("This file has no rows to import.")
    # Banks often put a few lines of account details above the real heading.
    def score(row: list[str]) -> int:
        cells = [c.lower() for c in row]
        return sum(any(w in c for c in cells for w in words) for words in _HEADERS.values())
    best = max(range(min(len(rows) - 1, 25)), key=lambda i: (score(rows[i]), -i))
    width = len(rows[best])
    return rows[best], [r + [""] * (width - len(r)) for r in rows[best + 1:] if len(r) >= 2]


def guess_columns(header: list[str]) -> dict[str, int | None]:
    found: dict[str, int | None] = dict.fromkeys(_HEADERS)
    for role, words in _HEADERS.items():
        for word in words:
            match = next((i for i, h in enumerate(header)
                          if word in h.lower() and i not in found.values()
                          and not (role == "amount" and "balance" in h.lower())), None)
            if match is not None:
                found[role] = match
                break
    if found["debit"] is not None and found["credit"] is not None:
        found["amount"] = None
    elif found["amount"] is not None:
        found["debit"] = found["credit"] = None
    return found


def csv_rows(text: str, columns: dict[str, int | None] | None = None,
             order: str | None = None) -> dict[str, Any]:
    header, body = read_csv(text)
    columns = columns or guess_columns(header)

    def cell(row: list[str], role: str) -> str:
        i = columns.get(role)
        return row[i] if i is not None and 0 <= i < len(row) else ""

    dates = [cell(r, "date") for r in body if cell(r, "date")]
    chosen = order or guess_order(dates)
    rows, skipped = [], 0
    for r in body:
        day = parse_day(cell(r, "date"), chosen)
        amount = parse_amount(cell(r, "amount"))
        if amount is None:
            credit, debit = parse_amount(cell(r, "credit")), parse_amount(cell(r, "debit"))
            if credit is not None or debit is not None:
                amount = abs(credit or Decimal(0)) - abs(debit or Decimal(0))
        if day is None or amount is None:
            skipped += 1
            continue
        if amount:
            rows.append({"date": day, "amount": str(amount), "description": cell(r, "description")})
    return {"format": "csv", "header": header, "sample": body[:3], "columns": columns, "order": chosen,
            "ambiguous_dates": order is None and date_is_ambiguous(dates), "rows": rows,
            "skipped": skipped}


def ofx_rows(text: str) -> dict[str, Any]:
    """OFX 1 (SGML, closing tags optional) and OFX 2 (XML) with one tolerant reader."""
    def field(block: str, tag: str) -> str:
        match = re.search(rf"<{tag}>([^<\r\n]*)", block, re.I)
        return html.unescape(match.group(1).strip()) if match else ""

    rows, skipped = [], 0
    for block in re.split(r"<STMTTRN>", text, flags=re.I)[1:]:
        block = re.split(r"</STMTTRN>|</BANKTRANLIST>", block, maxsplit=1, flags=re.I)[0]
        day = parse_day(field(block, "DTPOSTED")[:8], "ymd")
        amount = parse_amount(field(block, "TRNAMT"))
        if not day or amount is None:
            skipped += 1
            continue
        name, memo = field(block, "NAME"), field(block, "MEMO")
        rows.append({"date": day, "amount": str(amount), "description": name or memo,
                     "memo": memo if name and memo != name else "", "ref": field(block, "FITID")})
    if not rows:
        raise LedgerError("No transactions were found in this OFX file.")
    return {"format": "ofx", "rows": rows, "skipped": skipped}


def qif_rows(text: str, order: str | None = None) -> dict[str, Any]:
    records: list[dict[str, str]] = []
    current: dict[str, str] = {}
    for line in text.splitlines():
        if line.startswith("!"):
            current = {}
        elif line.startswith("^"):
            if current:
                records.append(current)
            current = {}
        elif line:
            current.setdefault(line[0], line[1:].strip())
    if current:
        records.append(current)

    def clean(day: str) -> str:
        return re.sub(r"\s+", "", day.replace("'", "/"))

    dates = [clean(r["D"]) for r in records if "D" in r]
    chosen = order or guess_order(dates)
    rows, skipped = [], 0
    for r in records:
        day = parse_day(clean(r.get("D", "")), chosen)
        amount = parse_amount(r.get("T", r.get("U", "")))
        if not day or amount is None:
            skipped += 1
            continue
        rows.append({"date": day, "amount": str(amount),
                     "description": r.get("P", "") or r.get("M", ""),
                     "memo": r.get("M", "") if r.get("P") else ""})
    if not rows:
        raise LedgerError("No transactions were found in this QIF file.")
    return {"format": "qif", "rows": rows, "skipped": skipped, "order": chosen,
            "ambiguous_dates": order is None and date_is_ambiguous(dates)}


def read_statement(filename: str, raw: bytes, columns: dict[str, int | None] | None = None,
                   order: str | None = None, **pdf_options: Any) -> dict[str, Any]:
    if len(raw) > MAX_BYTES:
        raise LedgerError("This file is too large to import.")
    if b"%PDF-" in raw[:1024]:
        return read_pdf(raw, order=order, **pdf_options)
    text = decode(raw)
    name = filename.lower()
    if name.endswith((".ofx", ".qfx")) or "<OFX>" in text[:4000].upper():
        return ofx_rows(text)
    if name.endswith(".qif") or text.lstrip().lower().startswith("!type:"):
        return qif_rows(text, order)
    return csv_rows(text, columns, order)


def _words(description: str) -> str:
    """The stable part of a bank description: no numbers, dates or punctuation."""
    return " ".join(re.findall(r"[^\W\d_]{2,}", description.lower())[:4])


def suggest(ledger: Ledger, account_id: int, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Mark rows already in the book, and propose categories learned from past entries."""
    learned: dict[str, Counter] = {}
    for r in ledger.conn.execute(
        "SELECT t.description, s.account_id FROM transactions t"
        " JOIN splits s ON s.transaction_id = t.id JOIN accounts a ON a.id = s.account_id"
        " WHERE s.account_id != ? AND a.type != 'stock' AND a.placeholder = 0"
        " AND t.id IN (SELECT transaction_id FROM splits WHERE account_id = ?)"
        " ORDER BY t.id DESC LIMIT 20000", (account_id, account_id)):
        if key := _words(r["description"]):
            learned.setdefault(key, Counter())[r["account_id"]] += 1
    known = {r[0] for r in ledger.conn.execute(
        "SELECT import_key FROM transactions WHERE import_key IS NOT NULL")}
    repeats: Counter = Counter()
    for r in rows:
        identity = r.get("ref") or f"{r['date']}|{Decimal(r['amount']).normalize()}|{r['description']}"
        repeats[identity] += 1
        r["key"] = hashlib.sha256(f"{account_id}|{identity}|{repeats[identity]}".encode()).hexdigest()
        r["duplicate"] = r["key"] in known
        votes = learned.get(_words(r["description"]))
        r["category_id"] = votes.most_common(1)[0][0] if votes else None
    return rows


def commit(ledger: Ledger, account_id: int, rows: list[dict[str, Any]]) -> dict[str, int]:
    account = ledger.account(account_id)
    if account["commodity_kind"] != "currency":
        raise LedgerError("Choose a bank, cash or card account to import into.")
    added = skipped = 0
    with db.atomic(ledger.conn):
        for r in rows:
            if r.get("key") and ledger.conn.execute(
                "SELECT 1 FROM transactions WHERE import_key = ?", (r["key"],)).fetchone():
                skipped += 1
                continue
            amount = Decimal(str(r["amount"]))
            other = r.get("category_id") or ledger.special(
                "expense" if amount < 0 else "income", "Uncategorised", account["currency"])
            ledger.save_transaction({
                "date": r["date"], "description": r["description"], "notes": r.get("memo", ""),
                "currency": account["currency"], "import_key": r.get("key"),
                "splits": [{"account_id": account_id, "value": amount, "reconciled": "c"},
                           {"account_id": other, "value": -amount}]})
            added += 1
    return {"added": added, "skipped": skipped}


# GnuCash --------------------------------------------------------------------------

_GNC_TYPES = {
    "BANK": "bank", "CASH": "cash", "ASSET": "asset", "RECEIVABLE": "asset", "STOCK": "stock",
    "MUTUAL": "stock", "LIABILITY": "liability", "PAYABLE": "liability", "CREDIT": "credit",
    "INCOME": "income", "EXPENSE": "expense", "EQUITY": "equity", "TRADING": "equity",
}


def _gunzip(raw: bytes) -> bytes:
    with gzip.GzipFile(fileobj=io.BytesIO(raw)) as f:
        data = f.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise LedgerError("This file is too large to import.")
    return data


def _gnucash_xml(raw: bytes) -> dict[str, list[dict[str, Any]]]:
    if b"<!DOCTYPE" in raw[:4096] or b"<!ENTITY" in raw:
        raise LedgerError("This file contains XML features GnuCash never writes, so it was refused.")
    try:
        root = ET.fromstring(raw)  # noqa: S314 - entities are refused above
    except ET.ParseError:
        raise LedgerError("This GnuCash file is damaged and can’t be read.") from None

    def bare(tag: str) -> str:
        return tag.rsplit("}", 1)[-1]

    def get(node: ET.Element, *path: str) -> str:
        found: ET.Element | None = node
        for step in path:
            found = next((c for c in found if bare(c.tag) == step), None)
            if found is None:
                return ""
        return (found.text or "").strip()

    accounts, transactions, prices = [], [], []
    # Scheduled-transaction templates repeat these tags, so read only the book's direct children.
    book = next((n for n in root if bare(n.tag) == "book"), root)
    for node in book:
        kind = bare(node.tag)
        if kind == "account":
            slots = {get(s, "key"): get(s, "value") for c in node if bare(c.tag) == "slots" for s in c}
            accounts.append({
                "guid": get(node, "id"), "name": get(node, "name"), "type": get(node, "type"),
                "parent": get(node, "parent") or None, "notes": get(node, "description"),
                "code": get(node, "code"), "space": get(node, "commodity", "space"),
                "symbol": get(node, "commodity", "id"),
                "placeholder": slots.get("placeholder") == "true",
                "hidden": slots.get("hidden") == "true"})
        elif kind == "transaction":
            splits = [{"account": get(s, "account"), "value": get(s, "value"),
                       "quantity": get(s, "quantity"), "memo": get(s, "memo"),
                       "state": get(s, "reconciled-state")}
                      for c in node if bare(c.tag) == "splits" for s in c]
            transactions.append({
                "guid": get(node, "id"), "currency": get(node, "currency", "id"),
                "date": get(node, "date-posted", "date")[:10], "num": get(node, "num"),
                "description": get(node, "description"), "splits": splits})
        elif kind == "pricedb":
            prices += [{"space": get(p, "commodity", "space"), "symbol": get(p, "commodity", "id"),
                        "currency": get(p, "currency", "id"), "date": get(p, "time", "date")[:10],
                        "price": get(p, "value")} for p in node]
    return {"accounts": accounts, "transactions": transactions, "prices": prices}


def _gnucash_sqlite(raw: bytes) -> dict[str, list[dict[str, Any]]]:
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "book.gnucash"
        path.write_bytes(raw)
        source = sqlite3.connect(path)
        source.row_factory = sqlite3.Row
        try:
            commodities = {r["guid"]: r for r in source.execute("SELECT * FROM commodities")}

            def day(value: Any) -> str:
                digits = re.sub(r"\D", "", str(value))[:8]
                return f"{digits[:4]}-{digits[4:6]}-{digits[6:8]}"

            accounts = []
            for r in source.execute("SELECT * FROM accounts"):
                c = commodities.get(r["commodity_guid"])
                accounts.append({
                    "guid": r["guid"], "name": r["name"], "type": r["account_type"],
                    "parent": r["parent_guid"], "notes": r["description"] or "",
                    "code": r["code"] or "", "space": c["namespace"] if c else "",
                    "symbol": c["mnemonic"] if c else "", "placeholder": bool(r["placeholder"]),
                    "hidden": bool(r["hidden"])})
            splits: dict[str, list[dict[str, Any]]] = {}
            for s in source.execute("SELECT * FROM splits"):
                splits.setdefault(s["tx_guid"], []).append({
                    "account": s["account_guid"], "value": f"{s['value_num']}/{s['value_denom']}",
                    "quantity": f"{s['quantity_num']}/{s['quantity_denom']}", "memo": s["memo"] or "",
                    "state": s["reconcile_state"]})
            transactions = [{
                "guid": t["guid"], "currency": commodities[t["currency_guid"]]["mnemonic"],
                "date": day(t["post_date"]), "num": t["num"] or "",
                "description": t["description"] or "", "splits": splits.get(t["guid"], []),
            } for t in source.execute("SELECT * FROM transactions")]
            prices = [{
                "space": commodities[p["commodity_guid"]]["namespace"],
                "symbol": commodities[p["commodity_guid"]]["mnemonic"],
                "currency": commodities[p["currency_guid"]]["mnemonic"], "date": day(p["date"]),
                "price": f"{p['value_num']}/{p['value_denom']}",
            } for p in source.execute("SELECT * FROM prices")]
        except (sqlite3.Error, KeyError, IndexError):
            raise LedgerError("This doesn’t look like a GnuCash book.") from None
        finally:
            source.close()
    return {"accounts": accounts, "transactions": transactions, "prices": prices}


def import_gnucash(ledger: Ledger, raw: bytes) -> dict[str, Any]:
    """Load a whole GnuCash book into a book that has no transactions yet."""
    conn = ledger.conn
    if conn.execute("SELECT 1 FROM transactions LIMIT 1").fetchone():
        raise LedgerError("A GnuCash book can only be brought into an empty OpenBloom book.")
    if raw[:2] == b"\x1f\x8b":
        try:
            raw = _gunzip(raw)
        except (OSError, EOFError):
            raise LedgerError("This GnuCash file is damaged and can’t be read.") from None
    if raw[:15] == b"SQLite format 3":
        book = _gnucash_sqlite(raw)
    elif b"<gnc-v2" in raw[:4096]:
        book = _gnucash_xml(raw)
    else:
        raise LedgerError("This doesn’t look like a GnuCash book.")

    with db.atomic(conn):
        for table in ("budgets", "goals"):
            conn.execute(f"DELETE FROM {table}")
        conn.execute("UPDATE accounts SET parent_id = NULL, name = 'old ' || id")
        conn.execute("DELETE FROM accounts")
        usage = Counter(t["currency"] for t in book["transactions"])
        if usage:
            db.set_setting(conn, "base_currency", ledger.currency(usage.most_common(1)[0][0])["symbol"])

        quoted = {p["symbol"]: p["currency"] for p in book["prices"] if _is_security(p["space"])}
        for t in book["transactions"]:
            for s in t["splits"]:
                quoted.setdefault(s["account"], t["currency"])
        sources = {a["guid"]: a for a in book["accounts"] if a["type"] in _GNC_TYPES}
        ids: dict[str, int] = {}
        renamed = 0

        def add(guid: str, seen: frozenset[str] = frozenset()) -> int:
            nonlocal renamed
            if guid in ids:
                return ids[guid]
            if guid in seen:
                raise LedgerError("This GnuCash book has accounts nested in a loop.")
            a = sources[guid]
            kind = _GNC_TYPES[a["type"]]
            parent = a["parent"] if a["parent"] in sources else None
            parent_id = add(parent, seen | {guid}) if parent else None
            if parent and _GNC_TYPES[sources[parent]["type"]] not in GROUPS[kind]:
                parent_id = None
            if _is_security(a["space"]):
                currency = quoted.get(a["symbol"]) or quoted.get(guid) or ledger.base
                commodity = ledger.security(a["symbol"], currency)
                if kind not in ("stock", "equity"):
                    kind = "stock" if kind in GROUPS["stock"] else kind
            else:
                commodity = ledger.currency(a["symbol"] or ledger.base)
                kind = "asset" if kind == "stock" else kind
            name, attempt = a["name"].strip() or "Unnamed", 1
            while conn.execute("SELECT 1 FROM accounts WHERE name = ? AND ifnull(parent_id, 0) = ?",
                               (name, parent_id or 0)).fetchone():
                attempt += 1
                renamed += attempt == 2
                name = f"{a['name'].strip() or 'Unnamed'} {attempt}"
            ids[guid] = conn.execute(
                "INSERT INTO accounts (parent_id, name, type, commodity_id, placeholder, hidden, notes,"
                " code) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (parent_id, name, kind, commodity["id"], int(a["placeholder"]), int(a["hidden"]),
                 a["notes"], a["code"])).lastrowid
            return ids[guid]

        for guid in sources:
            add(guid)
        fractions = {r["id"]: r["fraction"] for r in conn.execute(
            "SELECT a.id, c.fraction FROM accounts a JOIN commodities c ON c.id = a.commodity_id")}
        skipped = []
        now = datetime.now(UTC).isoformat()
        added = 0
        for t in book["transactions"]:
            try:
                day = date.fromisoformat(t["date"]).isoformat()
                currency = ledger.currency(t["currency"])
                rows = [(ids[s["account"]],
                         round(Fraction(s["value"]) * currency["fraction"]),
                         round(Fraction(s["quantity"]) * fractions[ids[s["account"]]]),
                         s["memo"], s["state"] if s["state"] in ("c", "y") else "n")
                        for s in t["splits"]]
            except (ValueError, KeyError, ZeroDivisionError):
                skipped.append(t["description"] or t["guid"])
                continue
            if not rows or sum(r[1] for r in rows):
                skipped.append(t["description"] or t["guid"])
                continue
            tid = conn.execute(
                "INSERT INTO transactions (date, description, num, currency_id, import_key, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (day, t["description"], t["num"], currency["id"], f"gnucash:{t['guid']}", now)).lastrowid
            conn.executemany(
                "INSERT INTO splits (transaction_id, account_id, value, quantity, memo, reconciled)"
                " VALUES (?, ?, ?, ?, ?, ?)", [(tid, *r) for r in rows])
            added += 1
            for (account_id, value, quantity, *_), s in zip(rows, t["splits"]):
                commodity = conn.execute("SELECT commodity_id FROM accounts WHERE id = ?",
                                         (account_id,)).fetchone()[0]
                if commodity != currency["id"] and value and quantity and value * quantity > 0:
                    ledger.record_price(commodity, currency["symbol"], day,
                                        float(Fraction(s["value"]) / Fraction(s["quantity"])),
                                        "transaction", overwrite=False)
        for p in book["prices"]:
            try:
                price = float(Fraction(p["price"]))
                day = date.fromisoformat(p["date"]).isoformat()
                if price <= 0:
                    continue
                commodity = ledger.security(p["symbol"], p["currency"]) if _is_security(p["space"]) \
                    else ledger.currency(p["symbol"])
                ledger.record_price(commodity["id"], ledger.currency(p["currency"])["symbol"], day,
                                    price, "gnucash")
            except (ValueError, ZeroDivisionError):
                continue
    return {"accounts": len(ids), "transactions": added, "skipped": len(skipped),
            "skipped_examples": skipped[:5], "renamed": renamed, "currency": ledger.base}


def _is_security(space: str) -> bool:
    return bool(space) and space.upper() not in ("CURRENCY", "ISO4217", "TEMPLATE")
