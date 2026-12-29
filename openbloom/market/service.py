"""One door to market data: picks the source, remembers recent answers, runs lookups side by side."""

from __future__ import annotations

import re
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from . import analytics
from .base import PERIODS, MarketError, Provider

SYMBOL = re.compile(r"^[A-Z0-9^][A-Z0-9.\-=^&]{0,19}$")
TTL = {"quote": 60, "history": 300, "news": 300, "movers": 120, "options": 120}
WARMUP = 210  # extra bars so that long averages cover the whole visible period


def clean(symbol: str) -> str:
    symbol = symbol.strip().upper()
    if not SYMBOL.match(symbol):
        raise MarketError("not_found", f"“{symbol[:24]}” is not a ticker symbol.")
    return symbol


class Market:
    def __init__(self) -> None:
        self._provider: Provider | None = None
        self._cache: dict[tuple, tuple[float, Any]] = {}
        self._locks: dict[tuple, threading.Lock] = {}
        self._guard = threading.Lock()
        self._pool = ThreadPoolExecutor(max_workers=8, thread_name_prefix="market")

    def use(self, name: str) -> None:
        if name == (self._provider.name if self._provider else "off"):
            return
        if name == "yahoo":
            from .yahoo import Yahoo
            self._provider = Yahoo()
        elif name == "demo":
            from .demo import Demo
            self._provider = Demo()
        else:
            self._provider = None
        with self._guard:
            self._cache.clear()

    @property
    def provider(self) -> Provider:
        if not self._provider:
            raise MarketError("off", "Market data is switched off.")
        return self._provider

    @property
    def status(self) -> dict[str, Any]:
        p = self._provider
        return {"source": p.name, "label": p.label, "simulated": p.simulated, "defaults": p.defaults} if p \
            else {"source": "off", "label": "Off", "simulated": False, "defaults": []}

    def _ask(self, kind: str, *args: Any, fresh: bool = False) -> Any:
        provider = self.provider
        key = (provider.name, kind, *args)
        ttl = TTL.get(kind, 3600)
        with self._guard:
            if len(self._cache) > 2000:
                self._cache.clear()
                self._locks.clear()
            lock = self._locks.setdefault(key, threading.Lock())
        with lock:  # identical requests wait for one answer instead of asking twice
            hit = self._cache.get(key)
            if hit and not fresh and time.monotonic() - hit[0] < ttl:
                return hit[1]
            result = getattr(provider, kind)(*args)
            self._cache[key] = (time.monotonic(), result)
            return result

    def _together(self, items: list[Any], action: Callable[[Any], Any]) -> list[Any]:
        """Run lookups side by side. A failed one comes back as its MarketError."""
        def safe(item: Any) -> Any:
            try:
                return action(item)
            except MarketError as error:
                return error
        return list(self._pool.map(safe, items))

    # Lookups ---------------------------------------------------------------------

    def quote(self, symbol: str, fresh: bool = False) -> dict[str, Any]:
        q = dict(self._ask("quote", clean(symbol), fresh=fresh))
        q["change"] = q["price"] - q["previous"] if q["previous"] else None
        q["change_pct"] = q["change"] / q["previous"] * 100 if q["previous"] else None
        return q

    def quotes(self, symbols: list[str]) -> dict[str, Any]:
        wanted = list(dict.fromkeys(symbols))[:60]
        found = self._together(wanted, self.quote)
        good = [q for q in found if not isinstance(q, MarketError)]
        failed = {s: str(q) for s, q in zip(wanted, found) if isinstance(q, MarketError)}
        if wanted and not good:
            raise next(q for q in found if isinstance(q, MarketError))
        return {"quotes": good, "failed": failed}

    def history(self, symbol: str, period: str = "1y") -> dict[str, Any]:
        """Bars for the period, with indicators that already account for the days before it."""
        if period not in PERIODS:
            raise MarketError("unsupported", f"“{period}” is not a chart period.")
        symbol, interval = clean(symbol), PERIODS[period]
        shown = self._ask("history", symbol, period, interval)
        longer = {"1mo": "2y", "3mo": "2y", "6mo": "2y", "1y": "2y", "2y": "5y"}.get(period)
        bars = shown["bars"]
        if longer:
            bars = self._ask("history", symbol, longer, interval)["bars"]
            start = shown["bars"][0]["time"]
            first = next((i for i, b in enumerate(bars) if b["time"] >= start), 0)
            bars = bars[max(0, first - WARMUP):]
        lines = analytics.indicators(bars)
        keep = min(len(shown["bars"]), len(bars))

        def tail(value: Any) -> Any:
            return {k: tail(v) for k, v in value.items()} if isinstance(value, dict) else value[-keep:]

        return {"symbol": symbol, "name": shown["name"], "currency": shown["currency"], "period": period,
                "interval": interval, "bars": bars[-keep:], "indicators": tail(lines)}

    def daily(self, symbol: str, period: str = "2y") -> list[dict[str, Any]]:
        return self._ask("history", clean(symbol), period, "1d")["bars"]

    def trend(self, symbol: str) -> dict[str, Any]:
        bars = self.daily(symbol)
        result = analytics.reading([b["close"] for b in bars])
        return {"symbol": clean(symbol), "as_of": bars[-1]["time"], **result}

    def compare(self, symbols: list[str], period: str = "1y") -> dict[str, Any]:
        symbols = [clean(s) for s in dict.fromkeys(symbols)][:6]
        if len(symbols) < 2:
            raise MarketError("unsupported", "Name at least two securities to compare.")
        if PERIODS.get(period) != "1d":
            period = "1y"
        found = self._together(symbols, lambda s: self.daily(s, period))
        for f in found:
            if isinstance(f, MarketError):
                raise f
        days, closes = analytics.aligned(dict(zip(symbols, found)))
        if len(days) < 3:
            raise MarketError("not_found", "These securities have too few trading days in common.")
        moves = {s: analytics.returns(c) for s, c in closes.items()}
        return {
            "period": period, "times": days, "symbols": symbols,
            "series": {s: [(v / c[0] - 1) * 100 for v in c] for s, c in closes.items()},
            "stats": {s: {"return": c[-1] / c[0] - 1, "volatility": analytics.volatility(c),
                          "worst": analytics.drawdown(c)["worst"]} for s, c in closes.items()},
            "correlation": [[analytics.correlation(moves[a], moves[b]) for b in symbols] for a in symbols]}

    def board(self, name: str) -> dict[str, Any]:
        rows = self.provider.boards.get(name)
        if not rows:
            raise MarketError("unsupported", f"{self.provider.label} has no “{name}” board.")
        found = {q["symbol"]: q for q in self.quotes([r[0] for r in rows])["quotes"]}
        return {"board": name, "rows": [{**found.get(s, {"symbol": s, "price": None}), "name": n, "group": g}
                                        for s, n, g in rows]}

    def currencies(self, codes: list[str]) -> dict[str, Any]:
        codes = [c.upper() for c in codes if re.fullmatch(r"[A-Za-z]{3}", c)][:10]
        others = [c for c in codes if c != "USD"]
        found = self._together(others, lambda c: self.quote(self.provider.fx_symbol(c, "USD")))
        if others and all(isinstance(q, MarketError) for q in found):
            raise found[0]
        now, before = {"USD": 1.0}, {"USD": 1.0}
        for c, q in zip(others, found):
            if not isinstance(q, MarketError):
                now[c], before[c] = q["price"], q["previous"] or q["price"]
        codes = [c for c in codes if c in now]
        return {"codes": codes, "rates": [[now[a] / now[b] for b in codes] for a in codes],
                "changes": [[((now[a] / now[b]) / (before[a] / before[b]) - 1) * 100 for b in codes]
                            for a in codes]}

    def lookup(self, kind: str, symbol: str, *args: Any) -> Any:
        return self._ask(kind, clean(symbol), *args)

    def movers(self, kind: str) -> list[dict[str, Any]]:
        return self._ask("movers", kind)

    def search(self, query: str) -> list[dict[str, Any]]:
        query = query.strip()[:60]
        return self._ask("search", query) if query else []
