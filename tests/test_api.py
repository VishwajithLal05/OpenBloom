import pytest


@pytest.fixture
def book(client):
    assert client.post("/api/setup", json={"currency": "EUR"}).status_code == 200
    rows = client.get("/api/accounts").json()["accounts"]
    return client, {r["path"]: r["id"] for r in rows}


def test_other_sites_are_refused(client):
    assert client.get("/api/status", headers={"Host": "evil.example"}).status_code == 403
    assert client.get("/api/status", headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
    assert client.post("/api/demo", json={"on": True}, headers={"Origin": "https://evil.example"}).status_code == 403
    assert client.post("/api/demo", json={"on": True}, headers={"X-OpenBloom": ""}).status_code == 403
    r = client.get("/api/status")
    assert r.status_code == 200 and "default-src 'none'" in r.headers["content-security-policy"]


def test_market_is_off_at_first(client):
    assert client.get("/api/status").json()["market"]["source"] == "off"
    r = client.get("/api/market/quotes?symbols=AAPL")
    assert r.status_code == 409 and r.json()["kind"] == "off"


def test_quick_entry_and_errors(book):
    client, ids = book
    entry = {"kind": "spend", "amount": "12.30", "account_id": ids["Assets › Checking"],
             "other_id": ids["Expenses › Groceries"], "date": "2026-05-01", "description": "Shop"}
    assert client.post("/api/quick", json=entry).status_code == 200
    r = client.get(f"/api/accounts/{ids['Assets › Checking']}/register").json()
    assert r["balance"] == -12.3
    bad = client.post("/api/quick", json=entry | {"date": "soon"})
    assert bad.status_code == 422 and "date" in bad.json()["error"]
    missing = client.post("/api/quick", json={"kind": "spend"})
    assert missing.status_code == 422 and isinstance(missing.json()["error"], str)


def test_trades(book):
    client, ids = book
    buy = {"action": "buy", "symbol": "abc", "currency": "EUR", "shares": "3", "price": "10", "fee": "1",
           "cash_account_id": ids["Assets › Checking"], "date": "2026-05-01"}
    assert client.post("/api/trades", json=buy).status_code == 200
    h = client.get("/api/holdings").json()["rows"][0]
    assert (h["symbol"], h["shares"], h["cost"]) == ("ABC", 3, 30)
    r = client.post("/api/trades", json=buy | {"action": "sell", "shares": "4"})
    assert r.status_code == 422 and "fewer" in r.json()["error"]
    assert client.post("/api/trades", json=buy | {"currency": "USD"}).status_code == 422


def test_import_round_trip(book):
    client, ids = book
    files = {"file": ("s.csv", b"Date,Description,Amount\n2026-05-01,Shop,-9\n", "text/csv")}
    account = ids["Assets › Checking"]
    seen = client.post("/api/import/preview", files=files, data={"account_id": account}).json()
    done = client.post("/api/import/commit", json={"account_id": account, "rows": seen["rows"]})
    assert done.json() == {"added": 1, "skipped": 0}
    assert len(client.get("/api/backups").json()["files"]) == 1


def test_pdf_import(book):
    from .test_pdf import CARD, draw

    client, ids = book
    account = client.post("/api/accounts", json={"name": "My card", "type": "credit",
                                                 "parent_id": ids["Liabilities"]}).json()["id"]
    files = {"file": ("statement.pdf", draw(CARD, password="secret"), "application/pdf")}  # noqa: S106
    assert client.post("/api/import/preview", files=files, data={"account_id": account}).json()["locked"]
    seen = client.post("/api/import/preview", files=files, data={"account_id": account, "password": "secret"}).json()
    assert [r["amount"] for r in seen["rows"]] == ["500.00", "-31.20", "-1031.20"]
    done = client.post("/api/import/commit", json={"account_id": account, "rows": seen["rows"]})
    assert done.json() == {"added": 3, "skipped": 0}
    assert client.get(f"/api/accounts/{account}/register").json()["balance"] == 562.4  # owed


def test_backup_and_restore(book):
    client, ids = book
    name = client.post("/api/backups").json()["name"]
    client.delete(f"/api/accounts/{ids['Expenses › Travel']}")
    assert client.post("/api/backups/restore", json={"name": name}).status_code == 200
    assert "Expenses › Travel" in {a["path"] for a in client.get("/api/accounts").json()["accounts"]}
    assert client.post("/api/backups/restore", json={"name": "../openbloom.db"}).status_code == 400
    r = client.post("/api/backups/upload", files={"file": ("x.db", b"not a database, just text" * 100)})
    assert r.status_code == 422 and "not an OpenBloom backup" in r.json()["error"]


def test_demo_never_touches_the_real_book(book):
    client, _ = book
    before = client.get("/api/export/book.json").json()
    client.post("/api/demo", json={"on": True})
    o = client.get("/api/overview").json()
    assert o["net_worth"]["net"] > 0 and o["insights"] and o["recurring"] and not o["unpriced"]
    assert client.get("/api/status").json()["market"]["simulated"]
    client.post("/api/demo", json={"on": False})
    assert client.get("/api/export/book.json").json() == before


def test_alerts_fire_once(client):
    client.post("/api/demo", json={"on": True})
    client.post("/api/market/alerts", json={"symbol": "LUMA", "direction": "above", "level": .01})
    first = client.get("/api/market/alerts").json()
    assert len(first["fired"]) == 1 and first["rows"][0]["trigger_price"] > 0
    assert client.get("/api/market/alerts").json()["fired"] == []


def test_quit_is_offered_only_when_a_browser_shows_the_app(client):
    assert client.get("/api/status").json()["can_quit"] is False
    assert client.post("/api/quit").status_code == 409
    stopped = []
    client.app.state.quit = lambda: stopped.append(True)
    assert client.get("/api/status").json()["can_quit"] is True
    assert client.post("/api/quit").status_code == 200 and stopped
