"""Invoice Generator for Freelancers.

Offline invoicing for Pakistani freelancers working with local and foreign
clients: Decimal money math, discount/sales-tax/withholding handling,
multi-currency totals converted to PKR with manual rates, amount in words,
overdue/late-fee tracking with English and Roman Urdu reminders, recurring
retainers, analytics, printable HTML and CSV import/export.

Tax percentages are configurable examples, not tax advice.
"""
from .analytics import summarize, top_clients
from .currency import CURRENCIES, DEFAULT_RATES, ExchangeRates
from .models import (Client, Freelancer, Invoice, InvoiceStatus, LineItem,
                     Payment, parse_payment_terms)
from .money import Totals, compute_totals, format_money
from .numbering import format_invoice_number, next_invoice_number
from .overdue import aging_report, late_fee, reminder_message
from .recurring import generate_recurring_invoices, schedule_dates
from .render import render_invoice_html
from .words import amount_in_words, number_to_words

__version__ = "0.1.0"
__all__ = [
    "CURRENCIES", "DEFAULT_RATES", "Client", "ExchangeRates", "Freelancer",
    "Invoice", "InvoiceStatus", "LineItem", "Payment", "Totals",
    "aging_report", "amount_in_words", "compute_totals",
    "format_invoice_number", "format_money", "generate_recurring_invoices",
    "late_fee", "next_invoice_number", "number_to_words",
    "parse_payment_terms", "reminder_message", "render_invoice_html",
    "schedule_dates", "summarize", "top_clients",
]
