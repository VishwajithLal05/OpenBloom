"""Indicators and plain-language trend readings, worked out on this computer."""

from __future__ import annotations

import itertools
import math
from statistics import mean, stdev
from typing import Any

Series = list[float | None]


def sma(values: list[float], n: int) -> Series:
    out: Series = []
    total = 0.0
    for i, v in enumerate(values):
        total += v
        if i >= n:
            total -= values[i - n]
        out.append(total / n if i >= n - 1 else None)
    return out


def ema(values: list[float], n: int) -> Series:
    if len(values) < n:
        return [None] * len(values)
    current = sum(values[:n]) / n
    out: Series = [None] * (n - 1) + [current]
    for v in values[n:]:
        current += (v - current) * 2 / (n + 1)
        out.append(current)
    return out


def rsi(values: list[float], n: int = 14) -> Series:
    """Wilder's relative strength index."""
    if len(values) <= n:
        return [None] * len(values)
    moves = [b - a for a, b in itertools.pairwise(values)]
    up = sum(max(m, 0) for m in moves[:n]) / n
    down = sum(max(-m, 0) for m in moves[:n]) / n

    def level() -> float:
        if up == down == 0:
            return 50.0
        return 100 - 100 / (1 + up / down) if down else 100.0

    out: Series = [None] * n + [level()]
    for m in moves[n:]:
        up = (up * (n - 1) + max(m, 0)) / n
        down = (down * (n - 1) + max(-m, 0)) / n
        out.append(level())
    return out


def macd(values: list[float]) -> dict[str, Series]:
    fast, slow = ema(values, 12), ema(values, 26)
    line: Series = [f - s if f is not None and s is not None else None for f, s in zip(fast, slow)]
    start = next((i for i, v in enumerate(line) if v is not None), len(line))
    signal: Series = [None] * start + ema([v for v in line if v is not None], 9)
    return {"line": line, "signal": signal,
            "histogram": [a - b if a is not None and b is not None else None for a, b in zip(line, signal)]}


def bollinger(values: list[float], n: int = 20, width: float = 2) -> dict[str, Series]:
    middle = sma(values, n)
    upper: Series = []
    lower: Series = []
    for i, m in enumerate(middle):
        if m is None:
            upper.append(None)
            lower.append(None)
            continue
        window = values[i - n + 1:i + 1]
        spread = width * math.sqrt(sum((v - m) ** 2 for v in window) / n)
        upper.append(m + spread)
        lower.append(m - spread)
    return {"upper": upper, "lower": lower}


def returns(values: list[float]) -> list[float]:
    return [b / a - 1 for a, b in itertools.pairwise(values) if a > 0]


def volatility(values: list[float], per_year: int = 252) -> float | None:
    moves = returns(values)
    return stdev(moves) * math.sqrt(per_year) if len(moves) > 1 else None


def drawdown(values: list[float]) -> dict[str, float]:
    peak, worst = values[0], 0.0
    for v in values:
        peak = max(peak, v)
        worst = min(worst, v / peak - 1)
    return {"now": values[-1] / peak - 1, "worst": worst}


def correlation(a: list[float], b: list[float]) -> float | None:
    if len(a) != len(b) or len(a) < 3:
        return None
    ma, mb = mean(a), mean(b)
    top = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    bottom = math.sqrt(sum((x - ma) ** 2 for x in a) * sum((y - mb) ** 2 for y in b))
    return top / bottom if bottom else None


def aligned(histories: dict[str, list[dict[str, Any]]]) -> tuple[list[int], dict[str, list[float]]]:
    """Closes on the days every symbol traded, so that returns are compared like for like."""
    by_day = {s: {b["time"] // 86400: b["close"] for b in bars} for s, bars in histories.items()}
    shared = sorted(set.intersection(*(set(d) for d in by_day.values()))) if by_day else []
    return [d * 86400 for d in shared], {s: [d[x] for x in shared] for s, d in by_day.items()}


def reading(closes: list[float]) -> dict[str, Any]:
    """Describe a trend from daily closes. Four open tests decide the label; none predicts anything."""
    if len(closes) < 60:
        return {"label": "too_short", "tests": [], "notes": []}
    price = closes[-1]
    s50, s200 = sma(closes, 50), sma(closes, 200)
    tests: list[dict[str, Any]] = [
        {"id": "above_50", "pass": price > s50[-1], "value": price / s50[-1] - 1}]
    if s200[-1] is not None:
        tests.append({"id": "50_above_200", "pass": s50[-1] > s200[-1], "value": s50[-1] / s200[-1] - 1})
    if len(closes) >= 221:
        tests.append({"id": "200_rising", "pass": s200[-1] > s200[-21], "value": s200[-1] / s200[-21] - 1})
    if len(closes) >= 127:
        change = price / closes[-127] - 1
        tests.append({"id": "six_months", "pass": change > 0, "value": change})
    passed = sum(t["pass"] for t in tests)
    if len(tests) < 3:
        label = "too_short"
    elif passed == len(tests):
        label = "up"
    elif passed == 0:
        label = "down"
    else:
        label = "mixed"
    strength = rsi(closes)[-1]
    fall = drawdown(closes[-252:])
    swing = volatility(closes[-64:])
    notes = [
        {"id": "rsi", "value": strength,
         "state": "high" if strength >= 70 else "low" if strength <= 30 else "middle"},
        {"id": "volatility", "value": swing, "usual": volatility(closes[-252:])},
        {"id": "drawdown", "value": fall["now"], "worst": fall["worst"]},
    ]
    for i in range(len(closes) - 1, max(len(closes) - 61, 200), -1):
        a, b, c, d = s50[i], s200[i], s50[i - 1], s200[i - 1]
        if None not in (a, b, c, d) and (a > b) != (c > d):
            notes.append({"id": "cross", "state": "above" if a > b else "below", "days": len(closes) - 1 - i})
            break
    return {"label": label, "passed": passed, "tests": tests, "notes": notes}


def indicators(bars: list[dict[str, Any]]) -> dict[str, Any]:
    closes = [b["close"] for b in bars]
    return {"sma20": sma(closes, 20), "sma50": sma(closes, 50), "sma200": sma(closes, 200),
            "ema21": ema(closes, 21), "bollinger": bollinger(closes), "rsi": rsi(closes), "macd": macd(closes)}
