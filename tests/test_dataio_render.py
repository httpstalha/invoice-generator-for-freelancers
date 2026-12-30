from decimal import Decimal

import pytest

from invoicegen.dataio import (export_invoices_csv, export_summary_csv,
                               import_invoices_csv)
from invoicegen.models import Client, InvoiceStatus, LineItem
from invoicegen.render import render_invoice_html
from invoicegen.sample import sample_freelancer, sample_invoices
from conftest import make_invoice

HEADER = ("invoice_number,client_name,client_company,client_country,"
          "client_email,currency,issue_date,due_date,status,payment_terms,"
          "description,quantity,unit_price,line_discount_percent,"
          "discount_percent,discount_amount,tax_percent,"
          "withholding_percent,amount_paid,notes")


class TestCsv:
    def test_round_trip_sample(self):
        original = sample_invoices()
        text = export_invoices_csv(original)
        imported, errors = import_invoices_csv(text, sample_freelancer())
        assert errors == []
        assert [inv.number for inv in imported] == [inv.number for inv in original]
        for before, after in zip(original, imported):
            assert after.grand_total == before.grand_total
            assert after.amount_paid == before.amount_paid
            assert after.currency == before.currency
            assert len(after.items) == len(before.items)

    def test_export_has_header_and_rows(self):
        text = export_invoices_csv(sample_invoices())
        lines = text.strip().splitlines()
        assert lines[0].startswith("invoice_number,client_name")
        assert len(lines) == 1 + 9  # 8 invoices, one with 2 items

    def test_summary_csv(self):
        text = export_summary_csv(sample_invoices())
        assert "INV-2026-0001" in text and "1000.00" in text
        assert len(text.strip().splitlines()) == 9

    def test_bad_rows_reported_not_fatal(self):
        text = "\n".join([
            HEADER,
            "INV-2026-0001,Good Client,,,good@example.com,USD,2026-01-05,,sent,Net 14,Work,1,100,0,0,0,0,0,0,",
            "INV-2026-0002,Bad Qty,,,bad@example.com,USD,2026-01-05,,sent,Net 14,Work,-2,100,0,0,0,0,0,0,",
            "NOTANUMBER,Bad Number,,,x@example.com,USD,2026-01-05,,sent,Net 14,Work,1,100,0,0,0,0,0,0,",
            "INV-2026-0003,Bad Date,,,x@example.com,USD,05-01-2026,,sent,Net 14,Work,1,100,0,0,0,0,0,0,",
            "INV-2026-0004,Bad Currency,,,x@example.com,XYZ,2026-01-05,,sent,Net 14,Work,1,100,0,0,0,0,0,0,",
        ])
        invoices, errors = import_invoices_csv(text, sample_freelancer())
        assert [inv.number for inv in invoices] == ["INV-2026-0001"]
        assert len(errors) == 4
        assert all(e.startswith("row ") for e in errors)

    def test_missing_columns(self):
        invoices, errors = import_invoices_csv("a,b,c\n1,2,3", sample_freelancer())
        assert invoices == [] and "missing required column" in errors[0]

    def test_empty_csv(self):
        invoices, errors = import_invoices_csv("", sample_freelancer())
        assert invoices == [] and errors

    def test_multi_item_grouping_and_client_mismatch(self):
        text = "\n".join([
            HEADER,
            "INV-2026-0001,Client A,,,,USD,2026-01-05,,sent,Net 14,Logo,1,500,0,0,0,0,0,0,",
            "INV-2026-0001,Client A,,,,USD,2026-01-05,,sent,Net 14,Guide,1,250,0,0,0,0,0,0,",
            "INV-2026-0001,Other Client,,,,USD,2026-01-05,,sent,Net 14,Sneaky,1,999,0,0,0,0,0,0,",
        ])
        invoices, errors = import_invoices_csv(text, sample_freelancer())
        assert len(invoices) == 1
        assert invoices[0].grand_total == Decimal("750.00")
        assert len(errors) == 1 and "already belongs" in errors[0]

    def test_import_paid_invoice(self):
        text = "\n".join([
            HEADER,
            "INV-2026-0001,Client A,,,,USD,2026-01-05,2026-01-19,paid,Net 14,Work,1,100,0,0,0,0,0,100,",
        ])
        invoices, errors = import_invoices_csv(text, sample_freelancer())
        assert errors == []
        assert invoices[0].status is InvoiceStatus.PAID


class TestRender:
    def test_html_contains_key_parts(self, invoice):
        html_text = render_invoice_html(invoice)
        assert "INV-2026-0001" in html_text
        assert "Sarah Miller" in html_text
        assert "USD 1,000.00" in html_text
        assert "One thousand dollars only" in html_text
        assert "PK36 **** **** **** 6702" in html_text  # masked IBAN
        assert "1123456702" not in html_text
        assert "@media print" in html_text

    def test_html_escapes_user_text(self, freelancer):
        evil = Client("<script>alert(1)</script>", "A & B <Co>")
        inv = make_invoice(
            freelancer, evil,
            items=[LineItem("<img src=x onerror=alert(1)>", Decimal("1"), Decimal("10"))],
            notes="pay <b>now</b>")
        html_text = render_invoice_html(inv)
        assert "<script>alert(1)</script>" not in html_text
        assert "&lt;script&gt;" in html_text
        assert "<img src=x" not in html_text
        assert "A &amp; B" in html_text

    def test_html_tax_withholding_rows(self):
        inv = [i for i in sample_invoices() if i.number == "INV-2026-0003"][0]
        html_text = render_invoice_html(inv)
        assert "Withholding tax deducted (5%)" in html_text
        assert "Balance due" in html_text  # partially paid

    def test_html_pkr_equivalent_toggle(self, invoice):
        assert "PKR 278,500.00" in render_invoice_html(invoice)
        assert "Approximately" not in render_invoice_html(
            invoice, show_pkr_equivalent=False)

    def test_html_no_external_assets(self, invoice):
        html_text = render_invoice_html(invoice)
        assert "http://" not in html_text and "https://" not in html_text
        assert "<link" not in html_text

    @pytest.mark.parametrize("number", ["INV-2026-0001", "INV-2026-0008"])
    def test_sample_invoices_render(self, number):
        inv = [i for i in sample_invoices() if i.number == number][0]
        assert inv.number in render_invoice_html(inv)
