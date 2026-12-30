"""Number-to-words from scratch, for the amount-in-words line on invoices."""
from __future__ import annotations

from decimal import Decimal

from .currency import get_currency
from .money import D, q2

_ONES = ["zero", "one", "two", "three", "four", "five", "six", "seven",
         "eight", "nine", "ten", "eleven", "twelve", "thirteen", "fourteen",
         "fifteen", "sixteen", "seventeen", "eighteen", "nineteen"]
_TENS = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy",
         "eighty", "ninety"]
_SCALES = [(1_000_000_000, "billion"), (1_000_000, "million"),
           (1_000, "thousand")]

# (singular, plural) major-unit names per currency.
_MAJOR = {
    "PKR": ("rupee", "rupees"), "USD": ("dollar", "dollars"),
    "EUR": ("euro", "euros"), "GBP": ("pound", "pounds"),
    "AED": ("dirham", "dirhams"), "SAR": ("riyal", "riyals"),
    "CAD": ("dollar", "dollars"), "AUD": ("dollar", "dollars"),
}


def _below_thousand(n: int) -> str:
    parts = []
    if n >= 100:
        parts.append(f"{_ONES[n // 100]} hundred")
        n %= 100
    if n >= 20:
        word = _TENS[n // 10]
        if n % 10:
            word += f"-{_ONES[n % 10]}"
        parts.append(word)
    elif n:
        parts.append(_ONES[n])
    return " ".join(parts)


def number_to_words(n: int) -> str:
    """English words for a non-negative integer below one trillion."""
    if isinstance(n, bool) or not isinstance(n, int):
        raise ValueError(f"expected an integer, got {type(n).__name__}")
    if n < 0:
        raise ValueError("negative numbers are not supported")
    if n >= 1_000_000_000_000:
        raise ValueError("number too large (must be below one trillion)")
    if n == 0:
        return "zero"
    parts = []
    for scale, name in _SCALES:
        if n >= scale:
            parts.append(f"{_below_thousand(n // scale)} {name}")
            n %= scale
    if n:
        parts.append(_below_thousand(n))
    return " ".join(parts)


def amount_in_words(amount, currency: str = "USD") -> str:
    """e.g. ``One thousand two hundred fifty dollars only``.

    Minor units are included when non-zero:
    ``... dollars and fifty cents only``.
    """
    cur = get_currency(currency)
    value = q2(D(amount))
    if value < 0:
        raise ValueError("amount in words cannot be negative")
    major = int(value)
    minor = int((value - Decimal(major)) * 100)
    singular, plural = _MAJOR[cur.code]
    text = f"{number_to_words(major)} {singular if major == 1 else plural}"
    if minor:
        text += f" and {number_to_words(minor)} {cur.minor_name}"
    return text[0].upper() + text[1:] + " only"
