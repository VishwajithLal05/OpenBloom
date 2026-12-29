"""Accounts, transactions, budgets, goals, investments, reports and imports."""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal
from typing import Annotated, Any, Literal

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from .. import config, db
from ..ledger import importers
from ..ledger.money import currency_fraction, to_units
from ..ledger.reports import Reports, shift_month
from ..ledger.service import LedgerError, parse_date
from ..market.base import MarketError
from .state import Conn, Json, LedgerDep, MarketDep, ReportsDep, StateDep, today

router = APIRouter(prefix="/api")
Amount = Annotated[Decimal, Field(allow_inf_nan=False)]


@router.get("/overview")
def overview(reports: ReportsDep) -> Json:
    return reports.overview()


# Accounts -----------------------------------------------------------------------------


@router.get("/accounts")
def accounts(reports: ReportsDep, day: str | None = None) -> Json:
    rows = reports.tree(parse_date(day) if day else None)
    return {"currency": reports.ledger.base, "accounts": rows, "unpriced": sorted(reports.valuer.unpriced)}


class NewAccount(BaseModel):
    name: str
    type: str
    parent_id: int | None = None
    currency: str | None = None
    symbol: str | None = None
    placeholder: bool = False
    notes: str = ""
    code: str = ""
    opening: Amount | None = None
    opening_date: str | None = None


@router.post("/accounts")
def add_account(body: NewAccount, ledger: LedgerDep) -> Json:
    with db.atomic(ledger.conn):
        new = ledger.add_account(body.name, body.type, body.parent_id, body.currency or None, body.symbol,
                                 body.placeholder, body.notes, body.code)
        if body.opening:
            if body.type not in ("asset", "bank", "cash", "liability", "credit"):
                raise LedgerError("Only money and debt accounts take a starting balance.")
            ledger.set_opening_balance(new, body.opening, body.opening_date or today())
    return {"id": new}


class AccountChange(BaseModel):
    name: str | None = None
    parent_id: int | None = None
    notes: str | None = None
    code: str | None = None
    hidden: bool | None = None


@router.patch("/accounts/{account_id}")
def change_account(account_id: int, body: AccountChange, ledger: LedgerDep) -> Json:
    ledger.update_account(account_id, body.model_dump(exclude_none=True))
    return {"ok": True}


@router.delete("/accounts/{account_id}")
def delete_account(account_id: int, ledger: LedgerDep) -> Json:
    ledger.delete_account(account_id)
    return {"ok": True}


@router.get("/accounts/{account_id}/register")
def register(account_id: int, ledger: LedgerDep, limit: int = Query(200, ge=1, le=1000),
             offset: int = Query(0, ge=0)) -> Json:
    return ledger.register(account_id, limit, offset)


class Opening(BaseModel):
    amount: Amount
    date: str


@router.post("/accounts/{account_id}/opening")
def opening(account_id: int, body: Opening, ledger: LedgerDep) -> Json:
    ledger.set_opening_balance(account_id, body.amount, body.date)
    return {"ok": True}


class Reconcile(BaseModel):
    balance: Amount


@router.post("/accounts/{account_id}/reconcile")
def reconcile(account_id: int, body: Reconcile, ledger: LedgerDep) -> Json:
    return {"locked": ledger.reconcile(account_id, body.balance)}


# Transactions -------------------------------------------------------------------------


class SplitIn(BaseModel):
    account_id: int
    value: Amount
    quantity: Amount | None = None
    memo: str = ""
    reconciled: Literal["n", "c", "y"] = "n"


class TransactionIn(BaseModel):
    date: str
    description: str = ""
    num: str = ""
    notes: str = ""
    currency: str | None = None
    splits: list[SplitIn]


@router.get("/transactions")
def transactions(ledger: LedgerDep, account_id: int | None = None, q: str = "", start: str = "",
                 end: str = "", limit: int = Query(100, ge=1, le=1000), offset: int = Query(0, ge=0)) -> Json:
    return {"rows": ledger.transactions(account_id, q, start, end, limit, offset)}


@router.post("/transactions")
def add_transaction(body: TransactionIn, ledger: LedgerDep) -> Json:
    return {"id": ledger.save_transaction(body.model_dump())}


@router.put("/transactions/{transaction_id}")
def change_transaction(transaction_id: int, body: TransactionIn, ledger: LedgerDep) -> Json:
    return {"id": ledger.save_transaction(body.model_dump(), transaction_id)}


@router.delete("/transactions/{transaction_id}")
def delete_transaction(transaction_id: int, ledger: LedgerDep) -> Json:
    ledger.delete_transaction(transaction_id)
    return {"ok": True}


class Cleared(BaseModel):
    account_id: int
    state: Literal["n", "c", "y"]


@router.post("/transactions/{transaction_id}/cleared")
def cleared(transaction_id: int, body: Cleared, ledger: LedgerDep) -> Json:
    ledger.set_cleared(transaction_id, body.account_id, body.state)
    return {"ok": True}


class Quick(BaseModel):
    """`account_id` is the account money leaves (spend, move) or reaches (receive)."""
    kind: Literal["spend", "receive", "move"]
    amount: Annotated[Decimal, Field(gt=0, allow_inf_nan=False)]
    account_id: int
    other_id: int
    date: str
    description: str = ""
    other_amount: Annotated[Decimal, Field(gt=0, allow_inf_nan=False)] | None = None


@router.post("/quick")
def quick(body: Quick, ledger: LedgerDep) -> Json:
    account, other = ledger.account(body.account_id), ledger.account(body.other_id)
    if body.account_id == body.other_id:
        raise LedgerError("Choose two different accounts.")
    sign = 1 if body.kind == "receive" else -1
    if other["commodity"] != account["commodity"] and body.other_amount is None:
        raise LedgerError(f"Enter the {other['commodity']} amount for “{other['name']}”.")
    return {"id": ledger.save_transaction({
        "date": body.date, "description": body.description, "currency": account["commodity"],
        "splits": [{"account_id": body.other_id, "value": -sign * body.amount,
                    "quantity": -sign * body.other_amount if body.other_amount is not None
                    and other["commodity"] != account["commodity"] else None},
                   {"account_id": body.account_id, "value": sign * body.amount}]})}


# Budget and goals ---------------------------------------------------------------------


@router.get("/budget/{month}")
def budget(month: str, reports: ReportsDep) -> Json:
    return reports.budget(month)


class BudgetLine(BaseModel):
    account_id: int
    amount: Amount
    onwards: bool = True


@router.put("/budget/{month}")
def set_budget(month: str, body: list[BudgetLine], reports: ReportsDep) -> Json:
    with db.atomic(reports.conn):
        for line in body:
            reports.set_budget(line.account_id, month, line.amount, line.onwards)
    return {"ok": True}


class GoalIn(BaseModel):
    name: str = Field(min_length=1)
    target: Annotated[Decimal, Field(gt=0, allow_inf_nan=False)]
    target_date: str | None = None
    account_id: int


@router.get("/goals")
def goals(reports: ReportsDep) -> Json:
    return {"currency": reports.ledger.base, "rows": reports.goals()}


@router.post("/goals")
def add_goal(body: GoalIn, ledger: LedgerDep) -> Json:
    if ledger.account(body.account_id)["type"] not in ("asset", "bank", "cash", "stock"):
        raise LedgerError("Choose an account that holds money.")
    row = ledger.conn.execute(
        "INSERT INTO goals (name, target, target_date, account_id) VALUES (?, ?, ?, ?)",
        (body.name.strip(), to_units(body.target, currency_fraction(ledger.base)),
         parse_date(body.target_date) if body.target_date else None, body.account_id))
    return {"id": row.lastrowid}


@router.delete("/goals/{goal_id}")
def delete_goal(goal_id: int, conn: Conn) -> Json:
    conn.execute("DELETE FROM goals WHERE id = ?", (goal_id,))
    return {"ok": True}


# Reports ------------------------------------------------------------------------------


@router.get("/reports/statement")
def statement(reports: ReportsDep, start: str = "", end: str = "") -> Json:
    this = today()
    return reports.statement(parse_date(start) if start else f"{shift_month(this[:7], -5)}-01",
                             parse_date(end) if end else this)


@router.get("/reports/net-worth")
def net_worth(reports: ReportsDep, months: int = Query(24, ge=1, le=240)) -> Json:
    return {"currency": reports.ledger.base, "rows": reports.net_worth_history(months),
            "unpriced": sorted(reports.valuer.unpriced)}


@router.get("/reports/recurring")
def recurring(reports: ReportsDep) -> Json:
    return {"currency": reports.ledger.base, "rows": reports.recurring()}


# Investments --------------------------------------------------------------------------


@router.get("/holdings")
def holdings(reports: ReportsDep) -> Json:
    return reports.holdings()


class Trade(BaseModel):
    action: Literal["buy", "sell", "dividend"]
    symbol: str
    name: str = ""
    currency: str
    shares: Annotated[Decimal, Field(ge=0, allow_inf_nan=False)] = Decimal(0)
    price: Annotated[Decimal, Field(ge=0, allow_inf_nan=False)] = Decimal(0)
    amount: Annotated[Decimal, Field(ge=0, allow_inf_nan=False)] = Decimal(0)
    fee: Annotated[Decimal, Field(ge=0, allow_inf_nan=False)] = Decimal(0)
    cash_account_id: int
    date: str


@router.post("/trades")
def trade(body: Trade, ledger: LedgerDep) -> Json:
    """Write a purchase, sale or dividend as a balanced entry."""
    conn = ledger.conn
    symbol, currency = body.symbol.strip().upper(), body.currency.strip().upper()
    cash = ledger.account(body.cash_account_id)
    if cash["commodity"] != currency:
        raise LedgerError(f"{symbol} trades in {currency}, so choose or add a {currency} account to pay from.")
    with db.atomic(conn):
        splits: list[dict[str, Any]] = []
        if body.action == "dividend":
            if not body.amount:
                raise LedgerError("Enter the amount you received.")
            splits = [{"account_id": cash["id"], "value": body.amount},
                      {"account_id": ledger.special("income", "Dividends", currency), "value": -body.amount}]
            text = f"Dividend from {symbol}"
        else:
            if not body.shares or not body.price:
                raise LedgerError("Enter the number of shares and the price.")
            row = conn.execute(
                "SELECT a.id, c.currency FROM accounts a JOIN commodities c ON c.id = a.commodity_id"
                " WHERE a.type = 'stock' AND c.symbol = ? ORDER BY a.id LIMIT 1", (symbol,)).fetchone()
            if row and row["currency"] != currency:
                raise LedgerError(f"{symbol} is kept in {row['currency']} in this book.")
            if row:
                account_id = row["id"]
            elif body.action == "sell":
                raise LedgerError(f"You don’t hold {symbol}.")
            else:
                parent = conn.execute("SELECT id FROM accounts WHERE type = 'asset' AND placeholder = 1"
                                      " ORDER BY name = 'Investments' DESC, id LIMIT 1").fetchone()
                account_id = ledger.add_account(body.name.strip() or symbol, "stock",
                                                parent["id"] if parent else None, currency, symbol)
                conn.execute("UPDATE commodities SET name = ? WHERE kind = 'security' AND symbol = ?"
                             " AND name = ''", (body.name.strip(), symbol))
            sign = 1 if body.action == "buy" else -1
            if sign < 0 and ledger.register(account_id, 1)["balance"] < float(body.shares) - 1e-9:
                raise LedgerError(f"You hold fewer than {body.shares:f} shares of {symbol}.")
            scale = currency_fraction(currency)
            value = Decimal(to_units(body.shares * body.price, scale)) / scale
            fee = Decimal(to_units(body.fee, scale)) / scale
            splits = [{"account_id": account_id, "value": sign * value, "quantity": sign * body.shares},
                      {"account_id": cash["id"], "value": -sign * value - fee}]
            if fee:
                splits.append({"account_id": ledger.special("expense", "Fees and interest", currency),
                               "value": fee})
            text = f"{body.action.capitalize()} {symbol}"
        return {"id": ledger.save_transaction({"date": body.date, "description": text,
                                               "currency": currency, "splits": splits})}


@router.post("/prices/refresh")
def refresh_prices(ledger: LedgerDep, market: MarketDep, state: StateDep) -> Json:
    """Store prices and exchange rates for what the book holds. Sends symbols only."""
    if state.demo:
        return {"updated": 0, "failed": []}
    _ = market.provider  # raises when market data is off
    base = ledger.base
    wanted = [(r["id"], r["symbol"], r["currency"], r["symbol"]) for r in ledger.conn.execute(
        "SELECT DISTINCT c.* FROM commodities c JOIN accounts a ON a.commodity_id = c.id"
        " WHERE c.kind = 'security'")]
    codes = {r[0] for r in ledger.conn.execute(
        "SELECT c.symbol FROM commodities c JOIN accounts a ON a.commodity_id = c.id WHERE c.kind = 'currency'"
        " UNION SELECT c.currency FROM commodities c JOIN accounts a ON a.commodity_id = c.id"
        " WHERE c.kind = 'security'")} - {base, None}
    wanted += [(ledger.currency(c)["id"], market.provider.fx_symbol(c, base), base, c) for c in sorted(codes)]
    updated, failed = 0, []

    def fetch(item: tuple) -> dict[str, Any]:
        found = market.history(item[1], "2y")
        if found["currency"] and found["currency"] != item[2]:
            raise MarketError("unsupported", f"{item[3]} is quoted in {found['currency']}, not {item[2]}.")
        return found

    for item, found in zip(wanted, market._together(wanted, fetch)):
        if isinstance(found, MarketError):
            if found.kind == "rate_limited":
                raise found
            failed.append({"symbol": item[3], "reason": str(found)})
            continue
        with db.atomic(ledger.conn):
            for bar in found["bars"]:
                day = date.fromordinal(date(1970, 1, 1).toordinal() + bar["time"] // 86400).isoformat()
                ledger.record_price(item[0], item[2], day, bar["close"], market.provider.name)
        updated += 1
    return {"updated": updated, "failed": failed}


# Imports ------------------------------------------------------------------------------


@router.post("/import/preview")
async def import_preview(ledger: LedgerDep, file: Annotated[UploadFile, File()],
                         account_id: Annotated[int, Form()], columns: Annotated[str, Form()] = "",
                         order: Annotated[Literal["", "dmy", "mdy", "ymd"], Form()] = "",
                         password: Annotated[str, Form()] = "",
                         unsigned: Annotated[Literal["", "in", "out"], Form()] = "") -> Json:
    try:
        mapping = {k: v for k, v in json.loads(columns).items() if v is None or isinstance(v, int)} \
            if columns else None
    except (ValueError, AttributeError):
        raise HTTPException(400, "The column choices could not be read.") from None
    account = ledger.account(account_id)
    # A long PDF takes a while to read, so it must not hold up the rest of the app.
    result = await run_in_threadpool(
        importers.read_statement, file.filename or "", await file.read(), mapping, order or None,
        password=password, unsigned=unsigned, card=account["type"] == "credit",
        decimals=len(str(account["fraction"])) - 1)
    importers.suggest(ledger, account_id, result["rows"])
    return result


class ImportRow(BaseModel):
    date: str
    amount: Amount
    description: str = ""
    memo: str = ""
    key: str | None = None
    category_id: int | None = None


class ImportCommit(BaseModel):
    account_id: int
    rows: list[ImportRow]


@router.post("/import/commit")
def import_commit(body: ImportCommit, ledger: LedgerDep, state: StateDep) -> Json:
    if not state.demo:
        db.backup(ledger.conn, config.backup_dir())
    return importers.commit(ledger, body.account_id, [r.model_dump() for r in body.rows])


@router.post("/import/gnucash")
async def import_gnucash(ledger: LedgerDep, state: StateDep, file: Annotated[UploadFile, File()]) -> Json:
    if state.demo:
        raise HTTPException(409, "Leave the demo to import your GnuCash book.")
    raw = await file.read()
    db.backup(ledger.conn, config.backup_dir())
    result = importers.import_gnucash(ledger, raw)
    return result | {"net_worth": Reports(ledger).net_worth(today())}
