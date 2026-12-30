"""Synthetic sample data — invented freelancer, clients and amounts.

No real client data anywhere; names, emails and the IBAN are fictional and
exist only so the CLI, API, dashboard and tests have something realistic to
show offline.
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal

from .models import Client, Freelancer, Invoice, InvoiceStatus, LineItem, Payment


def sample_freelancer() -> Freelancer:
    return Freelancer(
        name="Ali Raza (sample)",
        email="ali.raza@example.com",
        city="Bahawalpur",
        bank_name="Sample Bank Pakistan",
        iban="PK36SCBL0000001123456702",
        payoneer_email="ali.raza@example.com",
        wise_email="ali.raza@example.com",
    )


def sample_clients() -> list[Client]:
    return [
        Client("Sarah Miller", "Bright Studio LLC", "United States", "sarah@example.com"),
        Client("James Carter", "Carter Media", "United Kingdom", "james@example.com"),
        Client("Fatima Noor", "Noor Traders", "Pakistan", "fatima@example.com"),
        Client("Lukas Weber", "Weber GmbH", "Germany", "lukas@example.com"),
        Client("Omar Haddad", "Haddad Retail", "UAE", "omar@example.com"),
    ]


def _inv(number, client, items, issue, terms, currency, status, **kw) -> Invoice:
    return Invoice(
        number=number, freelancer=sample_freelancer(), client=client,
        items=items, issue_date=issue, payment_terms=terms, currency=currency,
        status=status, **kw)


def sample_invoices() -> list[Invoice]:
    """Eight invoices across currencies/statuses; totals hand-checkable."""
    sarah, james, fatima, lukas, omar = sample_clients()
    invoices = [
        # 40h x 25 = 1,000 USD, paid in full 10 days after issue.
        _inv("INV-2026-0001", sarah,
             [LineItem("Website development (hours)", Decimal("40"), Decimal("25"))],
             date(2026, 1, 5), "Net 14", "USD", InvoiceStatus.SENT),
        # 1,200 GBP retainer, paid.
        _inv("INV-2026-0002", james,
             [LineItem("Monthly design retainer", Decimal("1"), Decimal("1200"))],
             date(2026, 1, 12), "Net 14", "GBP", InvoiceStatus.SENT),
        # PKR 150,000 with 5% withholding deducted -> 142,500; partially paid.
        _inv("INV-2026-0003", fatima,
             [LineItem("E-commerce store setup", Decimal("1"), Decimal("150000"))],
             date(2026, 2, 3), "Net 30", "PKR", InvoiceStatus.SENT,
             withholding_percent=Decimal("5")),
        # 2 x 450 EUR, 10% line discount -> 810 EUR; sent, will go overdue.
        _inv("INV-2026-0004", lukas,
             [LineItem("Landing page design", Decimal("2"), Decimal("450"),
                       Decimal("10"))],
             date(2026, 2, 10), "Net 14", "EUR", InvoiceStatus.SENT),
        # 3,000 AED, draft.
        _inv("INV-2026-0005", omar,
             [LineItem("Social media creatives (pack)", Decimal("3"), Decimal("1000"))],
             date(2026, 3, 2), "Net 7", "AED", InvoiceStatus.DRAFT),
        # 500 USD logo + 250 USD brand guide = 750, 10% invoice discount = 675.
        _inv("INV-2026-0006", sarah,
             [LineItem("Logo design", Decimal("1"), Decimal("500")),
              LineItem("Brand guide", Decimal("1"), Decimal("250"))],
             date(2026, 3, 8), "Net 14", "USD", InvoiceStatus.SENT,
             discount_percent=Decimal("10")),
        # Cancelled duplicate.
        _inv("INV-2026-0007", james,
             [LineItem("Cancelled project deposit", Decimal("1"), Decimal("300"))],
             date(2026, 3, 15), "Net 14", "GBP", InvoiceStatus.CANCELLED),
        # 80,000 PKR + 16% sales tax = 92,800, sent.
        _inv("INV-2026-0008", fatima,
             [LineItem("Accounting software training", Decimal("1"), Decimal("80000"))],
             date(2026, 3, 20), "Due on receipt", "PKR", InvoiceStatus.SENT,
             tax_percent=Decimal("16")),
    ]
    invoices[0].record_payment(Payment(Decimal("1000"), date(2026, 1, 15), "wise"))
    invoices[1].record_payment(Payment(Decimal("1200"), date(2026, 1, 26), "payoneer"))
    invoices[2].record_payment(Payment(Decimal("100000"), date(2026, 2, 20), "bank"))
    return invoices
