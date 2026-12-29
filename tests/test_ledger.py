from datetime import date

import pytest

from openbloom import db
from openbloom.ledger import exporters
from openbloom.ledger.money import LedgerError, exact, to_units
from openbloom.ledger.reports import Reports, shift_month

from .conftest import TODAY


def balance(ledger, *path):
    return ledger.register(ledger.find(*path))["balance"]


def test_units_are_exact():
    assert to_units("0.1", 100) + to_units("0.2", 100) == to_units("0.3", 100)
    assert to_units("1.005", 100) == 101
    assert exact(-5, 100) == "-0.05"
    assert exact(7, 1) == "7"
    for bad in ("abc", "nan", "inf", "1e40"):
        with pytest.raises(LedgerError):
            to_units(bad, 100)


def test_entries_must_balance(ledger):
    checking, food = ledger.find("Assets", "Checking"), ledger.find("Expenses", "Groceries")
    with pytest.raises(LedgerError, match="differ"):
        ledger.save_transaction({"date": "2026-01-01", "splits": [
            {"account_id": checking, "value": -10}, {"account_id": food, "value": 9.99}]})
    assert ledger.transactions() == []


def test_failed_edit_keeps_the_original(ledger, add):
    tid = add("2026-01-05", "Shop", 12.5, "Groceries")
    with pytest.raises(LedgerError):
        ledger.save_transaction({"date": "2026-01-05", "splits": [
            {"account_id": ledger.find("Assets", "Checking"), "value": 5}]}, tid)
    assert balance(ledger, "Expenses", "Groceries") == 12.5


def test_register_signs_and_running_balance(ledger, add):
    card = ("Liabilities", "Credit card")
    add("2026-01-05", "Shop", 30, "Groceries", card)
    add("2026-01-03", "Shop", 20, "Groceries", card)
    rows = ledger.register(ledger.find(*card))["rows"]
    assert [(r["date"], r["change"], r["balance"]) for r in rows] == [
        ("2026-01-05", 30, 50), ("2026-01-03", 20, 20)]


def test_headings_refuse_entries(ledger):
    with pytest.raises(LedgerError, match="heading"):
        ledger.save_transaction({"date": "2026-01-01", "splits": [
            {"account_id": ledger.find("Assets"), "value": 1},
            {"account_id": ledger.find("Assets", "Cash"), "value": -1}]})


def test_accounts_cannot_nest_in_themselves(ledger):
    outer = ledger.add_account("Outer", "asset")
    inner = ledger.add_account("Inner", "asset", outer)
    with pytest.raises(LedgerError, match="inside itself"):
        ledger.update_account(outer, {"parent_id": inner})


def test_used_account_is_not_deleted(ledger, add):
    add("2026-01-05", "Shop", 1, "Groceries")
    with pytest.raises(LedgerError, match="Hide it"):
        ledger.delete_account(ledger.find("Expenses", "Groceries"))


def test_reconcile_needs_a_match(ledger, add):
    tid = add("2026-01-05", "Shop", 40, "Groceries")
    checking = ledger.find("Assets", "Checking")
    ledger.set_cleared(tid, checking, "c")
    with pytest.raises(LedgerError, match="differ"):
        ledger.reconcile(checking, -39)
    assert ledger.reconcile(checking, -40) == 1


def test_foreign_currency_uses_the_rate_paid(ledger):
    euro = ledger.add_account("Euro account", "bank", ledger.find("Assets"), "EUR")
    ledger.save_transaction({"date": "2026-01-10", "splits": [
        {"account_id": euro, "value": 110, "quantity": 100},
        {"account_id": ledger.find("Assets", "Checking"), "value": -110}]})
    assert Reports(ledger, TODAY).net_worth("2026-06-01")["net"] == 0
    ledger.record_price(ledger.currency("EUR")["id"], "USD", "2026-05-01", 1.2, "test")
    assert Reports(ledger, TODAY).net_worth("2026-06-01")["net"] == 10


def test_yen_has_no_cents(ledger):
    yen = ledger.add_account("Yen", "cash", ledger.find("Assets"), "JPY")
    ledger.set_opening_balance(yen, 5000, "2026-01-01")
    assert balance(ledger, "Assets", "Yen") == 5000


def test_unpriced_holdings_are_reported_not_guessed(ledger):
    franc = ledger.add_account("Francs", "cash", ledger.find("Assets"), "CHF")
    ledger.set_opening_balance(franc, 50, "2026-01-01")
    reports = Reports(ledger, TODAY)
    assert reports.net_worth("2026-06-01")["net"] == 0
    assert reports.valuer.unpriced == {"CHF"}


def test_average_cost_and_gains(ledger):
    stock = ledger.add_account("Acme", "stock", ledger.find("Assets", "Investments"), "USD", "ACME")
    cash = ledger.find("Assets", "Checking")

    def trade(day, shares, price):
        ledger.save_transaction({"date": day, "splits": [
            {"account_id": stock, "value": shares * price, "quantity": shares},
            {"account_id": cash, "value": -shares * price}]})

    trade("2026-01-01", 10, 10)
    trade("2026-02-01", 10, 20)
    trade("2026-03-01", -5, 30)
    row = Reports(ledger, TODAY).holdings()["rows"][0]
    assert (row["shares"], row["cost"], row["realised"]) == (15, 225, 75)
    assert (row["price"], row["value"], row["gain"]) == (30, 450, 225)


def test_budget_carries_forward(ledger, add):
    food = ledger.find("Expenses", "Groceries")
    reports = Reports(ledger, TODAY)
    reports.set_budget(food, "2026-03", 300)
    reports.set_budget(food, "2026-05", 400)
    add("2026-06-03", "Shop", 120, "Groceries")

    def line(month):
        return next(r for r in reports.budget(month)["rows"] if r["account_id"] == food)
    assert [line(m)["planned"] for m in ("2026-02", "2026-04", "2026-06")] == [0, 300, 400]
    assert line("2026-06")["spent"] == 120
    reports.set_budget(food, "2026-04", 350, onwards=True)
    assert line("2026-06")["planned"] == 350


def test_statement_and_insights(ledger, add):
    for m in range(1, 6):
        add(f"2026-{m:02d}-01", "Pay", 3000, "Salary")
        add(f"2026-{m:02d}-02", "Rent", 1000, "Housing")
        add(f"2026-{m:02d}-09", "Cafe", 400 if m == 5 else 100, "Eating out")
    reports = Reports(ledger, TODAY)
    s = reports.statement("2026-01-01", "2026-05-31")
    assert s["totals"] == {"income": 15000, "expense": 5800, "saved": 9200}
    assert s["expense"][0]["name"] == "Housing"
    found = {i["kind"]: i for i in reports.insights()}
    assert found["savings_rate"]["percent"] == 61.3
    assert found["category_up"]["name"] == "Eating out" and found["category_up"]["percent"] == 300
    # Rent was last paid on 2 May, so by 10 June it is due and by 20 June it looks cancelled.
    assert "Rent" in {r["description"] for r in Reports(ledger, date(2026, 6, 10)).recurring()}
    assert "Rent" not in {r["description"] for r in reports.recurring()}


def test_shift_month():
    assert shift_month("2026-01", -1) == "2025-12"
    assert shift_month("2025-12", 14) == "2027-02"


def test_export_is_safe_for_spreadsheets(ledger, add):
    add("2026-01-05", "=HYPERLINK(1)", 1, "Groceries")
    text = exporters.to_csv(ledger)
    assert "'=HYPERLINK" in text and "Expenses:Groceries" in text


def test_newer_book_is_refused(ledger):
    ledger.conn.execute("PRAGMA user_version = 999")
    with pytest.raises(RuntimeError, match="newer version"):
        db.migrate(ledger.conn)
