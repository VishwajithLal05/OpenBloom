"""An invented household, so people can look around before entering anything of their own."""

from __future__ import annotations

import random
import sqlite3
from datetime import date, timedelta

from . import db
from .ledger.reports import Reports, month_end, shift_month
from .ledger.service import Ledger
from .market.demo import Demo


def build(conn: sqlite3.Connection, today: date | None = None) -> None:
    today = today or date.today()
    rng = random.Random(7)
    ledger, market = Ledger(conn), Demo()
    ledger.setup("USD")
    checking = ledger.find("Assets", "Checking")
    savings = ledger.find("Assets", "Savings")
    cash = ledger.find("Assets", "Cash")
    card = ledger.find("Liabilities", "Credit card")
    loan = ledger.find("Liabilities", "Loans")
    invest = ledger.find("Assets", "Investments")

    def spend(day: date, name: str, amount: float, category: str, account: int = card) -> None:
        if day <= today:
            ledger.save_transaction({"date": day.isoformat(), "description": name, "splits": [
                {"account_id": ledger.find("Expenses", category), "value": round(amount, 2)},
                {"account_id": account, "value": -round(amount, 2)}]})

    def move(day: date, name: str, amount: float, source: int, target: int) -> None:
        if day <= today:
            ledger.save_transaction({"date": day.isoformat(), "description": name, "splits": [
                {"account_id": target, "value": round(amount, 2)},
                {"account_id": source, "value": -round(amount, 2)}]})

    with db.atomic(conn):
        month = shift_month(today.isoformat()[:7], -14)
        first = date.fromisoformat(f"{month}-01")
        for account, amount in ((checking, 3850), (savings, 9200), (cash, 120), (card, 640), (loan, 11800)):
            ledger.set_opening_balance(account, amount, first.isoformat())
        holdings = {s: ledger.add_account(market._name(s), "stock", invest, "USD", s)
                    for s in ("LUMA", "FERN", "MOSS", "TIDE")}
        conn.execute("UPDATE commodities SET name = (SELECT name FROM accounts a"
                     " WHERE a.commodity_id = commodities.id) WHERE kind = 'security'")
        prices = {s: {date.fromtimestamp(b["time"] + 43200): b["close"]
                      for b in market.history(s, "2y", "1d")["bars"]} for s in holdings}
        for s, account in holdings.items():
            commodity = ledger.account(account)["commodity_id"]
            for day, price in prices[s].items():
                ledger.record_price(commodity, "USD", day.isoformat(), price, "demo")

        while month <= today.isoformat()[:7]:
            start = date.fromisoformat(f"{month}-01")
            last = month_end(start.year, start.month)

            def on(day: int, start: date = start, last: date = last) -> date:
                return start.replace(day=min(day, last.day))

            for payday in (15, last.day):
                if on(payday) <= today:
                    move(on(payday), "Lakeside Studio payroll", 2640, ledger.find("Income", "Salary"), checking)
            spend(on(1), "Maple Court rent", 1450, "Housing", checking)
            spend(on(3), "City power and water", rng.uniform(88, 150), "Utilities", checking)
            spend(on(6), "Brightline mobile", 45, "Utilities", checking)
            spend(on(8), "Reel streaming", 15.99, "Subscriptions")
            spend(on(12), "Cloudbox storage", 2.99, "Subscriptions")
            spend(on(19), "Daily Ledger news", 12, "Subscriptions")
            spend(on(10), "Harbor insurance", 118, "Insurance", checking)
            spend(on(5), "Northside gym", 39, "Health")
            for _ in range(rng.randint(5, 7)):
                spend(on(rng.randint(1, 28)), rng.choice(["Greenfield Market", "Corner Pantry"]),
                      rng.uniform(38, 112), "Groceries")
            recent = month == shift_month(today.isoformat()[:7], -1)
            for _ in range(rng.randint(5, 8) + (6 if recent else 0)):
                spend(on(rng.randint(1, 28)), rng.choice(["Noodle Bar", "Café Lumen", "Taqueria Sol"]),
                      rng.uniform(11, 58), "Eating out")
            for _ in range(rng.randint(3, 5)):
                spend(on(rng.randint(1, 28)), rng.choice(["Metro card", "Fuel stop"]),
                      rng.uniform(12, 52), "Transport")
            for _ in range(rng.randint(1, 3)):
                spend(on(rng.randint(1, 28)), rng.choice(["Threadworks", "Home & Tool"]),
                      rng.uniform(22, 140), "Shopping")
            if rng.random() < .6:
                spend(on(rng.randint(5, 27)), rng.choice(["Orpheum tickets", "Pixel arcade"]),
                      rng.uniform(18, 75), "Entertainment")
            if start.month in (3, 8):
                spend(on(14), "Skyway flights", rng.uniform(280, 460), "Travel")
            spend(on(21), "Weekend market", rng.uniform(15, 40), "Groceries", cash)
            move(on(20), "Cash withdrawal", 40, checking, cash)
            move(on(16), "Transfer to savings", 450, checking, savings)
            if on(4) <= today:
                interest = round(-ledger.register(loan, 1)["balance"] * -.004, 2)
                ledger.save_transaction({"date": on(4).isoformat(), "description": "Study loan payment",
                                         "splits": [
                    {"account_id": loan, "value": round(310 - interest, 2)},
                    {"account_id": ledger.find("Expenses", "Fees and interest"), "value": interest},
                    {"account_id": checking, "value": -310}]})
            owed = ledger.register(card, 1)["balance"]
            if on(25) <= today and owed > 0:
                move(on(25), "Card payment", owed, checking, card)
            symbol = ["LUMA", "FERN", "MOSS", "TIDE"][start.month % 4]
            buy = on(17)
            while buy not in prices[symbol] and buy > start:
                buy -= timedelta(days=1)
            if buy <= today and buy in prices[symbol]:
                price = round(prices[symbol][buy], 2)
                shares = round(400 / price, 3)
                ledger.save_transaction({"date": buy.isoformat(), "description": f"Buy {symbol}", "splits": [
                    {"account_id": holdings[symbol], "value": round(shares * price, 2), "quantity": shares},
                    {"account_id": checking, "value": -round(shares * price, 2)}]})
            month = shift_month(month, 1)

        reports = Reports(ledger, today)
        for name, amount in {"Housing": 1450, "Groceries": 520, "Eating out": 260, "Transport": 140,
                             "Utilities": 120, "Health": 60, "Insurance": 118, "Shopping": 150,
                             "Entertainment": 60, "Subscriptions": 35}.items():
            reports.set_budget(ledger.find("Expenses", name), shift_month(today.isoformat()[:7], -14), amount)
        conn.execute("INSERT INTO goals (name, target, target_date, account_id) VALUES (?, ?, ?, ?)",
                     ("Six-month safety net", 2000000, (today + timedelta(days=300)).isoformat(), savings))
        for i, s in enumerate(market.defaults):
            conn.execute("INSERT INTO watchlist (symbol, position) VALUES (?, ?)", (s, i))
