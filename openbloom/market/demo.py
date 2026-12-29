"""An invented market for trying OpenBloom without the internet.

Every company here is fictional and every figure comes from a seeded random walk, so nothing can be
mistaken for a real quote. The interface marks this data as simulated wherever it appears.
"""

from __future__ import annotations

import math
import random
import time
from datetime import UTC, date, datetime, timedelta
from functools import lru_cache
from typing import Any

from .base import MarketError, Provider

EPOCH = date(2016, 1, 4)

# symbol: name, sector, start price, yearly drift, yearly volatility, tie to the market, shares (millions)
COMPANIES: dict[str, tuple[str, str, float, float, float, float, float]] = {
    "FERN": ("Fernwood Foods", "Consumer staples", 42, .08, .17, .6, 820),
    "LUMA": ("Lumagrid Systems", "Technology", 28, .22, .34, 1.3, 2400),
    "HALO": ("Halcyon Robotics", "Industrials", 61, .13, .28, 1.1, 640),
    "TIDE": ("Tidewater Bank", "Financials", 55, .07, .22, 1.0, 1900),
    "MOSS": ("Mossgate Health", "Health care", 88, .10, .20, .7, 730),
    "QILL": ("Quill & Harbor", "Consumer discretionary", 35, .05, .30, 1.2, 410),
    "NOVA": ("Novapoint Energy", "Energy", 47, .04, .29, .9, 1150),
    "CIRR": ("Cirrus Cloudworks", "Technology", 19, .26, .40, 1.5, 1800),
    "OAKS": ("Oakstead Property", "Real estate", 73, .03, .19, .8, 520),
    "WREN": ("Wrenfield Utilities", "Utilities", 51, .05, .13, .4, 690),
    "PYLN": ("Pylon Telecom", "Communication", 33, .02, .18, .7, 2100),
    "BASL": ("Basalt Materials", "Materials", 64, .06, .25, 1.1, 380),
}
OTHERS: dict[str, tuple[str, str, float, float, float, float]] = {
    "DWX": ("Demo World Index", "Global", 2400, .08, .15, 1.0),
    "DNX": ("Demo North Index", "Americas", 4100, .09, .16, 1.05),
    "DTX": ("Demo Tech Index", "Americas", 6900, .14, .23, 1.35),
    "DSX": ("Demo South Index", "Americas", 98000, .05, .22, .9),
    "DEX": ("Demo Europe Index", "Europe", 5200, .05, .16, .9),
    "DIX": ("Demo Isles Index", "Europe", 7300, .03, .14, .8),
    "DPX": ("Demo Pacific Index", "Asia-Pacific", 27000, .06, .19, .8),
    "DHX": ("Demo Harbour Index", "Asia-Pacific", 21000, .02, .24, .9),
    "GOLDX": ("Demo gold", "Metals", 1280, .07, .14, .0), "COPRX": ("Demo copper", "Metals", 2.9, .05, .22, .4),
    "OILX": ("Demo crude oil", "Energy", 52, .03, .33, .3), "GASX": ("Demo natural gas", "Energy", 2.8, .01, .5, .1),
    "WHTX": ("Demo wheat", "Agriculture", 470, .02, .28, .0),
    "COINX": ("Demo coin", "Crypto", 900, .45, .65, .9),
}
YIELDS = {"D3MY": ("3 months", 4.1), "D2YY": ("2 years", 3.8), "D5YY": ("5 years", 3.9),
          "D10YY": ("10 years", 4.2), "D30YY": ("30 years", 4.5)}
FX = {"USD": 1.0, "EUR": 1.10, "GBP": 1.28, "JPY": .0068, "CHF": 1.13, "CAD": .73, "AUD": .66, "INR": .0119,
      "CNY": .139}


@lru_cache(maxsize=4)
def _market(today: date) -> list[tuple[date, float]]:
    rng = random.Random("market")
    out, day = [], EPOCH
    while day <= today:
        if day.weekday() < 5:
            out.append((day, rng.gauss(0, .15 / math.sqrt(252))))
        day += timedelta(days=1)
    return out


@lru_cache(maxsize=128)
def _walk(symbol: str, today: date) -> tuple[dict[str, Any], ...]:
    if symbol in COMPANIES:
        _, _, start, drift, vol, tie, _ = COMPANIES[symbol]
    elif symbol in OTHERS:
        _, _, start, drift, vol, tie = OTHERS[symbol]
    elif symbol in YIELDS:
        start, drift, vol, tie = YIELDS[symbol][1], 0, .10, 0
    elif len(symbol) == 8 and symbol.endswith("=X") and symbol[:3] in FX and symbol[3:6] in FX:
        # Both directions come from one walk per currency, so EUR/USD is always 1 / (USD/EUR).
        if symbol[3:6] == "USD":
            start, drift, vol, tie = FX[symbol[:3]], 0, .06, 0
        else:
            a = _walk(f"{symbol[:3]}USD=X", today) if symbol[:3] != "USD" else None
            b = _walk(f"{symbol[3:6]}USD=X", today)
            return tuple({"day": y["day"], "volume": 0, **{
                k: (a[i][k] if a else 1.0) / y[k] for k in ("open", "high", "low", "close")}}
                for i, y in enumerate(b))
    else:
        raise MarketError("not_found", f"The demo market has no {symbol}. Try FERN, LUMA or TIDE.")
    rng = random.Random(symbol)
    own = math.sqrt(max(vol**2 - (tie * .15) ** 2, .0004)) / math.sqrt(252)
    price, bars = start, []
    for day, shock in _market(today):
        opened = price * math.exp(rng.gauss(0, own / 4))
        price *= math.exp(drift / 252 - vol**2 / 504 + tie * shock + rng.gauss(0, own))
        if vol <= .10 and tie == 0:
            price += (start - price) * .004  # rates and currencies drift back towards their start
        spread = abs(rng.gauss(0, own / 2))
        bars.append({"day": day, "open": opened, "close": price,
                     "high": max(opened, price) * (1 + spread), "low": min(opened, price) * (1 - spread),
                     "volume": int(4e6 * rng.lognormvariate(0, .35)) if symbol in COMPANIES else 0})
    return tuple(bars)


def _stamp(day: date) -> int:
    return int(datetime(day.year, day.month, day.day, tzinfo=UTC).timestamp())


class Demo(Provider):
    name = "demo"
    label = "Demo market"
    simulated = True
    defaults = ["LUMA", "FERN", "TIDE", "MOSS", "COINX"]
    boards = {
        "indices": [(s, o[0], o[1]) for s, o in OTHERS.items() if s.startswith("D")],
        "sectors": [(s, c[1], "Demo sectors") for s, c in COMPANIES.items() if s != "CIRR"],
        "commodities": [(s, o[0], o[1]) for s, o in OTHERS.items()
                        if o[1] in ("Metals", "Energy", "Agriculture")],
        "crypto": [("COINX", "Demo coin", "Crypto")],
        "rates": [(s, y[0], "Demo government yields") for s, y in YIELDS.items()],
    }

    def _name(self, symbol: str) -> str:
        for table in (COMPANIES, OTHERS, YIELDS):
            if symbol in table:
                return table[symbol][0]
        return f"{symbol[:3]}/{symbol[3:6]}"

    def history(self, symbol: str, period: str, interval: str) -> dict[str, Any]:
        days = _walk(symbol, date.today())
        count = {"1d": 1, "5d": 5, "1mo": 22, "3mo": 64, "6mo": 127, "1y": 253, "2y": 505, "5y": 1262,
                 "10y": 2600}[period]
        chosen = days[-count:]
        if interval.endswith("m"):
            bars, steps = [], 390 // int(interval[:-1])
            for d in chosen:
                rng = random.Random(f"{symbol}{d['day']}")
                path = [0.0]
                for _ in range(steps):
                    path.append(path[-1] + rng.gauss(0, 1))
                size = (d["high"] - d["low"]) / 9
                level = [d["open"] + (d["close"] - d["open"]) * i / steps
                         + (p - path[-1] * i / steps) * size / math.sqrt(steps) * 3
                         for i, p in enumerate(path)]
                for i in range(steps):
                    a, b = level[i], level[i + 1]
                    bars.append({"time": _stamp(d["day"]) + 52200 + i * int(interval[:-1]) * 60,
                                 "open": a, "close": b, "high": max(a, b) * 1.0003,
                                 "low": min(a, b) * .9997, "volume": d["volume"] / steps})
        else:
            step = {"1d": 1, "1wk": 5, "1mo": 21}[interval]
            bars = []
            for i in range(0, len(chosen), step):
                group = chosen[i:i + step]
                bars.append({"time": _stamp(group[0]["day"]), "open": group[0]["open"],
                             "close": group[-1]["close"], "high": max(g["high"] for g in group),
                             "low": min(g["low"] for g in group), "volume": sum(g["volume"] for g in group)})
        return {"symbol": symbol, "name": self._name(symbol),
                "currency": symbol[3:6] if symbol.endswith("=X") else "" if symbol in YIELDS else "USD",
                "bars": bars}

    def quote(self, symbol: str) -> dict[str, Any]:
        days = _walk(symbol, date.today())
        last, year = days[-1], days[-252:]
        return {"symbol": symbol, "name": self._name(symbol),
                "currency": symbol[3:6] if symbol.endswith("=X") else "" if symbol in YIELDS else "USD",
                "price": last["close"], "previous": days[-2]["close"],
                "time": min(_stamp(last["day"]) + 75600, int(time.time())),
                "high": last["high"], "low": last["low"], "volume": last["volume"],
                "year_high": max(d["high"] for d in year), "year_low": min(d["low"] for d in year),
                "exchange": "Simulated"}

    def _company(self, symbol: str) -> tuple:
        if symbol not in COMPANIES:
            raise MarketError("not_found", f"{symbol} is not a company in the demo market. Try LUMA.")
        return COMPANIES[symbol]

    def _books(self, symbol: str, back: float = 0) -> dict[str, float]:
        """A consistent set of accounts, `back` years ago."""
        _, _, start, drift, _vol, _, shares = self._company(symbol)
        rng = random.Random(f"books{symbol}")
        margin = .08 + rng.random() * .18
        revenue = start * shares * 1e6 * (.35 + rng.random() * .5) * (1 + drift) ** (9 - back)
        gross, income = revenue * min(margin * 2.6, .8), revenue * margin
        assets = revenue * (1.1 + rng.random())
        debt = assets * (.12 + rng.random() * .25)
        cash = assets * (.05 + rng.random() * .1)
        equity = assets * .45
        return {"revenue": revenue, "gross": gross, "operating": income * 1.3, "tax": income * .3,
                "income": income, "eps": income / (shares * 1e6), "assets": assets, "debt": debt,
                "cash": cash, "equity": equity, "liabilities": assets - equity,
                "ocf": income * 1.25, "capex": -income * .4, "fcf": income * .85}

    def profile(self, symbol: str) -> dict[str, Any]:
        name, sector, _, drift, vol, tie, shares = self._company(symbol)
        q, b = self.quote(symbol), self._books(symbol)
        cap = q["price"] * shares * 1e6
        return {
            "symbol": symbol, "name": name, "type": "EQUITY", "sector": sector, "industry": sector,
            "country": "Nowhere", "employees": int(shares * 21), "website": None, "currency": "USD",
            "financial_currency": "USD",
            "summary": f"{name} is an invented company that exists only in OpenBloom’s demo market. "
                       "Its prices and accounts are generated by a formula.",
            "facts": {
                "market_cap": cap, "enterprise_value": cap + b["debt"] - b["cash"],
                "pe": q["price"] / b["eps"], "forward_pe": q["price"] / (b["eps"] * (1 + drift)),
                "price_to_sales": cap / b["revenue"], "price_to_book": cap / b["equity"], "eps": b["eps"],
                "beta": tie, "profit_margin": b["income"] / b["revenue"],
                "operating_margin": b["operating"] / b["revenue"],
                "return_on_equity": b["income"] / b["equity"], "revenue_growth": drift,
                "revenue": b["revenue"], "free_cash_flow": b["fcf"], "cash": b["cash"], "debt": b["debt"],
                "dividend_rate": round(b["eps"] * .35, 2) if vol < .25 else None, "expense_ratio": None,
                "year_high": q["year_high"], "year_low": q["year_low"], "average_volume": 4.2e6}}

    def financials(self, symbol: str, statement: str, quarterly: bool) -> dict[str, Any]:
        this = date.today().year - 1
        if quarterly:
            periods = [(f"{this}-{m}", i / 4, .25) for i, m in enumerate(("12-31", "09-30", "06-30", "03-31"))]
        else:
            periods = [(f"{this - i}-12-31", float(i), 1.0) for i in range(4)]
        lines = {
            "income": [("Total Revenue", "revenue"), ("Gross Profit", "gross"),
                       ("Operating Income", "operating"), ("Tax Provision", "tax"), ("Net Income", "income"),
                       ("Diluted EPS", "eps")],
            "balance": [("Total Assets", "assets"), ("Cash And Cash Equivalents", "cash"),
                        ("Total Debt", "debt"), ("Total Liabilities", "liabilities"),
                        ("Stockholders Equity", "equity")],
            "cash": [("Operating Cash Flow", "ocf"), ("Capital Expenditure", "capex"), ("Free Cash Flow", "fcf")],
        }[statement]
        books = [(self._books(symbol, back), 1 if statement == "balance" else part) for _, back, part in periods]
        return {"periods": [p[0] for p in periods],
                "rows": [{"name": n, "values": [b[k] * part for b, part in books]} for n, k in lines]}

    def news(self, symbol: str) -> list[dict[str, Any]]:
        name = self._name(symbol)
        now = int(time.time())
        stories = [("reports quarterly results", "Revenue rose from a year earlier."),
                   ("opens a second workshop", "The site will take on staff through the summer."),
                   ("names a new finance chief", "The appointment takes effect next month."),
                   ("keeps its outlook unchanged", "Managers pointed to steady orders.")]
        return [{"title": f"{name} {title}", "summary": f"{text} This is an invented story for the demo.",
                 "publisher": "Demo wire", "url": None, "time": now - 7200 - i * 40000}
                for i, (title, text) in enumerate(stories)]

    def analysts(self, symbol: str) -> dict[str, Any]:
        self._company(symbol)
        price, rng = self.quote(symbol)["price"], random.Random(f"views{symbol}")
        mean = price * (.95 + rng.random() * .25)
        views = {"strong_buy": rng.randint(2, 9), "buy": rng.randint(5, 15), "hold": rng.randint(3, 14),
                 "sell": rng.randint(0, 4), "strong_sell": rng.randint(0, 2)}
        return {"targets": {"current": price, "low": mean * .75, "mean": mean, "median": mean * 1.01,
                            "high": mean * 1.3},
                "trend": [{"period": p, **views} for p in ("0m", "-1m", "-2m", "-3m")]}

    def options(self, symbol: str, expiry: str | None) -> dict[str, Any]:
        company = self._company(symbol)
        price, vol = self.quote(symbol)["price"], company[4]
        friday = date.today() + timedelta(days=(4 - date.today().weekday()) % 7 + 7)
        expiries = [(friday + timedelta(weeks=w)).isoformat() for w in (0, 1, 2, 4, 8, 13, 26)]
        chosen = expiry if expiry in expiries else expiries[0]
        years = (date.fromisoformat(chosen) - date.today()).days / 365
        step = next(s for s in (.5, 1, 2.5, 5, 10, 25, 50, 100) if price / s < 60)
        middle = round(price / step) * step

        def cdf(x: float) -> float:
            return (1 + math.erf(x / math.sqrt(2))) / 2

        calls, puts = [], []
        for i in range(-10, 11):
            strike = middle + i * step
            if strike <= 0:
                continue
            iv = vol * (1 + .6 * (strike / price - 1) ** 2 - .15 * (strike / price - 1))
            spread = iv * math.sqrt(years)
            d1 = (math.log(price / strike) + spread**2 / 2) / spread
            call = price * cdf(d1) - strike * cdf(d1 - spread)
            for side, value in ((calls, call), (puts, call - price + strike)):
                value = max(value, .01)
                rng = random.Random(f"{symbol}{chosen}{strike}{len(side) if side is calls else -1}")
                side.append({"strike": strike, "last": value, "bid": value * .98, "ask": value * 1.02,
                             "volume": rng.randint(0, 900), "open_interest": rng.randint(50, 9000), "iv": iv})
        return {"expiries": expiries, "expiry": chosen, "calls": calls, "puts": puts, "underlying": price}

    def dividends(self, symbol: str) -> dict[str, Any]:
        rate = self.profile(symbol)["facts"]["dividend_rate"]
        year = date.today().year
        payments = [{"date": f"{y}-{m}-15", "amount": round(rate / 4 * 1.05 ** (y - year), 3)}
                    for y in range(year - 6, year + 1) for m in ("03", "06", "09", "12")
                    if f"{y}-{m}-15" <= date.today().isoformat()] if rate else []
        return {"currency": "USD", "payments": payments}

    def holders(self, symbol: str) -> dict[str, Any]:
        shares, price = self._company(symbol)[6] * 1e6, self.quote(symbol)["price"]
        names = ["Imaginary Index Trust", "Paper Moon Asset Management", "Placeholder Partners",
                 "Example Pension Fund", "Specimen Capital"]
        return {"rows": [{"name": n, "shares": shares * p, "value": shares * p * price, "percent": p,
                          "date": f"{date.today().year - 1}-12-31"}
                         for n, p in zip(names, (.081, .064, .037, .022, .014))]}

    def movers(self, kind: str) -> list[dict[str, Any]]:
        rows = []
        for symbol, company in COMPANIES.items():
            q = self.quote(symbol)
            rows.append({"symbol": symbol, "name": company[0], "price": q["price"], "currency": "USD",
                         "change_pct": (q["price"] / q["previous"] - 1) * 100, "volume": q["volume"],
                         "market_cap": q["price"] * company[6] * 1e6})
        if kind == "active":
            return sorted(rows, key=lambda r: -r["volume"])
        up = kind == "gainers"
        return sorted((r for r in rows if (r["change_pct"] > 0) == up), key=lambda r: r["change_pct"], reverse=up)

    def search(self, query: str) -> list[dict[str, Any]]:
        q = query.lower()
        return [{"symbol": s, "name": t[s][0], "type": kind, "exchange": "Simulated"}
                for t, kind in ((COMPANIES, "Company"), (OTHERS, "Index or commodity"))
                for s in t if q in s.lower() or q in t[s][0].lower()][:10]
