from datetime import date

import pytest
from fastapi.testclient import TestClient

from openbloom import db
from openbloom.ledger.service import Ledger


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENBLOOM_HOME", str(tmp_path / "home"))
    return tmp_path / "home"


@pytest.fixture
def ledger():
    conn = db.connect(":memory:")
    db.migrate(conn)
    book = Ledger(conn)
    book.setup("USD")
    yield book
    conn.close()


@pytest.fixture
def client(home):
    from openbloom.server import create_app

    with TestClient(create_app(), base_url="http://127.0.0.1:8642", headers={"X-OpenBloom": "1"}) as c:
        yield c


@pytest.fixture
def add(ledger):
    """add("2026-01-05", "Shop", 12.5, "Groceries") records spending from Checking."""
    def _add(day, text, amount, category, account=("Assets", "Checking")):
        target = ledger.find("Expenses", category) or ledger.find("Income", category)
        sign = -1 if ledger.account(target)["type"] == "income" else 1
        return ledger.save_transaction({"date": day, "description": text, "splits": [
            {"account_id": target, "value": sign * amount},
            {"account_id": ledger.find(*account), "value": -sign * amount}]})
    return _add


TODAY = date(2026, 6, 20)
