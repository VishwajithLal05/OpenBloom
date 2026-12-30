"""Yahoo Finance through the yfinance library.

Unofficial and for personal use: Yahoo's terms restrict automated access, which is why this source
stays off until the person turns it on. Nothing fetched here is shared or redistributed.
"""

from __future__ import annotations

import logging
import math
from datetime import UTC, date, datetime
from typing import Any

from .base import MarketError, Provider

log = logging.getLogger(__name__)

# Some exchanges quote in a hundredth of the currency.
_MINOR = {"GBp": "GBP", "GBX": "GBP", "ZAc": "ZAR", "ILA": "ILS"}


def _num(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _seconds(value: Any) -> int | None:
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return int(value)
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    if isinstance(value, datetime):
        return int((value if value.tzinfo else value.replace(tzinfo=UTC)).timestamp())
    if isinstance(value, date):
        return int(datetime(value.year, value.month, value.day, tzinfo=UTC).timestamp())
    return None


def _refused(error: Exception) -> bool:
    """Yahoo limits the session tokens it hands out; without one, company data answers 401."""
    status = getattr(getattr(error, "response", None), "status_code", None)
    return status == 401 or "HTTP Error 401" in str(error)


class Yahoo(Provider):
    name = "yahoo"
    label = "Yahoo Finance"
    defaults = ["AAPL", "MSFT", "NVDA", "SPY", "BTC-USD"]
    boards = {
        "indices": [
            ("^GSPC", "S&P 500", "Americas"), ("^IXIC", "Nasdaq Composite", "Americas"),
            ("^DJI", "Dow Jones Industrial", "Americas"), ("^RUT", "Russell 2000", "Americas"),
            ("^GSPTSE", "S&P/TSX Composite", "Americas"), ("^BVSP", "Bovespa", "Americas"),
            ("^MXX", "IPC Mexico", "Americas"),
            ("^STOXX50E", "Euro Stoxx 50", "Europe"), ("^FTSE", "FTSE 100", "Europe"),
            ("^GDAXI", "DAX", "Europe"), ("^FCHI", "CAC 40", "Europe"), ("^IBEX", "IBEX 35", "Europe"),
            ("^SSMI", "Swiss Market Index", "Europe"),
            ("^N225", "Nikkei 225", "Asia-Pacific"), ("^HSI", "Hang Seng", "Asia-Pacific"),
            ("000001.SS", "Shanghai Composite", "Asia-Pacific"),
            ("^NSEI", "Nifty 50", "Asia-Pacific"), ("^BSESN", "BSE Sensex", "Asia-Pacific"),
            ("^KS11", "Kospi", "Asia-Pacific"), ("^AXJO", "S&P/ASX 200", "Asia-Pacific"),
        ],
        "sectors": [
            ("XLK", "Technology", "US sector funds"), ("XLF", "Financials", "US sector funds"),
            ("XLV", "Health care", "US sector funds"), ("XLY", "Consumer discretionary", "US sector funds"),
            ("XLC", "Communication", "US sector funds"), ("XLI", "Industrials", "US sector funds"),
            ("XLP", "Consumer staples", "US sector funds"), ("XLE", "Energy", "US sector funds"),
            ("XLU", "Utilities", "US sector funds"), ("XLRE", "Real estate", "US sector funds"),
            ("XLB", "Materials", "US sector funds"),
        ],
        "commodities": [
            ("GC=F", "Gold", "Metals"), ("SI=F", "Silver", "Metals"), ("HG=F", "Copper", "Metals"),
            ("PL=F", "Platinum", "Metals"), ("CL=F", "Crude oil, WTI", "Energy"),
            ("BZ=F", "Crude oil, Brent", "Energy"), ("NG=F", "Natural gas", "Energy"),
            ("ZC=F", "Corn", "Agriculture"), ("ZW=F", "Wheat", "Agriculture"),
            ("ZS=F", "Soybeans", "Agriculture"), ("KC=F", "Coffee", "Agriculture"),
        ],
        "crypto": [
            ("BTC-USD", "Bitcoin", "Crypto"), ("ETH-USD", "Ether", "Crypto"), ("SOL-USD", "Solana", "Crypto"),
            ("XRP-USD", "XRP", "Crypto"), ("BNB-USD", "BNB", "Crypto"), ("ADA-USD", "Cardano", "Crypto"),
            ("DOGE-USD", "Dogecoin", "Crypto"),
        ],
        "rates": [
            ("^IRX", "13 weeks", "US Treasury yields"), ("^FVX", "5 years", "US Treasury yields"),
            ("^TNX", "10 years", "US Treasury yields"), ("^TYX", "30 years", "US Treasury yields"),
        ],
    }

    def __init__(self) -> None:
        import yfinance

        self.yf = yfinance
        yfinance.config.debug.hide_exceptions = False
        logging.getLogger("yfinance").setLevel(logging.CRITICAL)

    def _call(self, what: str, action: Any) -> Any:
        errors = self.yf.exceptions
        try:
            return action()
        except MarketError:
            raise
        except errors.YFRateLimitError:
            raise MarketError("rate_limited", "Yahoo Finance is limiting requests. Wait a few minutes,"
                              " then try again.") from None
        except (errors.YFTickerMissingError, errors.YFInvalidPeriodError):
            raise MarketError("not_found", f"Yahoo Finance has nothing for {what}.") from None
        except Exception as error:  # yfinance raises many types when Yahoo changes or is unreachable
            log.warning("Yahoo request for %s failed: %s", what, error)
            if _refused(error):
                raise MarketError("rate_limited", "Yahoo Finance refused the request. Wait a few minutes,"
                                  " then try again.") from error
            raise MarketError("unavailable", "Yahoo Finance could not be reached. Check your internet"
                              " connection, then try again.") from error

    def history(self, symbol: str, period: str, interval: str) -> dict[str, Any]:
        def load() -> dict[str, Any]:
            ticker = self.yf.Ticker(symbol)
            frame = ticker.history(period=period, interval=interval, auto_adjust=False)
            meta = ticker.history_metadata or {}
            if frame is None or frame.empty:
                raise MarketError("not_found", f"Yahoo Finance has no prices for {symbol}.")
            currency = meta.get("currency") or ""
            scale = 100 if currency in _MINOR else 1
            bars = []
            for stamp, row in frame.iterrows():
                close = _num(row["Close"])
                if close is None:
                    continue
                when = _seconds(stamp.date() if interval.endswith(("d", "wk", "mo")) else
                                stamp.to_pydatetime())
                bars.append({
                    "time": when, "close": close / scale,
                    "open": (_num(row["Open"]) or close) / scale,
                    "high": (_num(row["High"]) or close) / scale,
                    "low": (_num(row["Low"]) or close) / scale,
                    "volume": _num(row.get("Volume")) or 0})
            return {"symbol": symbol, "name": meta.get("longName") or meta.get("shortName") or symbol,
                    "currency": _MINOR.get(currency, currency), "bars": bars, "meta": meta, "scale": scale}
        return self._call(symbol, load)

    def quote(self, symbol: str) -> dict[str, Any]:
        data = self.history(symbol, "5d", "1d")
        meta, bars, scale = data["meta"], data["bars"], data["scale"]

        def of(key: str) -> float | None:
            value = _num(meta.get(key))
            return value / scale if value is not None else None

        return {
            "symbol": symbol, "name": data["name"], "currency": data["currency"],
            "price": of("regularMarketPrice") or bars[-1]["close"],
            "previous": bars[-2]["close"] if len(bars) > 1 else of("chartPreviousClose"),
            "time": _seconds(meta.get("regularMarketTime")) or bars[-1]["time"],
            "high": bars[-1]["high"], "low": bars[-1]["low"], "volume": bars[-1]["volume"],
            "year_high": of("fiftyTwoWeekHigh"), "year_low": of("fiftyTwoWeekLow"),
            "exchange": meta.get("fullExchangeName") or meta.get("exchangeName") or "",
        }

    def _info(self, symbol: str) -> dict[str, Any]:
        info = self._call(symbol, lambda: self.yf.Ticker(symbol).info) or {}
        if not (info.get("shortName") or info.get("longName")):
            raise MarketError("not_found", f"Yahoo Finance has no profile for {symbol}.")
        return info

    def profile(self, symbol: str) -> dict[str, Any]:
        i = self._info(symbol)
        scale = 100 if i.get("currency") in _MINOR else 1

        def price(key: str) -> float | None:
            value = _num(i.get(key))
            return value / scale if value is not None else None

        return {
            "symbol": symbol, "name": i.get("longName") or i.get("shortName"),
            "type": i.get("quoteType"), "sector": i.get("sector"), "industry": i.get("industry"),
            "country": i.get("country"), "employees": i.get("fullTimeEmployees"),
            "website": i.get("website"), "summary": i.get("longBusinessSummary"),
            "currency": _MINOR.get(i.get("currency", ""), i.get("currency")),
            "financial_currency": i.get("financialCurrency"),
            "facts": {
                "market_cap": _num(i.get("marketCap")), "enterprise_value": _num(i.get("enterpriseValue")),
                "pe": _num(i.get("trailingPE")), "forward_pe": _num(i.get("forwardPE")),
                "price_to_sales": _num(i.get("priceToSalesTrailing12Months")),
                "price_to_book": _num(i.get("priceToBook")), "eps": price("trailingEps"),
                "beta": _num(i.get("beta")), "profit_margin": _num(i.get("profitMargins")),
                "operating_margin": _num(i.get("operatingMargins")),
                "return_on_equity": _num(i.get("returnOnEquity")),
                "revenue_growth": _num(i.get("revenueGrowth")), "revenue": _num(i.get("totalRevenue")),
                "free_cash_flow": _num(i.get("freeCashflow")), "cash": _num(i.get("totalCash")),
                "debt": _num(i.get("totalDebt")),
                "dividend_rate": price("dividendRate"), "expense_ratio": _num(i.get("netExpenseRatio")),
                "year_high": price("fiftyTwoWeekHigh"), "year_low": price("fiftyTwoWeekLow"),
                "average_volume": _num(i.get("averageVolume")),
            },
        }

    def financials(self, symbol: str, statement: str, quarterly: bool) -> dict[str, Any]:
        def load() -> dict[str, Any]:
            ticker = self.yf.Ticker(symbol)
            reader = {"income": ticker.get_income_stmt, "balance": ticker.get_balance_sheet,
                      "cash": ticker.get_cash_flow}[statement]
            frame = reader(pretty=True, freq="quarterly" if quarterly else "yearly")
            if frame is None or frame.empty:
                raise MarketError("not_found", f"No financial statements for {symbol}.")
            frame = frame[::-1]  # Yahoo lists the footnotes first and revenue or total assets last
            return {"periods": [str(c)[:10] for c in frame.columns],
                    "rows": [{"name": str(name), "values": [_num(v) for v in row]}
                             for name, row in zip(frame.index, frame.values)
                             if any(_num(v) is not None for v in row)]}
        return self._call(symbol, load)

    def news(self, symbol: str) -> list[dict[str, Any]]:
        def load() -> list[dict[str, Any]]:
            try:
                return self.yf.Ticker(symbol).get_news(count=20)
            except Exception as error:  # the headlines page fails apart from the rest; search has some too
                log.info("Yahoo headlines for %s failed, using search: %s", symbol, error)
                return self.yf.Search(symbol, max_results=1, news_count=20).news

        out = []
        for item in self._call(symbol, load) or []:
            c = item.get("content") or item
            link = (c.get("clickThroughUrl") or c.get("canonicalUrl") or {}).get("url") or c.get("link")
            if c.get("title") and str(link or "").startswith("https://"):
                out.append({"title": c["title"], "summary": c.get("summary") or "",
                            "publisher": (c.get("provider") or {}).get("displayName")
                            or c.get("publisher") or "",
                            "url": link, "time": _seconds(c.get("pubDate") or c.get("providerPublishTime"))})
        return sorted(out, key=lambda n: -(n["time"] or 0))

    def analysts(self, symbol: str) -> dict[str, Any]:
        def load() -> dict[str, Any]:
            ticker = self.yf.Ticker(symbol)
            targets = ticker.get_analyst_price_targets() or {}
            table = ticker.get_recommendations_summary()
            trend = [] if table is None or table.empty else [
                {"period": str(r.get("period")), **{k: int(_num(r.get(source)) or 0) for k, source in (
                    ("strong_buy", "strongBuy"), ("buy", "buy"), ("hold", "hold"), ("sell", "sell"),
                    ("strong_sell", "strongSell"))}} for r in table.to_dict("records")]
            if not targets and not trend:
                raise MarketError("not_found", f"No analyst views for {symbol}.")
            return {"targets": {k: _num(targets.get(k)) for k in ("current", "low", "mean", "median", "high")},
                    "trend": trend}
        return self._call(symbol, load)

    def options(self, symbol: str, expiry: str | None) -> dict[str, Any]:
        def load() -> dict[str, Any]:
            ticker = self.yf.Ticker(symbol)
            expiries = list(ticker.options or [])
            if not expiries:
                # the library reports a refused request the same way as an empty list
                raise MarketError("not_found", f"Yahoo Finance sent no options for {symbol}. It may have none,"
                                  " or Yahoo may be limiting requests.")
            chosen = expiry if expiry in expiries else expiries[0]
            chain = ticker.option_chain(chosen)

            def side(frame: Any) -> list[dict[str, Any]]:
                return [{"strike": _num(r["strike"]), "last": _num(r.get("lastPrice")),
                         "bid": _num(r.get("bid")), "ask": _num(r.get("ask")),
                         "volume": _num(r.get("volume")), "open_interest": _num(r.get("openInterest")),
                         "iv": _num(r.get("impliedVolatility"))} for r in frame.to_dict("records")]
            return {"expiries": expiries, "expiry": chosen, "calls": side(chain.calls),
                    "puts": side(chain.puts),
                    "underlying": _num((chain.underlying or {}).get("regularMarketPrice"))}
        return self._call(symbol, load)

    def dividends(self, symbol: str) -> dict[str, Any]:
        def load() -> dict[str, Any]:
            ticker = self.yf.Ticker(symbol)
            series = ticker.get_dividends(period="max")
            currency = (ticker.history_metadata or {}).get("currency") or ""
            scale = 100 if currency in _MINOR else 1
            return {"currency": _MINOR.get(currency, currency), "payments": [
                {"date": str(day)[:10], "amount": float(amount) / scale} for day, amount in series.items()]}
        return self._call(symbol, load)

    def holders(self, symbol: str) -> dict[str, Any]:
        def load() -> dict[str, Any]:
            ticker = self.yf.Ticker(symbol)
            table = ticker.get_institutional_holders()
            if table is None or table.empty:
                raise MarketError("not_found", f"No holder list for {symbol}.")
            rows = [{"name": r.get("Holder"), "shares": _num(r.get("Shares")), "value": _num(r.get("Value")),
                     "percent": _num(r.get("pctHeld")), "date": str(r.get("Date Reported"))[:10]}
                    for r in table.to_dict("records")]
            return {"rows": rows}
        return self._call(symbol, load)

    def movers(self, kind: str) -> list[dict[str, Any]]:
        screen = {"gainers": "day_gainers", "losers": "day_losers", "active": "most_actives"}[kind]
        found = self._call("movers", lambda: self.yf.screen(screen, count=25)) or {}
        return [{"symbol": q.get("symbol"), "name": q.get("shortName") or q.get("longName") or "",
                 "price": _num(q.get("regularMarketPrice")), "currency": q.get("currency"),
                 "change_pct": _num(q.get("regularMarketChangePercent")),
                 "volume": _num(q.get("regularMarketVolume")), "market_cap": _num(q.get("marketCap"))}
                for q in found.get("quotes", [])]

    def search(self, query: str) -> list[dict[str, Any]]:
        found = self._call(query, lambda: self.yf.Search(query, max_results=10, news_count=0).quotes)
        return [{"symbol": q["symbol"], "name": q.get("longname") or q.get("shortname") or "",
                 "type": q.get("typeDisp") or q.get("quoteType") or "", "exchange": q.get("exchDisp") or ""}
                for q in found or [] if q.get("symbol")]
