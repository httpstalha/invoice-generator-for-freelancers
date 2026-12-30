from datetime import date
from decimal import Decimal

import pytest

from invoicegen.analytics import summarize, top_clients
from invoicegen.models import InvoiceStatus, Payment
from invoicegen.overdue import (aging_bucket, aging_report, days_overdue,
                                due_reminders, late_fee, overdue_invoices,
                                reminder_message, reminder_schedule)
from invoicegen.recurring import generate_recurring_invoices, schedule_dates
from invoicegen.sample import sample_invoices
from conftest import make_invoice

AS_OF = date(2026, 3, 31)


class TestOverdue:
    def test_days_overdue(self, invoice):
        # due 2026-01-19
        assert days_overdue(invoice, date(2026, 1, 19)) == 0
        assert days_overdue(invoice, date(2026, 1, 29)) == 10

    def test_days_overdue_zero_when_paid_or_draft(self, freelancer, client, invoice):
        invoice.record_payment(Payment(Decimal("1000"), date(2026, 1, 15)))
        assert days_overdue(invoice, AS_OF) == 0
        draft = make_invoice(freelancer, client, status=InvoiceStatus.DRAFT)
        assert days_overdue(draft, AS_OF) == 0

    def test_late_fee_pro_rated(self, invoice):
        # 15 days overdue (due Jan 19 -> Feb 3): 1000 x 2% x 15/30 = 10.00
        assert late_fee(invoice, date(2026, 2, 3)) == Decimal("10.00")
        # exactly one month-ish (30 days): 20.00
        assert late_fee(invoice, date(2026, 2, 18)) == Decimal("20.00")

    def test_late_fee_capped(self, invoice):
        # a year overdue would be 24% uncapped; cap at 10% of balance = 100
        fee = late_fee(invoice, date(2027, 1, 19), cap_percent=Decimal("10"))
        assert fee == Decimal("100.00")

    def test_late_fee_zero_when_not_overdue_or_zero_rate(self, invoice):
        assert late_fee(invoice, date(2026, 1, 19)) == Decimal("0.00")
        assert late_fee(invoice, AS_OF, monthly_percent=0) == Decimal("0.00")
        with pytest.raises(ValueError):
            late_fee(invoice, AS_OF, monthly_percent=-1)

    def test_late_fee_on_balance_not_total(self, invoice):
        invoice.record_payment(Payment(Decimal("600"), date(2026, 1, 15)))
        # balance 400, 30 days: 400 x 2% = 8.00
        assert late_fee(invoice, date(2026, 2, 18)) == Decimal("8.00")

    @pytest.mark.parametrize("days,bucket", [
        (0, "current"), (1, "1-30"), (30, "1-30"), (31, "31-60"),
        (60, "31-60"), (61, "61-90"), (90, "61-90"), (91, "90+"), (400, "90+"),
    ])
    def test_aging_buckets(self, days, bucket):
        assert aging_bucket(days) == bucket

    def test_aging_report_sample(self):
        report = aging_report(sample_invoices(), AS_OF)
        # INV-0003 balance 42,500 (due Mar 5) + INV-0008 92,800 (due Mar 20),
        # both 1-30 days overdue on Mar 31 -> PKR 135,300 in that bucket
        assert report["1-30"]["amounts"]["PKR"] == "135300.00"
        total_count = sum(b["count"] for b in report.values())
        assert total_count == 4  # 0003, 0004, 0006, 0008 open

    def test_overdue_invoices_sorted(self):
        rows = overdue_invoices(sample_invoices(), AS_OF)
        numbers = [inv.number for inv in rows]
        assert numbers[0] == "INV-2026-0004"  # due Feb 24, most overdue
        assert "INV-2026-0001" not in numbers  # paid
        assert "INV-2026-0005" not in numbers  # draft

    def test_reminder_schedule(self, invoice):
        schedule = reminder_schedule(invoice)
        assert [r["stage"] for r in schedule] == [
            "before_due", "on_due", "plus_3", "plus_7", "plus_14"]
        assert schedule[0]["send_on"] == "2026-01-16"  # due Jan 19 minus 3
        assert schedule[-1]["send_on"] == "2026-02-02"

    def test_due_reminders(self, invoice):
        assert [r["stage"] for r in due_reminders(invoice, date(2026, 1, 16))] == ["before_due"]
        assert len(due_reminders(invoice, date(2026, 1, 26))) == 4
        invoice.record_payment(Payment(Decimal("1000"), date(2026, 1, 15)))
        assert due_reminders(invoice, AS_OF) == []

    def test_reminder_message_english(self, invoice):
        msg = reminder_message(invoice, "plus_7", "en")
        assert "INV-2026-0001" in msg and "USD 1,000.00" in msg
        assert "2026-01-19" in msg and "Sarah Miller" in msg

    def test_reminder_message_roman_urdu(self, invoice):
        msg = reminder_message(invoice, "plus_14", "roman_urdu")
        assert "Assalam o alaikum" in msg and "overdue" in msg
        assert all(ord(ch) < 0x600 or ord(ch) > 0x6FF for ch in msg)  # no Urdu script

    @pytest.mark.parametrize("stage,lang", [("plus_30", "en"), ("plus_7", "french")])
    def test_reminder_message_bad_args(self, invoice, stage, lang):
        with pytest.raises(ValueError):
            reminder_message(invoice, stage, lang)


class TestRecurring:
    def test_weekly_schedule(self):
        assert schedule_dates(date(2026, 1, 5), "weekly", 3) == [
            date(2026, 1, 5), date(2026, 1, 12), date(2026, 1, 19)]

    def test_monthly_schedule_clamps_month_end(self):
        assert schedule_dates(date(2026, 1, 31), "monthly", 4) == [
            date(2026, 1, 31), date(2026, 2, 28), date(2026, 3, 31),
            date(2026, 4, 30)]

    def test_monthly_across_year(self):
        assert schedule_dates(date(2026, 11, 15), "monthly", 3) == [
            date(2026, 11, 15), date(2026, 12, 15), date(2027, 1, 15)]

    @pytest.mark.parametrize("freq,count", [("daily", 3), ("monthly", 0),
                                            ("weekly", 61)])
    def test_schedule_rejects(self, freq, count):
        with pytest.raises(ValueError):
            schedule_dates(date(2026, 1, 5), freq, count)

    def test_generate_recurring_invoices(self, invoice):
        generated = generate_recurring_invoices(
            invoice, start=date(2026, 4, 1), frequency="monthly", count=3,
            existing_numbers=["INV-2026-0008"])
        assert [inv.number for inv in generated] == [
            "INV-2026-0009", "INV-2026-0010", "INV-2026-0011"]
        assert all(inv.status is InvoiceStatus.DRAFT for inv in generated)
        assert all(inv.grand_total == Decimal("1000.00") for inv in generated)
        assert generated[0].due_date == date(2026, 4, 15)  # Net 14

    def test_recurring_year_rollover_numbering(self, invoice):
        generated = generate_recurring_invoices(
            invoice, start=date(2026, 12, 1), frequency="monthly", count=2,
            existing_numbers=["INV-2026-0012"])
        assert [inv.number for inv in generated] == [
            "INV-2026-0013", "INV-2027-0001"]

    def test_recurring_does_not_mutate_template(self, invoice):
        generated = generate_recurring_invoices(
            invoice, start=date(2026, 4, 1), count=1)
        generated[0].items[0].description = "changed"
        assert invoice.items[0].description != "changed"


class TestAnalytics:
    def test_sample_summary_counts(self):
        summary = summarize(sample_invoices(), as_of=AS_OF)
        assert summary["invoice_count"] == 8
        assert summary["billed_count"] == 6  # draft + cancelled excluded
        assert summary["overdue_count"] == 4

    def test_sample_billed_pkr_hand_checked(self):
        # 0001 1000 USD=278,500; 0002 1200 GBP=425,700; 0003 142,500 PKR;
        # 0004 810 EUR=243,972; 0006 675 USD=187,987.50; 0008 92,800 PKR
        summary = summarize(sample_invoices())
        assert summary["total_billed_pkr"] == "1371459.50"

    def test_sample_paid_and_outstanding(self):
        # paid: 278,500 + 425,700 + 100,000 = 804,200
        summary = summarize(sample_invoices())
        assert summary["total_paid_pkr"] == "804200.00"
        assert summary["outstanding_pkr"] == "567259.50"
        assert 58.0 < summary["collection_rate_percent"] < 59.0

    def test_average_days_to_pay(self):
        # 0001: Jan 5 -> Jan 15 = 10; 0002: Jan 12 -> Jan 26 = 14; avg 12
        assert summarize(sample_invoices())["average_days_to_pay"] == 12.0

    def test_by_month_and_currency(self):
        summary = summarize(sample_invoices())
        assert summary["by_month"]["2026-01"]["count"] == 2
        assert summary["by_currency"]["USD"]["billed"] == "1675.00"
        assert summary["by_currency"]["PKR"]["count"] == 2

    def test_top_clients(self):
        top = top_clients(sample_invoices(), limit=2)
        assert top[0]["client"].startswith("Sarah Miller")
        assert top[0]["invoice_count"] == 2
        with pytest.raises(ValueError):
            top_clients(sample_invoices(), limit=0)

    def test_empty_analytics(self):
        summary = summarize([])
        assert summary["total_billed_pkr"] == "0.00"
        assert summary["collection_rate_percent"] == 0.0
        assert summary["average_days_to_pay"] is None
