"""Offline CLI working on the synthetic sample data (or one quick invoice)."""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

from .analytics import summarize
from .currency import DEFAULT_RATES
from .models import Client, Invoice, InvoiceStatus, LineItem
from .money import format_money
from .overdue import days_overdue, late_fee, overdue_invoices, reminder_message
from .render import render_invoice_html
from .sample import sample_freelancer, sample_invoices
from .words import amount_in_words


def _parse_date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            f"date must be YYYY-MM-DD, got {value!r}") from exc


def _quick_invoice(args) -> Invoice:
    return Invoice(
        number=args.number,
        freelancer=sample_freelancer(),
        client=Client(args.client, company=args.company, country=args.country),
        items=[LineItem(args.description, Decimal(str(args.quantity)),
                        Decimal(str(args.unit_price)))],
        issue_date=args.issue_date,
        payment_terms=args.terms,
        currency=args.currency,
        discount_percent=Decimal(str(args.discount_percent)),
        tax_percent=Decimal(str(args.tax_percent)),
        withholding_percent=Decimal(str(args.withholding_percent)),
        status=InvoiceStatus.SENT,
    )


def _add_quick_args(parser) -> None:
    parser.add_argument("--number", default="INV-2026-0001")
    parser.add_argument("--client", default="Sample Client")
    parser.add_argument("--company", default="")
    parser.add_argument("--country", default="")
    parser.add_argument("--description", default="Freelance services")
    parser.add_argument("--quantity", type=float, default=1)
    parser.add_argument("--unit-price", type=float, default=500)
    parser.add_argument("--currency", default="USD")
    parser.add_argument("--issue-date", type=_parse_date, default=date(2026, 1, 5))
    parser.add_argument("--terms", default="Net 14")
    parser.add_argument("--discount-percent", type=float, default=0)
    parser.add_argument("--tax-percent", type=float, default=0)
    parser.add_argument("--withholding-percent", type=float, default=0)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="invoice-generator-for-freelancers",
        description="Offline invoice generator for freelancers (sample data).")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("demo", help="list the synthetic sample invoices")
    create = sub.add_parser("create", help="build one invoice and show totals")
    _add_quick_args(create)
    create.add_argument("--output", help="also write printable HTML to this path")
    totals = sub.add_parser("totals", help="preview totals for one invoice")
    _add_quick_args(totals)
    overdue = sub.add_parser("overdue", help="overdue sample invoices as of a date")
    overdue.add_argument("--as-of", type=_parse_date, default=date(2026, 3, 31))
    remind = sub.add_parser("remind", help="reminder messages for overdue invoices")
    remind.add_argument("--as-of", type=_parse_date, default=date(2026, 3, 31))
    remind.add_argument("--language", choices=["en", "roman_urdu"], default="en")
    remind.add_argument("--stage", default="plus_7")
    render = sub.add_parser("render", help="write a sample invoice as HTML")
    render.add_argument("--number", default="INV-2026-0001")
    render.add_argument("--output", default="invoice.html")
    sub.add_parser("analytics", help="billing analytics on sample data (PKR)")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "demo":
            for inv in sample_invoices():
                print(f"{inv.number}  {inv.client.display_name:<32} "
                      f"{format_money(inv.grand_total, inv.currency):>16}  "
                      f"paid {format_money(inv.amount_paid, inv.currency):>16}  "
                      f"{inv.status.value}")
        elif args.command in ("create", "totals"):
            invoice = _quick_invoice(args)
            totals = invoice.totals()
            print(f"Invoice {invoice.number} for {invoice.client.display_name}")
            print(f"Issue {invoice.issue_date}  Due {invoice.due_date} ({args.terms})")
            print(f"Subtotal: {format_money(totals.subtotal, invoice.currency)}")
            if totals.invoice_discount:
                print(f"Discount: -{format_money(totals.invoice_discount, invoice.currency)}")
            if totals.tax_amount:
                print(f"Sales tax: {format_money(totals.tax_amount, invoice.currency)}")
            if totals.withholding_amount:
                print("Withholding deducted: "
                      f"-{format_money(totals.withholding_amount, invoice.currency)}")
            print(f"Grand total: {format_money(totals.grand_total, invoice.currency)} "
                  f"(approx {format_money(DEFAULT_RATES.to_pkr(totals.grand_total, invoice.currency), 'PKR')})")
            print(f"Amount in words: {amount_in_words(totals.grand_total, invoice.currency)}")
            if args.command == "create" and args.output:
                Path(args.output).write_text(render_invoice_html(invoice), encoding="utf-8")
                print(f"HTML written to {args.output}")
        elif args.command == "overdue":
            rows = overdue_invoices(sample_invoices(), args.as_of)
            if not rows:
                print(f"No overdue invoices as of {args.as_of}.")
            for inv in rows:
                print(f"{inv.number}  {inv.client.display_name}  "
                      f"balance {format_money(inv.balance_due, inv.currency)}  "
                      f"{days_overdue(inv, args.as_of)} days overdue  "
                      f"late fee {format_money(late_fee(inv, args.as_of), inv.currency)}")
        elif args.command == "remind":
            rows = overdue_invoices(sample_invoices(), args.as_of)
            if not rows:
                print(f"No reminders due as of {args.as_of}.")
            for inv in rows:
                print(reminder_message(inv, args.stage, args.language))
        elif args.command == "render":
            match = [inv for inv in sample_invoices() if inv.number == args.number.upper()]
            if not match:
                print(f"sample invoice {args.number} not found", file=sys.stderr)
                return 1
            Path(args.output).write_text(render_invoice_html(match[0]), encoding="utf-8")
            print(f"HTML written to {args.output}")
        elif args.command == "analytics":
            print(json.dumps(summarize(sample_invoices(), as_of=date(2026, 3, 31)),
                             indent=2))
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
