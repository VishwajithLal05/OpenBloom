"""Exact conversion between what people type and the whole numbers that are stored."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

# Currencies whose smallest unit is not one hundredth (ISO 4217).
_FRACTIONS = dict.fromkeys(
    ["BIF", "CLP", "DJF", "GNF", "ISK", "JPY", "KMF", "KRW", "PYG", "RWF", "UGX", "VND", "VUV",
     "XAF", "XOF", "XPF"], 1,
) | dict.fromkeys(["BHD", "IQD", "JOD", "KWD", "LYD", "OMR", "TND"], 1000)

SECURITY_FRACTION = 1_000_000
CRYPTO_FRACTION = 100_000_000
MAX_UNITS = 2**62


class LedgerError(ValueError):
    """A problem the person can fix; its text is shown as is."""


def currency_fraction(code: str) -> int:
    return _FRACTIONS.get(code, 100)


def to_units(amount: str | int | float | Decimal, fraction: int) -> int:
    try:
        number = Decimal(str(amount))
    except InvalidOperation:
        raise LedgerError(f"“{amount}” is not a number.") from None
    if not number.is_finite():
        raise LedgerError(f"“{amount}” is not a number.")
    if abs(number) * fraction > MAX_UNITS:
        raise LedgerError("That amount is too large.")
    return int((number * fraction).to_integral_value(rounding=ROUND_HALF_UP))


def from_units(units: int, fraction: int) -> float:
    return units / fraction


def exact(units: int, fraction: int) -> str:
    """Decimal text without rounding, for exports."""
    places = len(str(fraction)) - 1
    return f"{Decimal(units).scaleb(-places):.{places}f}"
