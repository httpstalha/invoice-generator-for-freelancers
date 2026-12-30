"""Printable, self-contained HTML invoice rendering (inline CSS, no assets).

All user-supplied text is HTML-escaped before it reaches the page.
"""
from __future__ import annotations

import html
from datetime import date

from .currency import DEFAULT_RATES, ExchangeRates
from .models import Invoice
from .money import format_money
from .words import amount_in_words

_CSS = """
body{font-family:Arial,Helvetica,sans-serif;color:#1f2937;margin:40px}
.invoice{max-width:800px;margin:auto;border:1px solid #e5e7eb;padding:36px}
h1{margin:0;font-size:30px;letter-spacing:1px}
.muted{color:#6b7280}.badge{display:inline-block;padding:2px 10px;border-radius:12px;
background:#eef2ff;color:#3730a3;font-size:12px;text-transform:uppercase}
table{width:100%;border-collapse:collapse;margin:20px 0}
th,td{padding:9px 10px;border-bottom:1px solid #e5e7eb;text-align:left}
th{background:#f9fafb}.num{text-align:right}
.totals{width:320px;margin-left:auto}.totals td{border:none;padding:5px 10px}
.grand{font-weight:bold;font-size:17px;border-top:2px solid #111827!important}
.words{font-style:italic;background:#f9fafb;padding:12px}
.cols{display:flex;justify-content:space-between;gap:24px}
@media print{body{margin:0}.invoice{border:none}}
"""


def _esc(value) -> str:
    return html.escape(str(value or ""), quote=True)


def render_invoice_html(invoice: Invoice, *, rates: ExchangeRates = DEFAULT_RATES,
                        as_of: date | None = None, show_pkr_equivalent: bool = True) -> str:
    totals = invoice.totals()
    status = invoice.effective_status(as_of).value if as_of else invoice.status.value
    cur = invoice.currency

    item_rows = "".join(
        "<tr>"
        f"<td>{_esc(item.description)}</td>"
        f"<td class='num'>{_esc(item.quantity)}</td>"
        f"<td class='num'>{_esc(format_money(item.unit_price, cur))}</td>"
        f"<td class='num'>{_esc(item.discount_percent)}%</td>"
        f"<td class='num'>{_esc(format_money(item.line_total, cur))}</td>"
        "</tr>"
        for item in invoice.items
    )

    def total_row(label, amount, css=""):
        return (f"<tr class='{css}'><td>{_esc(label)}</td>"
                f"<td class='num'>{_esc(format_money(amount, cur))}</td></tr>")

    rows = [total_row("Subtotal", totals.subtotal)]
    if totals.invoice_discount:
        rows.append(total_row("Discount", -totals.invoice_discount))
    if totals.tax_amount:
        rows.append(total_row(f"Sales tax / VAT ({invoice.tax_percent}%)", totals.tax_amount))
    if totals.withholding_amount:
        rows.append(total_row(
            f"Withholding tax deducted ({invoice.withholding_percent}%)",
            -totals.withholding_amount))
    rows.append(total_row("Grand total", totals.grand_total, "grand"))
    if invoice.amount_paid:
        rows.append(total_row("Amount paid", -invoice.amount_paid))
        rows.append(total_row("Balance due", invoice.balance_due, "grand"))

    pkr_line = ""
    if show_pkr_equivalent and cur != "PKR":
        pkr_line = (f"<p class='muted'>Approximately "
                    f"{_esc(format_money(rates.to_pkr(totals.grand_total, cur), 'PKR'))} "
                    f"at a manual rate of {_esc(rates.rate_to_pkr(cur))} PKR/{cur} "
                    "(for reference only).</p>")

    instructions = "".join(
        f"<li>{_esc(line)}</li>" for line in invoice.freelancer.payment_instructions())
    notes = f"<p><strong>Notes:</strong> {_esc(invoice.notes)}</p>" if invoice.notes else ""
    terms = (f"<p><strong>Terms:</strong> {_esc(invoice.terms_text)}</p>"
             if invoice.terms_text else "")

    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>Invoice {_esc(invoice.number)}</title><style>{_CSS}</style></head>
<body><div class="invoice">
<div class="cols"><div><h1>INVOICE</h1>
<p><strong>{_esc(invoice.freelancer.name)}</strong><br>
{_esc(invoice.freelancer.city)}{", " + _esc(invoice.freelancer.country) if invoice.freelancer.city else ""}<br>
<span class="muted">{_esc(invoice.freelancer.email)}</span></p></div>
<div><p><strong>{_esc(invoice.number)}</strong> <span class="badge">{_esc(status)}</span><br>
Issue date: {_esc(invoice.issue_date.isoformat())}<br>
Due date: {_esc(invoice.due_date.isoformat())} ({_esc(invoice.payment_terms)})<br>
Currency: {_esc(cur)}</p></div></div>
<p><strong>Billed to</strong><br>{_esc(invoice.client.name)}
{f"<br>{_esc(invoice.client.company)}" if invoice.client.company else ""}
{f"<br>{_esc(invoice.client.country)}" if invoice.client.country else ""}
{f"<br><span class='muted'>{_esc(invoice.client.email)}</span>" if invoice.client.email else ""}</p>
<table><thead><tr><th>Description</th><th class="num">Qty</th>
<th class="num">Unit price</th><th class="num">Discount</th>
<th class="num">Amount</th></tr></thead><tbody>{item_rows}</tbody></table>
<table class="totals">{''.join(rows)}</table>
<p class="words">Amount in words: {_esc(amount_in_words(totals.grand_total, cur))}</p>
{pkr_line}
{f"<p><strong>Payment instructions</strong></p><ul>{instructions}</ul>" if instructions else ""}
{notes}{terms}
<p class="muted">Thank you for your business.</p>
</div></body></html>"""
