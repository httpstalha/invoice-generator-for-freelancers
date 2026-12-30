from datetime import date
from decimal import Decimal

import pytest

from invoicegen.models import Client, Freelancer, Invoice, InvoiceStatus, LineItem


@pytest.fixture
def freelancer() -> Freelancer:
    return Freelancer(
        name="Ali Raza (sample)", email="ali.raza@example.com",
        city="Bahawalpur", bank_name="Sample Bank Pakistan",
        iban="PK36SCBL0000001123456702", payoneer_email="ali.raza@example.com")


@pytest.fixture
def client() -> Client:
    return Client("Sarah Miller", "Bright Studio LLC", "United States",
                  "sarah@example.com")


def make_invoice(freelancer, client, **overrides) -> Invoice:
    kwargs = dict(
        number="INV-2026-0001", freelancer=freelancer, client=client,
        items=[LineItem("Website development (hours)", Decimal("40"), Decimal("25"))],
        issue_date=date(2026, 1, 5), payment_terms="Net 14", currency="USD",
        status=InvoiceStatus.SENT,
    )
    kwargs.update(overrides)
    return Invoice(**kwargs)


@pytest.fixture
def invoice(freelancer, client) -> Invoice:
    """40h x USD 25 = USD 1,000, issued 2026-01-05, due 2026-01-19, sent."""
    return make_invoice(freelancer, client)
