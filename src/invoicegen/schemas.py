"""Pydantic request schemas for the FastAPI layer."""
from __future__ import annotations

from datetime import date
from decimal import Decimal

from pydantic import BaseModel, Field

from .models import Client, Freelancer, Invoice, LineItem, Payment


class FreelancerIn(BaseModel):
    name: str
    email: str = ""
    city: str = ""
    country: str = "Pakistan"
    bank_name: str = ""
    iban: str = ""
    payoneer_email: str = ""
    wise_email: str = ""

    def to_model(self) -> Freelancer:
        return Freelancer(**self.model_dump())


class ClientIn(BaseModel):
    name: str
    company: str = ""
    country: str = ""
    email: str = ""

    def to_model(self) -> Client:
        return Client(**self.model_dump())


class LineItemIn(BaseModel):
    description: str
    quantity: Decimal = Decimal("1")
    unit_price: Decimal
    discount_percent: Decimal = Decimal("0")

    def to_model(self) -> LineItem:
        return LineItem(**self.model_dump())


class InvoiceIn(BaseModel):
    number: str | None = None  # auto-generated when omitted
    freelancer: FreelancerIn
    client: ClientIn
    items: list[LineItemIn] = Field(min_length=1)
    issue_date: date
    due_date: date | None = None
    payment_terms: str = "Net 14"
    currency: str = "USD"
    discount_percent: Decimal = Decimal("0")
    discount_amount: Decimal = Decimal("0")
    tax_percent: Decimal = Decimal("0")
    withholding_percent: Decimal = Decimal("0")
    status: str = "draft"
    notes: str = ""
    terms_text: str = ""

    def to_invoice(self, number: str) -> Invoice:
        return Invoice(
            number=number,
            freelancer=self.freelancer.to_model(),
            client=self.client.to_model(),
            items=[item.to_model() for item in self.items],
            issue_date=self.issue_date,
            due_date=self.due_date,
            payment_terms=self.payment_terms,
            currency=self.currency,
            discount_percent=self.discount_percent,
            discount_amount=self.discount_amount,
            tax_percent=self.tax_percent,
            withholding_percent=self.withholding_percent,
            status=self.status,
            notes=self.notes,
            terms_text=self.terms_text,
        )


class PaymentIn(BaseModel):
    amount: Decimal
    paid_on: date
    method: str = "bank"
    note: str = ""

    def to_model(self) -> Payment:
        return Payment(**self.model_dump())


class StatusIn(BaseModel):
    status: str
