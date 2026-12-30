"""Invoice numbers: ``INV-2026-0001`` style, sequential per year."""
from __future__ import annotations

import re

_PATTERN = re.compile(r"^([A-Z][A-Z0-9]{0,9})-(\d{4})-(\d{4,})$")


def format_invoice_number(year: int, sequence: int, prefix: str = "INV") -> str:
    prefix = str(prefix).strip().upper()
    if not re.fullmatch(r"[A-Z][A-Z0-9]{0,9}", prefix):
        raise ValueError(f"invalid invoice prefix: {prefix!r}")
    if not 2000 <= int(year) <= 9999:
        raise ValueError(f"invalid invoice year: {year}")
    if int(sequence) < 1:
        raise ValueError("invoice sequence must start at 1")
    return f"{prefix}-{int(year)}-{int(sequence):04d}"


def parse_invoice_number(number: str) -> tuple[str, int, int]:
    """Return (prefix, year, sequence); raise ValueError if malformed."""
    match = _PATTERN.match(str(number).strip().upper())
    if not match:
        raise ValueError(
            f"invalid invoice number {number!r}; expected e.g. INV-2026-0001")
    prefix, year, sequence = match.groups()
    return prefix, int(year), int(sequence)


def is_valid_invoice_number(number: str) -> bool:
    try:
        parse_invoice_number(number)
        return True
    except ValueError:
        return False


def next_invoice_number(existing, year: int, prefix: str = "INV") -> str:
    """Next free number for ``year`` given existing numbers (any prefix mix).

    Only numbers with the same prefix and year count towards the sequence,
    so a new year naturally restarts at 0001.
    """
    prefix = str(prefix).strip().upper()
    highest = 0
    for number in existing or []:
        try:
            p, y, seq = parse_invoice_number(number)
        except ValueError:
            continue  # foreign/legacy numbers do not block the sequence
        if p == prefix and y == int(year):
            highest = max(highest, seq)
    return format_invoice_number(year, highest + 1, prefix)


def check_unique(number: str, existing) -> None:
    """Raise ValueError if ``number`` already exists (case-insensitive)."""
    parse_invoice_number(number)
    taken = {str(n).strip().upper() for n in existing or []}
    if str(number).strip().upper() in taken:
        raise ValueError(f"duplicate invoice number: {number}")
