"""Figures worked out from the ledger: net worth, spending, budgets, investments, insights."""

from __future__ import annotations

import calendar
import itertools
import sqlite3
from bisect import bisect_right
from collections import defaultdict
from datetime import date, timedelta
from statistics import mean, median
from typing import Any

from .money import currency_fraction, from_units, to_units
from .service import ASSETS, CREDIT_TYPES, LIABILITIES, Ledger, LedgerError


def month_end(year: int, month: int) -> date:
    return date(year, month, calendar.monthrange(year, month)[1])


def shift_month(month: str, by: int) -> str:
    year, number = map(int, month.split("-"))
    index = year * 12 + number - 1 + by
    return f"{index // 12:04d}-{index % 12 + 1:02d}"


def check_month(month: str) -> str:
    try:
        return date.fromisoformat(f"{month}-01").isoformat()[:7]
    except ValueError:
        raise LedgerError(f"“{month}” is not a month. Use the form 2026-01.") from None


class Valuer:
    """Converts any holding to the base currency with the latest price known on a given day."""

    def __init__(self, conn: sqlite3.Connection, base: str):
        self.base = base
        self.kinds = {r["id"]: r for r in conn.execute("SELECT * FROM commodities")}
        self.ids = {r["symbol"]: r["id"] for r in self.kinds.values() if r["kind"] == "currency"}
        self.series: dict[tuple[int, str], tuple[list[str], list[float]]] = {}
        grouped: dict[tuple[int, str], list[tuple[str, float]]] = defaultdict(list)
        for r in conn.execute("SELECT * FROM prices ORDER BY date"):
            grouped[r["commodity_id"], r["currency"]].append((r["date"], r["price"]))
        for key, points in grouped.items():
            self.series[key] = ([p[0] for p in points], [p[1] for p in points])
        self.unpriced: set[str] = set()

    def _lookup(self, commodity_id: int, currency: str, day: str) -> tuple[str, float] | None:
        series = self.series.get((commodity_id, currency))
        if not series:
            return None
        # Before the first known price, that first price is the closest estimate there is.
        i = max(bisect_right(series[0], day) - 1, 0)
        return series[0][i], series[1][i]

    def fx(self, currency: str, target: str, day: str) -> float | None:
        if currency == target:
            return 1.0
        options = []
        if currency in self.ids and (p := self._lookup(self.ids[currency], target, day)):
            options.append(p)
        if target in self.ids and (p := self._lookup(self.ids[target], currency, day)):
            options.append((p[0], 1 / p[1]))
        return max(options)[1] if options else None

    def price(self, commodity_id: int, day: str) -> tuple[str, float, str] | None:
        """Latest (date, price, currency) of a security, in its own currency if possible."""
        own = self.kinds[commodity_id]["currency"]
        if own and (p := self._lookup(commodity_id, own, day)):
            return p[0], p[1], own
        for (cid, currency) in self.series:
            if cid == commodity_id and (p := self._lookup(cid, currency, day)):
                return p[0], p[1], currency
        return None

    def value(self, commodity_id: int, units: int, day: str) -> float:
        if not units:
            return 0.0
        c = self.kinds[commodity_id]
        amount, currency = from_units(units, c["fraction"]), c["symbol"]
        if c["kind"] == "security":
            price = self.price(commodity_id, day)
            if not price:
                self.unpriced.add(c["symbol"])
                return 0.0
            amount, currency = amount * price[1], price[2]
        rate = self.fx(currency, self.base, day)
        if rate is None:
            self.unpriced.add(currency)
            return 0.0
        return amount * rate


class Reports:
    def __init__(self, ledger: Ledger, today: date | None = None):
        self.ledger = ledger
        self.conn = ledger.conn
        self.today = today or date.today()
        self.valuer = Valuer(self.conn, ledger.base)

    # Balances --------------------------------------------------------------------

    def _quantities(self, day: str) -> dict[int, int]:
        return {r[0]: r[1] for r in self.conn.execute(
            "SELECT s.account_id, sum(s.quantity) FROM splits s"
            " JOIN transactions t ON t.id = s.transaction_id WHERE t.date <= ?"
            " GROUP BY s.account_id", (day,))}

    def tree(self, day: str | None = None) -> list[dict[str, Any]]:
        """Every account in display order, with its own balance and the total including children."""
        day = day or self.today.isoformat()
        amounts = self._quantities(day)
        rows = self.conn.execute(
            "SELECT a.*, c.symbol AS commodity, c.kind AS commodity_kind, c.fraction,"
            " ifnull(c.currency, c.symbol) AS currency FROM accounts a"
            " JOIN commodities c ON c.id = a.commodity_id").fetchall()
        children: dict[int | None, list[sqlite3.Row]] = defaultdict(list)
        for r in rows:
            children[r["parent_id"]].append(r)
        order = {t: i for i, t in enumerate((*ASSETS, *LIABILITIES, "income", "expense", "equity"))}
        out: list[dict[str, Any]] = []

        def walk(row: sqlite3.Row, depth: int, path: str) -> float:
            sign = -1 if row["type"] in CREDIT_TYPES else 1
            units = amounts.get(row["id"], 0)
            own = self.valuer.value(row["commodity_id"], units, day)
            item = {
                "id": row["id"], "parent_id": row["parent_id"], "name": row["name"],
                "type": row["type"], "commodity": row["commodity"], "currency": row["currency"],
                "commodity_kind": row["commodity_kind"], "placeholder": bool(row["placeholder"]),
                "hidden": bool(row["hidden"]), "notes": row["notes"], "code": row["code"],
                "depth": depth, "path": path,
                "balance": sign * from_units(units, row["fraction"]),
            }
            out.append(item)
            total = own
            for child in sorted(children[row["id"]], key=lambda r: (r["code"], r["name"].lower())):
                total += walk(child, depth + 1, f"{path} › {child['name']}")
            item["total"] = round(sign * total, 2) + 0.0
            return total

        for top in sorted(children[None], key=lambda r: (order[r["type"]], r["name"].lower())):
            walk(top, 0, top["name"])
        return out

    def net_worth(self, day: str) -> dict[str, float]:
        assets = liabilities = 0.0
        amounts = self._quantities(day)
        for r in self.conn.execute("SELECT id, type, commodity_id FROM accounts"):
            value = self.valuer.value(r["commodity_id"], amounts.get(r["id"], 0), day)
            if r["type"] in ASSETS:
                assets += value
            elif r["type"] in LIABILITIES:
                liabilities -= value
        return {"assets": round(assets, 2), "liabilities": round(liabilities, 2),
                "net": round(assets - liabilities, 2)}

    def net_worth_history(self, months: int = 12) -> list[dict[str, Any]]:
        first = self.conn.execute("SELECT min(date) FROM transactions").fetchone()[0]
        if not first:
            return []
        this = self.today.isoformat()[:7]
        points = []
        for back in range(months, -1, -1):
            month = shift_month(this, -back)
            if month < first[:7]:
                continue
            day = min(month_end(*map(int, month.split("-"))), self.today).isoformat()
            points.append({"date": day, **self.net_worth(day)})
        return points

    # Flows -----------------------------------------------------------------------

    def flows(self, start: str, end: str) -> dict[int, dict[str, float]]:
        """Income and spending per account per month, in the base currency."""
        out: dict[int, dict[str, float]] = defaultdict(lambda: defaultdict(float))
        for r in self.conn.execute(
            "SELECT a.id, a.type, a.commodity_id, t.date, sum(s.quantity) AS units FROM splits s"
            " JOIN transactions t ON t.id = s.transaction_id JOIN accounts a ON a.id = s.account_id"
            " WHERE a.type IN ('income','expense') AND t.date BETWEEN ? AND ?"
            " GROUP BY a.id, t.date", (start, end)):
            sign = -1 if r["type"] == "income" else 1
            out[r["id"]][r["date"][:7]] += sign * self.valuer.value(
                r["commodity_id"], r["units"], r["date"])
        return out

    def statement(self, start: str, end: str) -> dict[str, Any]:
        """Income statement for a period, by month and category."""
        if start > end:
            raise LedgerError("The start date is after the end date.")
        flows = self.flows(start, end)
        months, month = [], start[:7]
        while month <= end[:7] and len(months) < 240:
            months.append(month)
            month = shift_month(month, 1)
        names = {a["id"]: a for a in self.tree()}
        groups: dict[str, list[dict[str, Any]]] = {"income": [], "expense": []}
        for account_id, by_month in flows.items():
            account = names[account_id]
            groups[account["type"]].append({
                "account_id": account_id, "name": account["name"],
                "path": account["path"].split(" › ", 1)[-1],
                "total": round(sum(by_month.values()), 2),
                "months": [round(by_month.get(m, 0), 2) for m in months]})
        for rows in groups.values():
            rows.sort(key=lambda r: -r["total"])

        def column(rows: list[dict], i: int) -> float:
            return round(sum(r["months"][i] for r in rows), 2)

        income = round(sum(r["total"] for r in groups["income"]), 2)
        spending = round(sum(r["total"] for r in groups["expense"]), 2)
        return {
            "start": start, "end": end, "months": months, "currency": self.ledger.base,
            "income": groups["income"], "expense": groups["expense"],
            "totals": {"income": income, "expense": spending, "saved": round(income - spending, 2)},
            "by_month": [{"month": m, "income": column(groups["income"], i),
                          "expense": column(groups["expense"], i)} for i, m in enumerate(months)],
        }

    # Budget ----------------------------------------------------------------------

    def set_budget(self, account_id: int, month: str, amount: Any, onwards: bool = False) -> None:
        account = self.ledger.account(account_id)
        if account["type"] != "expense":
            raise LedgerError("Budgets can only be set for spending categories.")
        month = check_month(month)
        units = to_units(amount, currency_fraction(self.ledger.base))
        if units < 0:
            raise LedgerError("A budget can’t be negative.")
        if onwards:
            self.conn.execute("DELETE FROM budgets WHERE account_id = ? AND month > ?",
                              (account_id, month))
        self.conn.execute(
            "INSERT INTO budgets (account_id, month, amount) VALUES (?, ?, ?)"
            " ON CONFLICT (account_id, month) DO UPDATE SET amount = excluded.amount",
            (account_id, month, units))

    def budget(self, month: str) -> dict[str, Any]:
        """Plan against actual for a month. A plan carries forward until it is changed."""
        month = check_month(month)
        scale = currency_fraction(self.ledger.base)
        planned = {r["account_id"]: from_units(r["amount"], scale) for r in self.conn.execute(
            "SELECT account_id, amount, max(month) FROM budgets WHERE month <= ?"
            " GROUP BY account_id", (month,))}
        start = f"{shift_month(month, -3)}-01"
        end = month_end(*map(int, month.split("-"))).isoformat()
        flows = self.flows(start, end)
        rows = []
        for a in self.tree():
            if a["type"] != "expense" or (a["placeholder"] and a["id"] not in planned):
                continue
            by_month = flows.get(a["id"], {})
            spent, plan = by_month.get(month, 0.0), planned.get(a["id"], 0.0)
            if a["hidden"] and not spent and not plan:
                continue
            rows.append({
                "account_id": a["id"], "name": a["name"], "path": a["path"].split(" › ", 1)[-1],
                "planned": plan, "spent": round(spent, 2),
                "average": round(sum(by_month.get(shift_month(month, -i), 0) for i in (1, 2, 3)) / 3, 2),
            })
        first, last = date.fromisoformat(f"{month}-01"), date.fromisoformat(end)
        elapsed = min(max((self.today - first).days + 1, 0) / last.day, 1.0)
        in_plan = [r for r in rows if r["planned"]]
        return {
            "month": month, "currency": self.ledger.base, "rows": rows, "elapsed": round(elapsed, 4),
            "planned": round(sum(r["planned"] for r in rows), 2),
            "spent": round(sum(r["spent"] for r in rows), 2),
            "spent_in_plan": round(sum(r["spent"] for r in in_plan), 2),
        }

    # Goals -----------------------------------------------------------------------

    def goals(self) -> list[dict[str, Any]]:
        scale = currency_fraction(self.ledger.base)
        by_id = {a["id"]: a for a in self.tree()}
        out = []
        for g in self.conn.execute("SELECT * FROM goals ORDER BY ifnull(target_date, '9999'), id"):
            account = by_id[g["account_id"]]
            target = from_units(g["target"], scale)
            left = max(target - account["total"], 0)
            months = None
            if g["target_date"]:
                days = (date.fromisoformat(g["target_date"]) - self.today).days
                months = max(days / 30.44, 0)
            out.append({
                "id": g["id"], "name": g["name"], "target": target, "target_date": g["target_date"],
                "account_id": g["account_id"], "account": account["name"], "saved": account["total"],
                "monthly_needed": round(left / max(months, 1), 2) if months is not None else None,
            })
        return out

    # Investments -----------------------------------------------------------------

    def holdings(self) -> dict[str, Any]:
        """Positions with average cost and gains, in the base currency."""
        today = self.today.isoformat()
        rows = []
        accounts = self.conn.execute(
            "SELECT a.id, a.name, a.commodity_id, c.symbol, c.name AS title, c.fraction, c.currency"
            " FROM accounts a JOIN commodities c ON c.id = a.commodity_id WHERE a.type = 'stock'"
        ).fetchall()
        for a in accounts:
            shares, cost, realised = 0, 0.0, 0.0
            for s in self.conn.execute(
                "SELECT s.value, s.quantity, t.date, c.symbol AS currency, c.fraction FROM splits s"
                " JOIN transactions t ON t.id = s.transaction_id"
                " JOIN commodities c ON c.id = t.currency_id"
                " WHERE s.account_id = ? AND s.quantity != 0 ORDER BY t.date, t.id", (a["id"],)):
                rate = self.valuer.fx(s["currency"], self.ledger.base, s["date"])
                if rate is None:
                    self.valuer.unpriced.add(s["currency"])
                    rate = 0.0
                value = s["value"] / s["fraction"] * rate
                if s["quantity"] > 0 or not shares:
                    cost += value
                else:
                    part = min(-s["quantity"] / shares, 1.0)
                    realised += -value - cost * part
                    cost -= cost * part
                shares += s["quantity"]
            price = self.valuer.price(a["commodity_id"], today)
            market = self.valuer.value(a["commodity_id"], shares, today)
            rows.append({
                "account_id": a["id"], "symbol": a["symbol"], "name": a["title"] or a["name"],
                "currency": a["currency"], "shares": from_units(shares, a["fraction"]),
                "cost": round(cost, 2), "value": round(market, 2) if price else None,
                "gain": round(market - cost, 2) if price else None,
                "gain_pct": round((market / cost - 1) * 100, 2) if price and cost > 0 else None,
                "realised": round(realised, 2),
                "price": price[1] if price else None, "price_date": price[0] if price else None,
            })
        rows = [r for r in rows if r["shares"] or r["realised"]]
        rows.sort(key=lambda r: -(r["value"] or 0))
        total = sum(r["value"] or 0 for r in rows)
        for r in rows:
            r["weight"] = round((r["value"] or 0) / total * 100, 2) if total else None
        return {"currency": self.ledger.base, "rows": rows, "value": round(total, 2),
                "cost": round(sum(r["cost"] for r in rows if r["value"] is not None), 2),
                "gain": round(sum(r["gain"] or 0 for r in rows), 2),
                "realised": round(sum(r["realised"] for r in rows), 2)}

    # Patterns --------------------------------------------------------------------

    def recurring(self) -> list[dict[str, Any]]:
        """Payments that repeat at a steady rhythm and size."""
        since = (self.today - timedelta(days=400)).isoformat()
        seen: dict[str, list[tuple[date, float]]] = defaultdict(list)
        names: dict[str, tuple[str, str]] = {}
        # The amount is what left the person's own accounts, so a loan payment counts in full.
        for r in self.conn.execute(
            "SELECT t.id, t.description, t.date, t.currency_id,"
            " sum(CASE WHEN a.type IN ('asset','bank','cash','credit') AND s.value < 0 THEN -s.value END) AS paid,"
            " (SELECT a2.name FROM splits s2 JOIN accounts a2 ON a2.id = s2.account_id"
            "  WHERE s2.transaction_id = t.id AND a2.type = 'expense' ORDER BY s2.value DESC LIMIT 1) AS category"
            " FROM transactions t JOIN splits s ON s.transaction_id = t.id JOIN accounts a ON a.id = s.account_id"
            " WHERE t.date >= ? AND t.date <= ? AND t.description != '' GROUP BY t.id ORDER BY t.date, t.id",
            (since, self.today.isoformat())):
            if not r["category"] or not r["paid"]:
                continue
            key = r["description"].strip().lower()
            names[key] = (r["description"].strip(), r["category"])
            seen[key].append((date.fromisoformat(r["date"]),
                              self.valuer.value(r["currency_id"], r["paid"], r["date"])))
        rhythms = (("weekly", 7, 1.5), ("every 2 weeks", 14, 2), ("monthly", 30.44, 4),
                   ("quarterly", 91.3, 10), ("yearly", 365.25, 15))
        out = []
        for key, events in seen.items():
            if len(events) < 3:
                continue
            gaps = [(b[0] - a[0]).days for a, b in itertools.pairwise(events)]
            amounts = [e[1] for e in events]
            typical, size = median(gaps), median(amounts)
            if size <= 0:
                continue
            steady = sum(abs(g - typical) <= max(4, typical * .15) for g in gaps) / len(gaps)
            similar = sum(abs(a - size) <= size * .2 for a in amounts) / len(amounts)
            rhythm = next((r for r in rhythms if abs(typical - r[1]) <= r[2]), None)
            if not rhythm or steady < .75 or similar < .75:
                continue
            due = events[-1][0] + timedelta(days=round(rhythm[1]))
            if (self.today - due).days > rhythm[1] / 2:
                continue  # it seems to have stopped
            out.append({"description": names[key][0], "category": names[key][1],
                        "amount": round(amounts[-1], 2), "rhythm": rhythm[0],
                        "next": due.isoformat(), "last": events[-1][0].isoformat(),
                        "yearly": round(size * 365.25 / rhythm[1], 2)})
        return sorted(out, key=lambda r: r["next"])

    def insights(self) -> list[dict[str, Any]]:
        """Short observations about the person's own figures, each with the numbers behind it."""
        month = self.today.isoformat()[:7]
        past = [shift_month(month, -i) for i in range(1, 7)]
        report = self.statement(f"{past[-1]}-01", self.today.isoformat())
        active = [m for m in report["by_month"] if m["month"] != month and (m["income"] or m["expense"])]
        out: list[dict[str, Any]] = []

        budget = self.budget(month)
        over = [r for r in budget["rows"] if r["planned"] and r["spent"] > r["planned"]]
        for r in sorted(over, key=lambda r: r["planned"] - r["spent"])[:2]:
            out.append({"kind": "over_budget", "tone": "warn", "account_id": r["account_id"],
                        "name": r["name"], "amount": round(r["spent"] - r["planned"], 2),
                        "planned": r["planned"]})
        if active:
            income = sum(m["income"] for m in active)
            spending = sum(m["expense"] for m in active)
            if income > 0:
                rate = (income - spending) / income
                out.append({"kind": "savings_rate", "tone": "good" if rate >= .1 else "warn",
                            "percent": round(rate * 100, 1), "months": len(active),
                            "amount": round((income - spending) / len(active), 2)})
            liquid = sum(a["total"] for a in self.tree()
                         if a["type"] in ("bank", "cash") and not a["placeholder"])
            typical = spending / len(active)
            if typical > 0 and liquid > 0:
                cover = liquid / typical
                out.append({"kind": "runway", "tone": "good" if cover >= 3 else "warn",
                            "months": round(cover, 1), "amount": round(liquid, 2)})
        if len(active) >= 3:
            last = active[-1]["month"]
            i = report["months"].index(last)
            changes = []
            for r in report["expense"]:
                earlier = r["months"][max(0, i - 3):i]
                if len(earlier) >= 2 and mean(earlier) > 0:
                    changes.append((r["months"][i] - mean(earlier), r, mean(earlier)))
            if changes:
                rise, row, usual = max(changes, key=lambda c: c[0])
                if rise > usual * .2:
                    out.append({"kind": "category_up", "tone": "warn", "name": row["name"],
                                "account_id": row["account_id"], "month": last,
                                "amount": round(rise, 2), "percent": round(rise / usual * 100)})
        repeating = self.recurring()
        if repeating:
            out.append({"kind": "recurring", "tone": "info", "count": len(repeating),
                        "amount": round(sum(r["yearly"] for r in repeating), 2)})
        return out

    def overview(self) -> dict[str, Any]:
        month = self.today.isoformat()[:7]
        report = self.statement(f"{shift_month(month, -11)}-01", self.today.isoformat())
        result = {
            "currency": self.ledger.base, "month": month, "today": self.today.isoformat(),
            "net_worth": self.net_worth(self.today.isoformat()),
            "history": self.net_worth_history(12), "by_month": report["by_month"],
            "budget": self.budget(month), "insights": self.insights(),
            "recurring": self.recurring()[:6], "goals": self.goals(),
        }
        result["unpriced"] = sorted(self.valuer.unpriced)
        return result
