"""Overdue engine: days overdue, late fees, aging buckets, reminders.

Late fee rule (documented): a configurable percent *per month*, pro-rated
by days overdue (days / 30), charged on the outstanding balance and capped
at a configurable percent of that balance.
"""
from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from .models import Invoice, InvoiceStatus
from .money import D, format_money, q2

AGING_BUCKETS = ["current", "1-30", "31-60", "61-90", "90+"]

# (offset in days from due date, stage name)
REMINDER_OFFSETS = [(-3, "before_due"), (0, "on_due"), (3, "plus_3"),
                    (7, "plus_7"), (14, "plus_14")]


def days_overdue(invoice: Invoice, as_of: date) -> int:
    if invoice.status in (InvoiceStatus.DRAFT, InvoiceStatus.PAID,
                          InvoiceStatus.CANCELLED) or invoice.balance_due <= 0:
        return 0
    return max(0, (as_of - invoice.due_date).days)


def late_fee(invoice: Invoice, as_of: date, *,
             monthly_percent=Decimal("2"), cap_percent=Decimal("25")) -> Decimal:
    """Pro-rated monthly late fee on the balance, capped. Zero if not overdue."""
    monthly, cap = D(monthly_percent), D(cap_percent)
    if monthly < 0 or cap < 0:
        raise ValueError("late fee percents must not be negative")
    days = days_overdue(invoice, as_of)
    if days == 0 or monthly == 0:
        return Decimal("0.00")
    balance = invoice.balance_due
    fee = balance * monthly / Decimal("100") * Decimal(days) / Decimal("30")
    capped = balance * cap / Decimal("100")
    return q2(min(fee, capped))


def aging_bucket(days: int) -> str:
    if days <= 0:
        return "current"
    if days <= 30:
        return "1-30"
    if days <= 60:
        return "31-60"
    if days <= 90:
        return "61-90"
    return "90+"


def aging_report(invoices, as_of: date) -> dict:
    """Outstanding balance per aging bucket (open invoices only).

    Amounts are summed per currency inside each bucket so USD and PKR are
    never added together as if they were the same money.
    """
    report = {b: {"count": 0, "amounts": {}} for b in AGING_BUCKETS}
    for inv in invoices:
        if inv.status in (InvoiceStatus.DRAFT, InvoiceStatus.PAID,
                          InvoiceStatus.CANCELLED) or inv.balance_due <= 0:
            continue
        bucket = report[aging_bucket(days_overdue(inv, as_of))]
        bucket["count"] += 1
        amounts = bucket["amounts"]
        amounts[inv.currency] = q2(amounts.get(inv.currency, Decimal("0")) + inv.balance_due)
    for bucket in report.values():
        bucket["amounts"] = {k: str(v) for k, v in sorted(bucket["amounts"].items())}
    return report


def overdue_invoices(invoices, as_of: date) -> list[Invoice]:
    """Open invoices past due, most overdue first."""
    result = [inv for inv in invoices if days_overdue(inv, as_of) > 0]
    return sorted(result, key=lambda inv: days_overdue(inv, as_of), reverse=True)


def reminder_schedule(invoice: Invoice) -> list[dict]:
    return [
        {"stage": stage, "offset_days": offset,
         "send_on": (invoice.due_date + timedelta(days=offset)).isoformat()}
        for offset, stage in REMINDER_OFFSETS
    ]


def due_reminders(invoice: Invoice, as_of: date) -> list[dict]:
    """Reminder stages whose send date has arrived and invoice is still open."""
    if invoice.status in (InvoiceStatus.DRAFT, InvoiceStatus.PAID,
                          InvoiceStatus.CANCELLED) or invoice.balance_due <= 0:
        return []
    return [r for r in reminder_schedule(invoice)
            if date.fromisoformat(r["send_on"]) <= as_of]


_TEMPLATES = {
    "en": {
        "before_due": "Hi {client}, a friendly heads-up: invoice {number} for "
                      "{amount} is due on {due}. Payment details are on the "
                      "invoice. Thank you!",
        "on_due": "Hi {client}, invoice {number} for {amount} is due today "
                  "({due}). Please let me know once paid. Thank you!",
        "plus_3": "Hi {client}, invoice {number} ({amount}) was due on {due} "
                  "and is still open. Could you please process it this week?",
        "plus_7": "Hi {client}, following up again on invoice {number} "
                  "({amount}, due {due}). It is now a week overdue — please "
                  "share a payment date.",
        "plus_14": "Hi {client}, invoice {number} ({amount}, due {due}) is "
                   "two weeks overdue. Please clear it urgently or tell me "
                   "if there is an issue with the invoice.",
    },
    "roman_urdu": {
        "before_due": "Assalam o alaikum {client}, sirf yaad dehani hai: "
                      "invoice {number} ({amount}) ki due date {due} hai. "
                      "Payment details invoice par mojood hain. Shukriya!",
        "on_due": "Assalam o alaikum {client}, invoice {number} ({amount}) "
                  "ki payment aaj ({due}) due hai. Payment ho jaye to bata "
                  "dijiye ga. Shukriya!",
        "plus_3": "Assalam o alaikum {client}, invoice {number} ({amount}) "
                  "ki due date {due} guzar chuki hai aur payment abhi baqi "
                  "hai. Meharbani karke is haftay process kar dijiye.",
        "plus_7": "Assalam o alaikum {client}, invoice {number} ({amount}, "
                  "due {due}) ko aik hafta overdue ho gaya hai. Baraye "
                  "meharbani payment ki date bata dijiye.",
        "plus_14": "Assalam o alaikum {client}, invoice {number} ({amount}, "
                   "due {due}) do haftay se overdue hai. Baraye meharbani "
                   "jald payment clear kar dijiye, ya agar invoice mein koi "
                   "masla hai to bata dijiye.",
    },
}

LANGUAGES = sorted(_TEMPLATES)


def reminder_message(invoice: Invoice, stage: str, language: str = "en") -> str:
    """Ready-to-paste WhatsApp/email reminder in English or Roman Urdu."""
    lang = str(language).strip().lower().replace("-", "_").replace(" ", "_")
    if lang in ("ur", "roman", "urdu"):
        lang = "roman_urdu"
    if lang not in _TEMPLATES:
        raise ValueError(f"unknown language {language!r}; use 'en' or 'roman_urdu'")
    if stage not in _TEMPLATES[lang]:
        raise ValueError(
            f"unknown reminder stage {stage!r}; expected one of "
            f"{', '.join(s for _, s in REMINDER_OFFSETS)}")
    return _TEMPLATES[lang][stage].format(
        client=invoice.client.name,
        number=invoice.number,
        amount=format_money(invoice.balance_due, invoice.currency),
        due=invoice.due_date.isoformat(),
    )
