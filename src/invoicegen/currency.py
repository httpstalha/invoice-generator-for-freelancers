"""Currencies and manual exchange rates to PKR.

Rates are a small, editable, offline table of *example* values. They are
never fetched live; a freelancer updates them to the rate their bank or
Payoneer/Wise actually gave them, which is the rate that matters for their
own books.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

from .money import D, q2


@dataclass(frozen=True)
class Currency:
    code: str
    name: str
    symbol: str
    minor_name: str          # e.g. "cents"
    default_rate_to_pkr: Decimal  # example manual rate: 1 unit = X PKR


CURRENCIES: dict[str, Currency] = {
    c.code: c for c in [
        Currency("PKR", "Pakistani rupee", "Rs", "paisa", Decimal("1")),
        Currency("USD", "US dollar", "$", "cents", Decimal("278.50")),
        Currency("EUR", "Euro", "€", "cents", Decimal("301.20")),
        Currency("GBP", "British pound", "£", "pence", Decimal("354.75")),
        Currency("AED", "UAE dirham", "AED", "fils", Decimal("75.85")),
        Currency("SAR", "Saudi riyal", "SAR", "halalas", Decimal("74.25")),
        Currency("CAD", "Canadian dollar", "$", "cents", Decimal("198.40")),
        Currency("AUD", "Australian dollar", "$", "cents", Decimal("182.60")),
    ]
}


def get_currency(code: str) -> Currency:
    key = str(code).strip().upper()
    if key not in CURRENCIES:
        raise ValueError(
            f"unknown currency {code!r}; supported: {', '.join(sorted(CURRENCIES))}")
    return CURRENCIES[key]


def is_supported(code: str) -> bool:
    return str(code).strip().upper() in CURRENCIES


@dataclass
class ExchangeRates:
    """Manual rates to PKR, with optional per-currency overrides."""

    overrides: dict[str, Decimal] = field(default_factory=dict)

    def __post_init__(self):
        clean = {}
        for code, rate in self.overrides.items():
            currency = get_currency(code)  # raises on unknown code
            value = D(rate)
            if value <= 0:
                raise ValueError(f"exchange rate for {currency.code} must be positive")
            clean[currency.code] = value
        self.overrides = clean

    def rate_to_pkr(self, code: str) -> Decimal:
        currency = get_currency(code)
        return self.overrides.get(currency.code, currency.default_rate_to_pkr)

    def to_pkr(self, amount, code: str) -> Decimal:
        return q2(D(amount) * self.rate_to_pkr(code))

    def convert(self, amount, from_code: str, to_code: str = "PKR") -> Decimal:
        """Convert via the PKR pivot: amount * rate(from) / rate(to)."""
        if get_currency(from_code).code == get_currency(to_code).code:
            return q2(amount)
        in_pkr = D(amount) * self.rate_to_pkr(from_code)
        return q2(in_pkr / self.rate_to_pkr(to_code))

    def table(self) -> list[dict]:
        return [
            {"code": c.code, "name": c.name, "symbol": c.symbol,
             "rate_to_pkr": str(self.rate_to_pkr(c.code))}
            for c in CURRENCIES.values()
        ]


DEFAULT_RATES = ExchangeRates()
