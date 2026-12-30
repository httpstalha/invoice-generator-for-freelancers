"""CSV import/export of invoices (one row per line item, grouped by number).

Import never crashes on a bad row: it collects ``row N: <reason>`` errors and
imports every valid invoice, so a freelancer fixing a spreadsheet sees all
problems at once.
"""
from __future__ import annotations

import csv
import io
from datetime import date
from decimal import Decimal

from .models import Client, Freelancer, Invoice, InvoiceStatus, LineItem, Payment

COLUMNS = [
    "invoice_number", "client_name", "client_company", "client_country",
    "client_email", "currency", "issue_date", "due_date", "status",
    "payment_terms", "description", "quantity", "unit_price",
    "line_discount_percent", "discount_percent", "discount_amount",
    "tax_percent", "withholding_percent", "amount_paid", "notes",
]


def export_invoices_csv(invoices) -> str:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=COLUMNS)
    writer.writeheader()
    for inv in invoices:
        for item in inv.items:
            writer.writerow({
                "invoice_number": inv.number,
                "client_name": inv.client.name,
                "client_company": inv.client.company,
                "client_country": inv.client.country,
                "client_email": inv.client.email,
                "currency": inv.currency,
                "issue_date": inv.issue_date.isoformat(),
                "due_date": inv.due_date.isoformat(),
                "status": inv.status.value,
                "payment_terms": inv.payment_terms,
                "description": item.description,
                "quantity": str(item.quantity),
                "unit_price": str(item.unit_price),
                "line_discount_percent": str(item.discount_percent),
                "discount_percent": str(inv.discount_percent),
                "discount_amount": str(inv.discount_amount),
                "tax_percent": str(inv.tax_percent),
                "withholding_percent": str(inv.withholding_percent),
                "amount_paid": str(inv.amount_paid),
                "notes": inv.notes,
            })
    return buffer.getvalue()


def export_summary_csv(invoices) -> str:
    """One row per invoice with totals — handy for a monthly sheet."""
    buffer = io.StringIO()
    fields = ["invoice_number", "client", "currency", "issue_date", "due_date",
              "status", "grand_total", "amount_paid", "balance_due"]
    writer = csv.DictWriter(buffer, fieldnames=fields)
    writer.writeheader()
    for inv in invoices:
        writer.writerow({
            "invoice_number": inv.number, "client": inv.client.display_name,
            "currency": inv.currency, "issue_date": inv.issue_date.isoformat(),
            "due_date": inv.due_date.isoformat(), "status": inv.status.value,
            "grand_total": str(inv.grand_total),
            "amount_paid": str(inv.amount_paid),
            "balance_due": str(inv.balance_due),
        })
    return buffer.getvalue()


def _parse_date(value: str, field: str) -> date:
    try:
        return date.fromisoformat(str(value).strip())
    except ValueError as exc:
        raise ValueError(f"{field} must be YYYY-MM-DD, got {value!r}") from exc


def import_invoices_csv(text: str, freelancer: Freelancer) -> tuple[list[Invoice], list[str]]:
    """Parse CSV text. Returns (invoices, row-level errors)."""
    reader = csv.DictReader(io.StringIO(text))
    if reader.fieldnames is None:
        return [], ["row 1: empty CSV (no header)"]
    missing = [c for c in ("invoice_number", "client_name", "description",
                           "quantity", "unit_price", "issue_date")
               if c not in reader.fieldnames]
    if missing:
        return [], [f"row 1: missing required column(s): {', '.join(missing)}"]

    groups: dict[str, dict] = {}
    order: list[str] = []
    errors: list[str] = []
    for lineno, row in enumerate(reader, start=2):
        try:
            number = str(row.get("invoice_number") or "").strip().upper()
            if not number:
                raise ValueError("invoice_number is empty")
            item = LineItem(
                description=str(row.get("description") or "").strip(),
                quantity=Decimal(str(row.get("quantity") or "").strip()),
                unit_price=Decimal(str(row.get("unit_price") or "").strip()),
                discount_percent=Decimal(str(row.get("line_discount_percent") or "0").strip() or "0"),
            )
            header = {
                "client": Client(
                    name=str(row.get("client_name") or "").strip(),
                    company=str(row.get("client_company") or "").strip(),
                    country=str(row.get("client_country") or "").strip(),
                    email=str(row.get("client_email") or "").strip(),
                ),
                "currency": str(row.get("currency") or "USD").strip(),
                "issue_date": _parse_date(row.get("issue_date") or "", "issue_date"),
                "due_date": (_parse_date(row["due_date"], "due_date")
                             if str(row.get("due_date") or "").strip() else None),
                "status": str(row.get("status") or "draft").strip(),
                "payment_terms": str(row.get("payment_terms") or "Net 14").strip(),
                "discount_percent": Decimal(str(row.get("discount_percent") or "0").strip() or "0"),
                "discount_amount": Decimal(str(row.get("discount_amount") or "0").strip() or "0"),
                "tax_percent": Decimal(str(row.get("tax_percent") or "0").strip() or "0"),
                "withholding_percent": Decimal(str(row.get("withholding_percent") or "0").strip() or "0"),
                "amount_paid": Decimal(str(row.get("amount_paid") or "0").strip() or "0"),
                "notes": str(row.get("notes") or "").strip(),
            }
        except Exception as exc:  # row-level: report and keep going
            errors.append(f"row {lineno}: {exc}")
            continue
        if number not in groups:
            groups[number] = {**header, "items": [], "first_row": lineno}
            order.append(number)
        elif groups[number]["client"].name != header["client"].name:
            errors.append(
                f"row {lineno}: invoice {number} already belongs to client "
                f"{groups[number]['client'].name!r}, not {header['client'].name!r}")
            continue
        groups[number]["items"].append(item)

    invoices: list[Invoice] = []
    for number in order:
        group = groups[number]
        try:
            status = group.pop("status")
            amount_paid = group.pop("amount_paid")
            first_row = group.pop("first_row")
            items = group.pop("items")
            # Build as sent when money was recorded, then settle the status,
            # because a paid invoice cannot be constructed unpaid via the API.
            invoice = Invoice(
                number=number, freelancer=freelancer, items=items,
                status=InvoiceStatus.SENT if amount_paid > 0 else status,
                **group,
            )
            if amount_paid > 0:
                invoice.record_payment(Payment(
                    amount=amount_paid, paid_on=invoice.due_date,
                    method="imported", note="Imported from CSV"))
                if invoice.status is not InvoiceStatus.PAID and status == "paid":
                    raise ValueError(
                        f"status is paid but amount_paid {amount_paid} does not "
                        f"cover the total {invoice.grand_total}")
            invoices.append(invoice)
        except Exception as exc:
            errors.append(f"row {group.get('first_row', first_row)}: invoice {number}: {exc}")
    return invoices, errors
