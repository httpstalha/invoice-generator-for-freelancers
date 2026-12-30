"""Offline evaluation: deterministic scenarios with hand-checkable answers.

Rates used below are the manual example table (USD 278.50, EUR 301.20,
GBP 354.75 PKR). Every expected value can be verified by hand.
"""
from __future__ import annotations

import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from invoicegen.analytics import summarize  # noqa: E402
from invoicegen.currency import ExchangeRates  # noqa: E402
from invoicegen.dataio import export_invoices_csv, import_invoices_csv  # noqa: E402
from invoicegen.models import LineItem  # noqa: E402
from invoicegen.money import compute_totals  # noqa: E402
from invoicegen.numbering import next_invoice_number  # noqa: E402
from invoicegen.overdue import aging_bucket, late_fee, overdue_invoices  # noqa: E402
from invoicegen.recurring import schedule_dates  # noqa: E402
from invoicegen.sample import sample_freelancer, sample_invoices  # noqa: E402
from invoicegen.words import amount_in_words  # noqa: E402


def item(qty, price, discount=0):
    return LineItem("work", Decimal(str(qty)), Decimal(str(price)),
                    Decimal(str(discount)))


def scenarios() -> list[tuple[str, object, object]]:
    invoices = sample_invoices()
    first = invoices[0]  # INV-2026-0001, USD 1,000, paid
    overdue_target = [i for i in invoices if i.number == "INV-2026-0004"][0]
    imported, errors = import_invoices_csv(
        export_invoices_csv(invoices), sample_freelancer())
    summary = summarize(invoices, as_of=date(2026, 3, 31))
    return [
        # 40h x 25 = 1,000
        ("hours total", compute_totals([item(40, 25)]).grand_total, Decimal("1000.00")),
        # 2 x 450 less 10% line discount = 810
        ("line discount", compute_totals([item(2, 450, 10)]).grand_total, Decimal("810.00")),
        # 750 less 10% = 675
        ("invoice discount", compute_totals(
            [item(1, 500), item(1, 250)], discount_percent=10).grand_total,
         Decimal("675.00")),
        # 80,000 + 16% tax = 92,800
        ("sales tax", compute_totals([item(1, 80000)], tax_percent=16).grand_total,
         Decimal("92800.00")),
        # 150,000 - 5% withholding = 142,500
        ("withholding", compute_totals(
            [item(1, 150000)], withholding_percent=5).grand_total, Decimal("142500.00")),
        # taxable 900 after discount; +10% tax, -5% WHT -> 900+90-45 = 945
        ("discount+tax+wht", compute_totals(
            [item(1, 1000)], discount_percent=10, tax_percent=10,
            withholding_percent=5).grand_total, Decimal("945.00")),
        # HALF_UP rounding: 3 x 33.335 = 100.005 -> 100.01
        ("rounding half up", compute_totals([item(3, "33.335")]).grand_total,
         Decimal("100.01")),
        # currency: 1,000 USD x 278.50 = 278,500 PKR; 100 USD = 92.46 EUR
        ("usd to pkr", ExchangeRates().to_pkr(1000, "USD"), Decimal("278500.00")),
        ("usd to eur", ExchangeRates().convert(100, "USD", "EUR"), Decimal("92.46")),
        # words
        ("words 1250", amount_in_words(1250, "USD"),
         "One thousand two hundred fifty dollars only"),
        ("words cents", amount_in_words(Decimal("0.99"), "GBP"),
         "Zero pounds and ninety-nine pence only"),
        # numbering
        ("next number", next_invoice_number(
            ["INV-2026-0008"], 2026), "INV-2026-0009"),
        ("new year restarts", next_invoice_number(
            ["INV-2026-0008"], 2027), "INV-2027-0001"),
        # late fee: INV-0004 balance 810 EUR due 2026-02-24; on 2026-03-26
        # 30 days overdue -> 810 x 2% = 16.20
        ("late fee 30 days", late_fee(overdue_target, date(2026, 3, 26)),
         Decimal("16.20")),
        ("aging 45 days", aging_bucket(45), "31-60"),
        ("overdue count", len(overdue_invoices(invoices, date(2026, 3, 31))), 4),
        # recurring month-end clamp
        ("monthly clamp", schedule_dates(date(2026, 1, 31), "monthly", 3),
         [date(2026, 1, 31), date(2026, 2, 28), date(2026, 3, 31)]),
        # CSV round-trip
        ("csv round trip count", len(imported), 8),
        ("csv round trip errors", errors, []),
        ("csv round trip total", imported[2].grand_total, Decimal("142500.00")),
        # analytics on the sample set (hand-summed in the test suite)
        ("billed pkr", summary["total_billed_pkr"], "1371459.50"),
        ("paid pkr", summary["total_paid_pkr"], "804200.00"),
        ("avg days to pay", summary["average_days_to_pay"], 12.0),
        ("sample paid balance", first.balance_due, Decimal("0.00")),
    ]


def main() -> int:
    results = scenarios()
    failures = [(name, got, want) for name, got, want in results if got != want]
    for name, got, want in failures:
        print(f"FAIL {name}: got {got!r}, expected {want!r}")
    print(f"{len(results) - len(failures)}/{len(results)} eval scenarios passed")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
