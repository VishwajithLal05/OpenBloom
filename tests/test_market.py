import math

import pytest

from openbloom.market import analytics as a
from openbloom.market.base import MarketError
from openbloom.market.demo import COMPANIES
from openbloom.market.service import Market


@pytest.fixture
def market():
    m = Market()
    m.use("demo")
    return m


def test_averages():
    assert a.sma([1, 2, 3, 4], 2) == [None, 1.5, 2.5, 3.5]
    assert a.ema([2, 2, 2, 5], 3) == [None, None, 2, 3.5]


def test_rsi_limits_and_known_value():
    assert a.rsi(list(range(1, 30)))[-1] == 100
    assert a.rsi([5.0] * 30)[-1] == 50
    # The worked example from Wilder's method, as widely published.
    closes = [44.34, 44.09, 44.15, 43.61, 44.33, 44.83, 45.10, 45.42, 45.84, 46.08, 45.89, 46.03, 45.61, 46.28, 46.28]
    assert a.rsi(closes)[-1] == pytest.approx(70.5, abs=.1)


def test_macd_lines_up():
    values = [math.sin(i / 5) + i / 10 for i in range(80)]
    m = a.macd(values)
    assert all(len(v) == 80 for v in m.values())
    assert m["line"][24] is None and m["line"][25] is not None
    assert m["signal"][32] is None and m["signal"][33] is not None


def test_drawdown_and_correlation():
    assert a.drawdown([10, 20, 15, 18]) == {"now": pytest.approx(-.1), "worst": pytest.approx(-.25)}
    assert a.correlation([1, 2, 3], [2, 4, 6]) == pytest.approx(1)
    assert a.correlation([1, 1, 1], [2, 4, 6]) is None


def test_reading_labels():
    up = [100 * 1.001**i for i in range(300)]
    assert a.reading(up)["label"] == "up"
    assert a.reading(up[::-1])["label"] == "down"
    assert a.reading(up[:40])["label"] == "too_short"


def test_off_until_chosen():
    with pytest.raises(MarketError) as e:
        Market().quote("AAPL")
    assert e.value.kind == "off"


@pytest.mark.parametrize("bad", ["", "../etc", "A B", "x" * 40, "<b>"])
def test_symbols_are_checked(market, bad):
    with pytest.raises(MarketError):
        market.quote(bad)


def test_history_has_full_indicators(market):
    h = market.history("LUMA", "6mo")
    assert len(h["bars"]) == len(h["indicators"]["sma200"]) == 127
    assert h["indicators"]["sma200"][0] is not None
    assert all(b["low"] <= min(b["open"], b["close"]) <= max(b["open"], b["close"]) <= b["high"] for b in h["bars"])


@pytest.mark.parametrize("period", ["1d", "5d", "1mo", "3mo", "6mo", "1y", "2y", "5y", "10y"])
def test_every_period(market, period):
    times = [b["time"] for b in market.history("FERN", period)["bars"]]
    assert times == sorted(set(times)) and times


def test_currency_table_is_consistent(market):
    t = market.currencies(["USD", "EUR", "JPY"])
    assert t["rates"][0][1] * t["rates"][1][0] == pytest.approx(1)
    assert t["rates"][0][0] == 1


def test_compare(market):
    c = market.compare(["LUMA", "FERN"], "1y")
    assert c["correlation"][0][0] == pytest.approx(1)
    assert c["series"]["LUMA"][0] == 0


def test_demo_covers_every_company(market):
    for s in COMPANIES:
        for kind, args in (("profile", ()), ("news", ()), ("analysts", ()), ("options", (None,)),
                           ("dividends", ()), ("holders", ()), ("financials", ("income", True)),
                           ("financials", ("balance", False)), ("financials", ("cash", False))):
            assert market.lookup(kind, s, *args) is not None
    for board in market.provider.boards:
        assert all(r["price"] for r in market.board(board)["rows"])


def test_failed_lookup_is_not_remembered(market):
    calls = []

    def flaky(symbol):
        calls.append(symbol)
        raise MarketError("unavailable", "down")
    market.provider.quote = flaky
    for _ in range(2):
        with pytest.raises(MarketError):
            market.quote("LUMA")
    assert len(calls) == 2


@pytest.fixture
def yahoo():
    from openbloom.market.yahoo import Yahoo
    return Yahoo()


def test_yahoo_refusal_is_not_blamed_on_the_connection(yahoo):
    def refused():
        raise RuntimeError("HTTP Error 401: Unauthorized")
    with pytest.raises(MarketError) as caught:
        yahoo._call("AAPL", refused)
    assert caught.value.kind == "rate_limited"


def test_yahoo_headlines_fall_back_to_search(yahoo, monkeypatch):
    class Ticker:
        def __init__(self, symbol): ...
        def get_news(self, count):
            raise ConnectionError("no route")

    class Search:
        def __init__(self, symbol, **_):
            self.news = [{"title": "Old", "publisher": "P", "link": "https://a.example/1", "providerPublishTime": 1},
                         {"title": "New", "publisher": "P", "link": "https://a.example/2", "providerPublishTime": 2}]
    monkeypatch.setattr(yahoo.yf, "Ticker", Ticker)
    monkeypatch.setattr(yahoo.yf, "Search", Search)
    assert [n["title"] for n in yahoo.news("AAPL")] == ["New", "Old"]
