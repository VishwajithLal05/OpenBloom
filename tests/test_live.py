"""Asks the real Yahoo Finance. Not run by default: pytest -m live"""

import pytest

from openbloom.market.service import Market

pytestmark = pytest.mark.live


@pytest.fixture(scope="module")
def market():
    m = Market()
    m.use("yahoo")
    return m


def test_quote_and_history(market):
    q = market.quote("AAPL")
    assert q["currency"] == "USD" and q["price"] > 0 and q["previous"] > 0
    h = market.history("AAPL", "1y")
    assert len(h["bars"]) > 200 and h["indicators"]["sma200"][0]
    assert market.trend("AAPL")["label"] in ("up", "down", "mixed")


def test_pence_become_pounds(market):
    q = market.quote("VOD.L")
    assert q["currency"] == "GBP" and q["price"] < 20


@pytest.mark.parametrize(("kind", "args"), [
    ("profile", ()), ("financials", ("income", False)), ("financials", ("balance", True)), ("news", ()),
    ("analysts", ()), ("options", (None,)), ("dividends", ()), ("holders", ())])
def test_company_data(market, kind, args):
    assert market.lookup(kind, "AAPL", *args)


@pytest.mark.parametrize("board", ["indices", "sectors", "commodities", "crypto", "rates"])
def test_boards(market, board):
    rows = market.board(board)["rows"]
    assert sum(r["price"] is not None for r in rows) >= len(rows) * .8


def test_lists(market):
    assert market.movers("gainers") and market.search("apple")
    assert market.currencies(["USD", "EUR", "INR"])["rates"][0][1] > 0
