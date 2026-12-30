"""Recurring retainer invoices: weekly/monthly schedule generation."""
from __future__ import annotations

import calendar
import copy
from datetime import date, timedelta

from .models import Invoice, InvoiceStatus, due_date_for
from .numbering import next_invoice_number

FREQUENCIES = ("weekly", "monthly")


def _add_months(start: date, months: int) -> date:
    """Same day-of-month, clamped to month end (31 Jan -> 28 Feb -> 31 Mar)."""
    month_index = start.month - 1 + months
    year = start.year + month_index // 12
    month = month_index % 12 + 1
    day = min(start.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def schedule_dates(start: date, frequency: str, count: int) -> list[date]:
    freq = str(frequency).strip().lower()
    if freq not in FREQUENCIES:
        raise ValueError(f"unknown frequency {frequency!r}; use 'weekly' or 'monthly'")
    if not 1 <= int(count) <= 60:
        raise ValueError("count must be between 1 and 60")
    if freq == "weekly":
        return [start + timedelta(weeks=i) for i in range(int(count))]
    # Computed from the original start each time so clamping does not drift.
    return [_add_months(start, i) for i in range(int(count))]


def generate_recurring_invoices(template: Invoice, *, start: date,
                                frequency: str = "monthly", count: int = 3,
                                existing_numbers=()) -> list[Invoice]:
    """Draft invoices cloned from ``template`` on the recurring schedule.

    Numbers continue the per-year sequence, rolling into the next year with
    a fresh 0001 when the schedule crosses a year boundary.
    """
    taken = list(existing_numbers)
    invoices = []
    for issue in schedule_dates(start, frequency, count):
        number = next_invoice_number(taken, issue.year)
        taken.append(number)
        invoice = Invoice(
            number=number,
            freelancer=copy.deepcopy(template.freelancer),
            client=copy.deepcopy(template.client),
            items=copy.deepcopy(template.items),
            issue_date=issue,
            due_date=due_date_for(issue, template.payment_terms),
            payment_terms=template.payment_terms,
            currency=template.currency,
            discount_percent=template.discount_percent,
            discount_amount=template.discount_amount,
            tax_percent=template.tax_percent,
            withholding_percent=template.withholding_percent,
            status=InvoiceStatus.DRAFT,
            notes=template.notes,
            terms_text=template.terms_text,
        )
        invoices.append(invoice)
    return invoices
