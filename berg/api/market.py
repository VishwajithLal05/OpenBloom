"""Quotes, charts, company data, watchlist and alerts."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from ..market.base import MarketError
from ..market.service import clean
from .state import Conn, Json, MarketDep

router = APIRouter(prefix="/api/market")


def _list(symbols: str) -> list[str]:
    return [clean(s) for s in symbols.split(",") if s.strip()]


@router.get("/quotes")
def quotes(symbols: str, market: MarketDep) -> Json:
    return market.quotes(_list(symbols))


@router.get("/history/{symbol}")
def history(symbol: str, market: MarketDep, period: str = "1y") -> Json:
    return market.history(symbol, period)


@router.get("/trend/{symbol}")
def trend(symbol: str, market: MarketDep) -> Json:
    return market.trend(symbol)


@router.get("/compare")
def compare(symbols: str, market: MarketDep, period: str = "1y") -> Json:
    return market.compare(_list(symbols), period)


@router.get("/board/{name}")
def board(name: str, market: MarketDep) -> Json:
    return market.board(name)


@router.get("/currencies")
def currencies(market: MarketDep, codes: str = "USD,EUR,GBP,JPY,CHF,CAD,AUD,INR") -> Json:
    return market.currencies(codes.split(","))


@router.get("/movers/{kind}")
def movers(kind: Literal["gainers", "losers", "active"], market: MarketDep) -> Json:
    return {"rows": market.movers(kind)}


@router.get("/search")
def search(market: MarketDep, q: str = Query("", max_length=60)) -> Json:
    return {"rows": market.search(q)}


@router.get("/profile/{symbol}")
def profile(symbol: str, market: MarketDep) -> Json:
    return market.lookup("profile", symbol)


@router.get("/financials/{symbol}")
def financials(symbol: str, market: MarketDep, statement: Literal["income", "balance", "cash"] = "income",
               quarterly: bool = False) -> Json:
    return market.lookup("financials", symbol, statement, quarterly)


@router.get("/news/{symbol}")
def news(symbol: str, market: MarketDep) -> Json:
    return {"rows": market.lookup("news", symbol)}


@router.get("/analysts/{symbol}")
def analysts(symbol: str, market: MarketDep) -> Json:
    return market.lookup("analysts", symbol)


@router.get("/options/{symbol}")
def options(symbol: str, market: MarketDep, expiry: str | None = None) -> Json:
    return market.lookup("options", symbol, expiry)


@router.get("/dividends/{symbol}")
def dividends(symbol: str, market: MarketDep) -> Json:
    return market.lookup("dividends", symbol)


@router.get("/holders/{symbol}")
def holders(symbol: str, market: MarketDep) -> Json:
    return market.lookup("holders", symbol)


# Watchlist and alerts are kept in the book -----------------------------------------------


@router.get("/watchlist")
def watchlist(conn: Conn, market: MarketDep) -> Json:
    symbols = [r["symbol"] for r in conn.execute("SELECT symbol FROM watchlist ORDER BY position")]
    if not symbols:
        return {"symbols": [], "quotes": [], "failed": {}}
    return {"symbols": symbols, **market.quotes(symbols)}


@router.put("/watchlist/{symbol}")
def watch(symbol: str, conn: Conn) -> Json:
    conn.execute("INSERT OR IGNORE INTO watchlist (symbol, position)"
                 " VALUES (?, (SELECT ifnull(max(position), 0) + 1 FROM watchlist))", (clean(symbol),))
    return {"ok": True}


@router.delete("/watchlist/{symbol}")
def unwatch(symbol: str, conn: Conn) -> Json:
    conn.execute("DELETE FROM watchlist WHERE symbol = ?", (clean(symbol),))
    return {"ok": True}


class AlertIn(BaseModel):
    symbol: str
    direction: Literal["above", "below"]
    level: float = Field(gt=0, allow_inf_nan=False)


@router.get("/alerts")
def alerts(conn: Conn, market: MarketDep) -> Json:
    """List alerts, checking the open ones against the latest prices."""
    waiting = [r["symbol"] for r in conn.execute(
        "SELECT DISTINCT symbol FROM alerts WHERE triggered_at IS NULL")]
    fired, prices, problem = [], {}, None
    if waiting:
        try:
            prices = {q["symbol"]: q["price"] for q in market.quotes(waiting)["quotes"]}
        except MarketError as error:
            problem = str(error)
    for a in conn.execute("SELECT * FROM alerts WHERE triggered_at IS NULL").fetchall():
        price = prices.get(a["symbol"])
        if price is not None and (price >= a["level"] if a["direction"] == "above" else price <= a["level"]):
            conn.execute("UPDATE alerts SET triggered_at = ?, trigger_price = ? WHERE id = ?",
                         (datetime.now(UTC).isoformat(), price, a["id"]))
            fired.append(a["id"])
    rows = [dict(r) | {"price": prices.get(r["symbol"])} for r in conn.execute(
        "SELECT * FROM alerts ORDER BY triggered_at IS NOT NULL, symbol, level")]
    return {"rows": rows, "fired": fired, "problem": problem}


@router.post("/alerts")
def add_alert(body: AlertIn, conn: Conn) -> Json:
    row = conn.execute("INSERT INTO alerts (symbol, direction, level) VALUES (?, ?, ?)",
                       (clean(body.symbol), body.direction, body.level))
    return {"id": row.lastrowid}


@router.delete("/alerts/{alert_id}")
def delete_alert(alert_id: int, conn: Conn) -> Json:
    conn.execute("DELETE FROM alerts WHERE id = ?", (alert_id,))
    return {"ok": True}
