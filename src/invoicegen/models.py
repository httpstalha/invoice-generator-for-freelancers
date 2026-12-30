"""Core domain models: freelancer, client, line items, payments, invoice."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from enum import Enum

from .currency import get_currency
from .money import D, Totals, check_percent, compute_totals, line_amounts, q2
from .numbering import parse_invoice_number

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _check_email(name: str, value: str) -> str:
    value = str(value or "").strip()
    if value and not _EMAIL.match(value):
        raise ValueError(f"{name} is not a valid email address: {value!r}")
    return value


def mask_iban(iban: str) -> str:
    """``PK36SCBL0000001123456702`` -> ``PK36 **** **** **** 6702``."""
    compact = re.sub(r"\s+", "", str(iban or "")).upper()
    if not compact:
        return ""
    if len(compact) <= 8:
        return "*" * len(compact)
    return f"{compact[:4]} **** **** **** {compact[-4:]}"


@dataclass
class Freelancer:
    name: str
    email: str = ""
    city: str = ""
    country: str = "Pakistan"
    bank_name: str = ""
    iban: str = ""
    payoneer_email: str = ""
    wise_email: str = ""

    def __post_init__(self):
        if not str(self.name).strip():
            raise ValueError("freelancer name is required")
        self.email = _check_email("freelancer email", self.email)
        self.payoneer_email = _check_email("Payoneer email", self.payoneer_email)
        self.wise_email = _check_email("Wise email", self.wise_email)
        compact = re.sub(r"\s+", "", str(self.iban or "")).upper()
        if compact and not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{11,30}", compact):
            raise ValueError(f"IBAN looks invalid: {self.iban!r}")
        self.iban = compact

    @property
    def masked_iban(self) -> str:
        return mask_iban(self.iban)

    def payment_instructions(self) -> list[str]:
        lines = []
        if self.bank_name or self.iban:
            lines.append(f"Bank transfer: {self.bank_name} — IBAN {self.masked_iban}".strip())
        if self.payoneer_email:
            lines.append(f"Payoneer: {self.payoneer_email}")
        if self.wise_email:
            lines.append(f"Wise: {self.wise_email}")
        return lines


@dataclass
class Client:
    name: str
    company: str = ""
    country: str = ""
    email: str = ""

    def __post_init__(self):
        if not str(self.name).strip():
            raise ValueError("client name is required")
        self.email = _check_email("client email", self.email)

    @property
    def display_name(self) -> str:
        return f"{self.name} ({self.company})" if self.company else self.name


@dataclass
class LineItem:
    description: str
    quantity: Decimal = Decimal("1")
    unit_price: Decimal = Decimal("0")
    discount_percent: Decimal = Decimal("0")

    def __post_init__(self):
        if not str(self.description).strip():
            raise ValueError("line item description is required")
        self.quantity = D(self.quantity)
        self.unit_price = D(self.unit_price)
        self.discount_percent = check_percent("line discount percent", self.discount_percent)
        # Reuses money validation for qty/price signs.
        line_amounts(self.quantity, self.unit_price, self.discount_percent)

    @property
    def gross_total(self) -> Decimal:
        return line_amounts(self.quantity, self.unit_price, self.discount_percent)[0]

    @property
    def discount_amount(self) -> Decimal:
        return line_amounts(self.quantity, self.unit_price, self.discount_percent)[1]

    @property
    def line_total(self) -> Decimal:
        return line_amounts(self.quantity, self.unit_price, self.discount_percent)[2]

    def to_dict(self) -> dict:
        return {
            "description": self.description,
            "quantity": str(self.quantity),
            "unit_price": str(q2(self.unit_price)),
            "discount_percent": str(self.discount_percent),
            "line_total": str(self.line_total),
        }


@dataclass
class Payment:
    amount: Decimal
    paid_on: date
    method: str = "bank"
    note: str = ""

    def __post_init__(self):
        self.amount = q2(D(self.amount))
        if self.amount <= 0:
            raise ValueError("payment amount must be positive")
        if not isinstance(self.paid_on, date):
            raise ValueError("payment date must be a date")

    def to_dict(self) -> dict:
        return {"amount": str(self.amount), "paid_on": self.paid_on.isoformat(),
                "method": self.method, "note": self.note}


class InvoiceStatus(str, Enum):
    DRAFT = "draft"
    SENT = "sent"
    PAID = "paid"
    OVERDUE = "overdue"
    CANCELLED = "cancelled"


# Valid lifecycle transitions. Paid and cancelled are terminal.
TRANSITIONS: dict[InvoiceStatus, set[InvoiceStatus]] = {
    InvoiceStatus.DRAFT: {InvoiceStatus.SENT, InvoiceStatus.CANCELLED},
    InvoiceStatus.SENT: {InvoiceStatus.PAID, InvoiceStatus.OVERDUE, InvoiceStatus.CANCELLED},
    InvoiceStatus.OVERDUE: {InvoiceStatus.PAID, InvoiceStatus.CANCELLED},
    InvoiceStatus.PAID: set(),
    InvoiceStatus.CANCELLED: set(),
}


def parse_status(value) -> InvoiceStatus:
    if isinstance(value, InvoiceStatus):
        return value
    try:
        return InvoiceStatus(str(value).strip().lower())
    except ValueError as exc:
        raise ValueError(
            f"unknown invoice status {value!r}; expected one of "
            f"{', '.join(s.value for s in InvoiceStatus)}") from exc


def parse_payment_terms(terms) -> int:
    """Days until due: 'Due on receipt'->0, 'Net 7/14/30'->7/14/30, int->itself."""
    if isinstance(terms, bool):
        raise ValueError(f"invalid payment terms: {terms!r}")
    if isinstance(terms, int):
        days = terms
    else:
        text = str(terms).strip().lower().replace("_", " ").replace("-", " ")
        if text in ("due on receipt", "on receipt", "immediate", "cod"):
            days = 0
        else:
            match = re.fullmatch(r"(?:net\s*)?(\d{1,3})(?:\s*days?)?", text)
            if not match:
                raise ValueError(
                    f"invalid payment terms {terms!r}; use 'Due on receipt', "
                    "'Net 7', 'Net 14', 'Net 30' or a number of days")
            days = int(match.group(1))
    if not 0 <= days <= 365:
        raise ValueError("payment terms must be between 0 and 365 days")
    return days


def due_date_for(issue_date: date, terms) -> date:
    return issue_date + timedelta(days=parse_payment_terms(terms))


@dataclass
class Invoice:
    number: str
    freelancer: Freelancer
    client: Client
    items: list[LineItem]
    issue_date: date
    due_date: date | None = None
    payment_terms: str = "Net 14"
    currency: str = "USD"
    discount_percent: Decimal = Decimal("0")
    discount_amount: Decimal = Decimal("0")
    tax_percent: Decimal = Decimal("0")
    withholding_percent: Decimal = Decimal("0")
    status: InvoiceStatus = InvoiceStatus.DRAFT
    payments: list[Payment] = field(default_factory=list)
    notes: str = ""
    terms_text: str = ""

    def __post_init__(self):
        parse_invoice_number(self.number)  # raises on malformed numbers
        self.number = str(self.number).strip().upper()
        if not self.items:
            raise ValueError("an invoice needs at least one line item")
        if not isinstance(self.issue_date, date):
            raise ValueError("issue date must be a date")
        if self.due_date is None:
            self.due_date = due_date_for(self.issue_date, self.payment_terms)
        if self.due_date < self.issue_date:
            raise ValueError("due date cannot be before the issue date")
        self.currency = get_currency(self.currency).code
        self.discount_percent = check_percent("discount percent", self.discount_percent)
        self.tax_percent = check_percent("tax percent", self.tax_percent)
        self.withholding_percent = check_percent(
            "withholding percent", self.withholding_percent)
        self.discount_amount = D(self.discount_amount)
        self.status = parse_status(self.status)
        # Validate the money combination eagerly (discount vs subtotal etc.).
        self.totals()

    # -- money -------------------------------------------------------------
    def totals(self) -> Totals:
        return compute_totals(
            self.items, discount_percent=self.discount_percent,
            discount_amount=self.discount_amount, tax_percent=self.tax_percent,
            withholding_percent=self.withholding_percent)

    @property
    def grand_total(self) -> Decimal:
        return self.totals().grand_total

    @property
    def amount_paid(self) -> Decimal:
        return q2(sum((p.amount for p in self.payments), Decimal("0")))

    @property
    def balance_due(self) -> Decimal:
        return q2(self.grand_total - self.amount_paid)

    # -- lifecycle ---------------------------------------------------------
    def can_transition(self, new_status) -> bool:
        return parse_status(new_status) in TRANSITIONS[self.status]

    def transition(self, new_status) -> None:
        target = parse_status(new_status)
        if target not in TRANSITIONS[self.status]:
            allowed = ", ".join(sorted(s.value for s in TRANSITIONS[self.status])) or "none"
            raise ValueError(
                f"cannot move invoice {self.number} from {self.status.value} "
                f"to {target.value} (allowed: {allowed})")
        if target is InvoiceStatus.PAID and self.balance_due > 0:
            raise ValueError(
                f"invoice {self.number} still has a balance of "
                f"{self.balance_due} {self.currency}; record the payment first")
        self.status = target

    def is_overdue(self, as_of: date) -> bool:
        return (self.status in (InvoiceStatus.SENT, InvoiceStatus.OVERDUE)
                and self.balance_due > 0 and as_of > self.due_date)

    def effective_status(self, as_of: date) -> InvoiceStatus:
        """Stored status, with sent-but-past-due reported as overdue."""
        if self.is_overdue(as_of):
            return InvoiceStatus.OVERDUE
        return self.status

    def record_payment(self, payment: Payment) -> None:
        if self.status in (InvoiceStatus.DRAFT, InvoiceStatus.CANCELLED,
                           InvoiceStatus.PAID):
            raise ValueError(
                f"cannot record a payment on a {self.status.value} invoice")
        if payment.paid_on < self.issue_date:
            raise ValueError("payment date cannot be before the issue date")
        if payment.amount > self.balance_due:
            raise ValueError(
                f"payment {payment.amount} exceeds balance due {self.balance_due} "
                f"{self.currency} on invoice {self.number}")
        self.payments.append(payment)
        if self.balance_due == 0:
            self.status = InvoiceStatus.PAID

    def to_dict(self, as_of: date | None = None) -> dict:
        totals = self.totals()
        return {
            "number": self.number,
            "status": (self.effective_status(as_of).value if as_of else self.status.value),
            "currency": self.currency,
            "issue_date": self.issue_date.isoformat(),
            "due_date": self.due_date.isoformat(),
            "payment_terms": self.payment_terms,
            "freelancer": {"name": self.freelancer.name, "email": self.freelancer.email,
                           "city": self.freelancer.city},
            "client": {"name": self.client.name, "company": self.client.company,
                       "country": self.client.country, "email": self.client.email},
            "items": [item.to_dict() for item in self.items],
            "totals": totals.to_dict(),
            "amount_paid": str(self.amount_paid),
            "balance_due": str(self.balance_due),
            "payments": [p.to_dict() for p in self.payments],
            "notes": self.notes,
        }
