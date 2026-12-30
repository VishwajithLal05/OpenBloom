"""What a market data source must provide. Add a source by subclassing `Provider`."""

from __future__ import annotations

from typing import Any

PERIODS = {"1d": "5m", "5d": "30m", "1mo": "1d", "3mo": "1d", "6mo": "1d", "1y": "1d", "2y": "1d",
           "5y": "1wk", "10y": "1mo"}


class MarketError(Exception):
    """Market data could not be had. `kind` tells the interface what to offer the person."""

    def __init__(self, kind: str, message: str):
        super().__init__(message)
        self.kind = kind  # off | not_found | rate_limited | unavailable | unsupported


class Provider:
    """Amounts are in the major unit of `currency` (pounds, never pence); times are UTC seconds."""

    name = ""
    label = ""
    simulated = False
    defaults: list[str] = []
    boards: dict[str, list[tuple[str, str, str]]] = {}  # board -> (symbol, name, group)

    def _no(self) -> Any:
        raise MarketError("unsupported", f"{self.label} does not provide this.")

    def quote(self, symbol: str) -> dict[str, Any]:
        """symbol, name, currency, price, previous, time, high, low, volume, year_high, year_low"""
        return self._no()

    def history(self, symbol: str, period: str, interval: str) -> dict[str, Any]:
        """symbol, name, currency, bars: [{time, open, high, low, close, volume}] oldest first"""
        return self._no()

    def profile(self, symbol: str) -> dict[str, Any]:
        return self._no()

    def financials(self, symbol: str, statement: str, quarterly: bool) -> dict[str, Any]:
        """currency, periods: [date], rows: [{name, values}] newest period first"""
        return self._no()

    def news(self, symbol: str) -> list[dict[str, Any]]:
        """[{title, summary, publisher, url, time}] newest first"""
        return self._no()

    def analysts(self, symbol: str) -> dict[str, Any]:
        return self._no()

    def options(self, symbol: str, expiry: str | None) -> dict[str, Any]:
        return self._no()

    def dividends(self, symbol: str) -> dict[str, Any]:
        return self._no()

    def holders(self, symbol: str) -> dict[str, Any]:
        return self._no()

    def movers(self, kind: str) -> list[dict[str, Any]]:
        return self._no()

    def search(self, query: str) -> list[dict[str, Any]]:
        return self._no()

    def fx_symbol(self, currency: str, target: str) -> str:
        return f"{currency}{target}=X"
