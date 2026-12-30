from datetime import date
from decimal import Decimal

import pytest

from invoicegen.models import (Client, Freelancer, InvoiceStatus, LineItem,
                               Payment, due_date_for, mask_iban,
                               parse_payment_terms)
from invoicegen.numbering import (check_unique, format_invoice_number,
                                  is_valid_invoice_number,
                                  next_invoice_number, parse_invoice_number)
from conftest import make_invoice


class TestNumbering:
    def test_format_and_parse(self):
        assert format_invoice_number(2026, 1) == "INV-2026-0001"
        assert format_invoice_number(2026, 12345) == "INV-2026-12345"
        assert parse_invoice_number("inv-2026-0042") == ("INV", 2026, 42)

    @pytest.mark.parametrize("bad", ["", "INV20260001", "INV-26-0001",
                                     "INV-2026-1", "2026-0001", "INV/2026/0001"])
    def test_invalid_numbers(self, bad):
        assert not is_valid_invoice_number(bad)
        with pytest.raises(ValueError):
            parse_invoice_number(bad)

    def test_next_number_sequence(self):
        existing = ["INV-2026-0001", "INV-2026-0007", "INV-2025-0099"]
        assert next_invoice_number(existing, 2026) == "INV-2026-0008"
        assert next_invoice_number(existing, 2027) == "INV-2027-0001"
        assert next_invoice_number([], 2026) == "INV-2026-0001"

    def test_next_number_ignores_foreign(self):
        assert next_invoice_number(["garbage", "ABC-2026-0050"], 2026) == "INV-2026-0001"

    def test_duplicate_rejected(self):
        with pytest.raises(ValueError, match="duplicate"):
            check_unique("INV-2026-0001", ["inv-2026-0001"])
        check_unique("INV-2026-0002", ["INV-2026-0001"])  # no raise

    @pytest.mark.parametrize("year,seq", [(1999, 1), (2026, 0), (2026, -1)])
    def test_format_rejects(self, year, seq):
        with pytest.raises(ValueError):
            format_invoice_number(year, seq)


class TestTerms:
    @pytest.mark.parametrize("terms,days", [
        ("Due on receipt", 0), ("due_on_receipt", 0), ("Net 7", 7),
        ("net_14", 14), ("Net 30", 30), ("14", 14), (21, 21), ("Net 45 days", 45),
    ])
    def test_parse_terms(self, terms, days):
        assert parse_payment_terms(terms) == days

    @pytest.mark.parametrize("terms", ["whenever", "Net", -1, 400, ""])
    def test_bad_terms(self, terms):
        with pytest.raises(ValueError):
            parse_payment_terms(terms)

    def test_due_date(self):
        assert due_date_for(date(2026, 1, 5), "Net 14") == date(2026, 1, 19)
        assert due_date_for(date(2026, 1, 5), "Due on receipt") == date(2026, 1, 5)


class TestPeople:
    def test_mask_iban(self):
        assert mask_iban("PK36SCBL0000001123456702") == "PK36 **** **** **** 6702"
        assert mask_iban("") == ""
        assert mask_iban("PK36") == "****"

    def test_freelancer_payment_instructions_masked(self, freelancer):
        lines = freelancer.payment_instructions()
        assert any("PK36 **** **** **** 6702" in line for line in lines)
        assert not any("1123456702" in line for line in lines)
        assert any("Payoneer" in line for line in lines)

    @pytest.mark.parametrize("kwargs", [
        {"name": ""}, {"name": "A", "email": "not-an-email"},
        {"name": "A", "iban": "12345"},
        {"name": "A", "payoneer_email": "bad@"},
    ])
    def test_freelancer_validation(self, kwargs):
        with pytest.raises(ValueError):
            Freelancer(**kwargs)

    def test_client_validation_and_display(self):
        with pytest.raises(ValueError):
            Client("")
        with pytest.raises(ValueError):
            Client("A", email="bad")
        assert Client("A", "Co").display_name == "A (Co)"
        assert Client("A").display_name == "A"


class TestInvoiceLifecycle:
    def test_totals_and_due_date(self, invoice):
        assert invoice.grand_total == Decimal("1000.00")
        assert invoice.due_date == date(2026, 1, 19)
        assert invoice.balance_due == Decimal("1000.00")

    def test_valid_transitions(self, freelancer, client):
        inv = make_invoice(freelancer, client, status=InvoiceStatus.DRAFT)
        inv.transition("sent")
        inv.transition("overdue")
        assert inv.status is InvoiceStatus.OVERDUE

    @pytest.mark.parametrize("start,target", [
        (InvoiceStatus.DRAFT, "paid"), (InvoiceStatus.DRAFT, "overdue"),
        (InvoiceStatus.PAID, "sent"), (InvoiceStatus.CANCELLED, "sent"),
        (InvoiceStatus.SENT, "draft"), (InvoiceStatus.SENT, "sent"),
    ])
    def test_invalid_transitions(self, freelancer, client, start, target):
        inv = make_invoice(freelancer, client, status=start)
        assert not inv.can_transition(target)
        with pytest.raises(ValueError, match="cannot move"):
            inv.transition(target)

    def test_cannot_mark_paid_with_balance(self, invoice):
        with pytest.raises(ValueError, match="balance"):
            invoice.transition("paid")

    def test_partial_then_full_payment(self, invoice):
        invoice.record_payment(Payment(Decimal("400"), date(2026, 1, 10)))
        assert invoice.amount_paid == Decimal("400.00")
        assert invoice.balance_due == Decimal("600.00")
        assert invoice.status is InvoiceStatus.SENT
        invoice.record_payment(Payment(Decimal("600"), date(2026, 1, 15)))
        assert invoice.status is InvoiceStatus.PAID
        assert invoice.balance_due == Decimal("0.00")

    def test_overpayment_rejected(self, invoice):
        with pytest.raises(ValueError, match="exceeds balance"):
            invoice.record_payment(Payment(Decimal("1000.01"), date(2026, 1, 10)))

    @pytest.mark.parametrize("status", [InvoiceStatus.DRAFT,
                                        InvoiceStatus.CANCELLED,
                                        InvoiceStatus.PAID])
    def test_payment_on_closed_invoice_rejected(self, freelancer, client, status):
        inv = make_invoice(freelancer, client, status=status)
        with pytest.raises(ValueError, match="cannot record"):
            inv.record_payment(Payment(Decimal("10"), date(2026, 1, 10)))

    def test_payment_before_issue_rejected(self, invoice):
        with pytest.raises(ValueError, match="before the issue"):
            invoice.record_payment(Payment(Decimal("10"), date(2026, 1, 1)))

    def test_effective_status_overdue(self, invoice):
        assert invoice.effective_status(date(2026, 1, 19)) is InvoiceStatus.SENT
        assert invoice.effective_status(date(2026, 1, 20)) is InvoiceStatus.OVERDUE
        assert invoice.is_overdue(date(2026, 2, 1))

    def test_paid_invoice_never_overdue(self, invoice):
        invoice.record_payment(Payment(Decimal("1000"), date(2026, 1, 15)))
        assert not invoice.is_overdue(date(2026, 3, 1))

    @pytest.mark.parametrize("overrides", [
        {"number": "BAD"}, {"items": []}, {"currency": "XYZ"},
        {"due_date": date(2026, 1, 1)}, {"discount_percent": Decimal("101")},
        {"status": "pending"},
    ])
    def test_invoice_validation(self, freelancer, client, overrides):
        with pytest.raises(ValueError):
            make_invoice(freelancer, client, **overrides)

    def test_line_item_validation(self):
        with pytest.raises(ValueError):
            LineItem("", Decimal("1"), Decimal("10"))
        with pytest.raises(ValueError):
            LineItem("x", Decimal("0"), Decimal("10"))
        with pytest.raises(ValueError):
            LineItem("x", Decimal("1"), Decimal("-1"))
        with pytest.raises(ValueError):
            LineItem("x", Decimal("1"), Decimal("10"), Decimal("101"))

    def test_payment_validation(self):
        with pytest.raises(ValueError):
            Payment(Decimal("0"), date(2026, 1, 10))
        with pytest.raises(ValueError):
            Payment(Decimal("-5"), date(2026, 1, 10))

    def test_to_dict_shape(self, invoice):
        data = invoice.to_dict(as_of=date(2026, 2, 1))
        assert data["status"] == "overdue"
        assert data["totals"]["grand_total"] == "1000.00"
        assert data["client"]["name"] == "Sarah Miller"
