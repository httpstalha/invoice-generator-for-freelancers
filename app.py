"""Streamlit dashboard: build an invoice, preview totals, download HTML."""
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

import streamlit as st  # noqa: E402

from invoicegen.analytics import summarize  # noqa: E402
from invoicegen.currency import CURRENCIES, DEFAULT_RATES  # noqa: E402
from invoicegen.models import Client, Invoice, InvoiceStatus, LineItem  # noqa: E402
from invoicegen.money import format_money  # noqa: E402
from invoicegen.overdue import overdue_invoices, reminder_message  # noqa: E402
from invoicegen.render import render_invoice_html  # noqa: E402
from invoicegen.sample import sample_freelancer, sample_invoices  # noqa: E402
from invoicegen.words import amount_in_words  # noqa: E402

st.set_page_config(page_title="Invoice Generator for Freelancers", layout="wide")
st.title("Invoice Generator for Freelancers")
st.caption("Offline invoicing with correct totals, withholding, currency "
           "conversion to PKR and payment follow-ups. Sample data is synthetic; "
           "tax percentages are configurable examples, not tax advice.")

tab_build, tab_sample, tab_analytics = st.tabs(
    ["Build invoice", "Sample invoices", "Analytics"])

with tab_build:
    col1, col2 = st.columns(2)
    with col1:
        client_name = st.text_input("Client name", "Sarah Miller")
        company = st.text_input("Company", "Bright Studio LLC")
        country = st.text_input("Client country", "United States")
        currency = st.selectbox("Currency", sorted(CURRENCIES), index=sorted(CURRENCIES).index("USD"))
        terms = st.selectbox("Payment terms", ["Due on receipt", "Net 7", "Net 14", "Net 30"])
    with col2:
        description = st.text_input("Description", "Website development (hours)")
        quantity = st.number_input("Quantity / hours", min_value=0.0, value=40.0)
        unit_price = st.number_input("Unit price", min_value=0.0, value=25.0)
        discount = st.number_input("Discount %", min_value=0.0, max_value=100.0, value=0.0)
        tax = st.number_input("Sales tax / VAT %", min_value=0.0, max_value=100.0, value=0.0)
        withholding = st.number_input("Withholding tax %", min_value=0.0, max_value=100.0, value=0.0)
    try:
        invoice = Invoice(
            number="INV-2026-0001", freelancer=sample_freelancer(),
            client=Client(client_name, company, country),
            items=[LineItem(description, Decimal(str(quantity)),
                            Decimal(str(unit_price)))],
            issue_date=date.today(), payment_terms=terms, currency=currency,
            discount_percent=Decimal(str(discount)),
            tax_percent=Decimal(str(tax)),
            withholding_percent=Decimal(str(withholding)),
            status=InvoiceStatus.SENT,
        )
        totals = invoice.totals()
        st.metric("Grand total", format_money(totals.grand_total, currency),
                  f"approx {format_money(DEFAULT_RATES.to_pkr(totals.grand_total, currency), 'PKR')}")
        st.write(f"**Amount in words:** {amount_in_words(totals.grand_total, currency)}")
        st.write(f"Due date: {invoice.due_date.isoformat()} ({terms})")
        html_text = render_invoice_html(invoice)
        st.download_button("Download printable HTML invoice", html_text,
                           file_name=f"{invoice.number}.html", mime="text/html")
        with st.expander("Preview"):
            st.components.v1.html(html_text, height=700, scrolling=True)
    except ValueError as exc:
        st.error(str(exc))

with tab_sample:
    as_of = st.date_input("Overdue as of", value=date(2026, 3, 31))
    rows = [{
        "number": inv.number, "client": inv.client.display_name,
        "currency": inv.currency, "total": str(inv.grand_total),
        "paid": str(inv.amount_paid), "balance": str(inv.balance_due),
        "status": inv.effective_status(as_of).value,
        "due": inv.due_date.isoformat(),
    } for inv in sample_invoices()]
    st.dataframe(rows, use_container_width=True)
    language = st.radio("Reminder language", ["en", "roman_urdu"], horizontal=True)
    for inv in overdue_invoices(sample_invoices(), as_of):
        st.info(reminder_message(inv, "plus_7", language))

with tab_analytics:
    summary = summarize(sample_invoices(), as_of=date(2026, 3, 31))
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Billed (PKR)", summary["total_billed_pkr"])
    c2.metric("Paid (PKR)", summary["total_paid_pkr"])
    c3.metric("Outstanding (PKR)", summary["outstanding_pkr"])
    c4.metric("Collection rate", f"{summary['collection_rate_percent']}%")
    st.subheader("By month")
    st.dataframe(summary["by_month"], use_container_width=True)
    st.subheader("Top clients")
    st.dataframe(summary["top_clients"], use_container_width=True)
