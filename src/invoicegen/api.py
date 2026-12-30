"""FastAPI application. In-memory store; fully offline, no external calls."""
from __future__ import annotations

import os
from datetime import date

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse

from .analytics import summarize
from .currency import DEFAULT_RATES
from .models import Invoice
from .numbering import check_unique, next_invoice_number
from .overdue import aging_report, days_overdue, late_fee, overdue_invoices
from .render import render_invoice_html
from .sample import sample_invoices
from .schemas import InvoiceIn, PaymentIn, StatusIn
from .words import amount_in_words

DISCLAIMER = ("Tax and withholding percentages are configurable examples, "
              "not tax advice. Exchange rates are manual example values, "
              "not live market rates.")


def create_app(seed: bool = True) -> FastAPI:
    app = FastAPI(title=os.environ.get("INVOICEGEN_PROJECT_NAME",
                                       "Invoice Generator for Freelancers"),
                  version="0.1.0")
    store: dict[str, Invoice] = {}
    if seed:
        for invoice in sample_invoices():
            store[invoice.number] = invoice
    app.state.store = store

    def get_invoice(number: str) -> Invoice:
        invoice = store.get(number.strip().upper())
        if invoice is None:
            raise HTTPException(status_code=404, detail=f"invoice {number} not found")
        return invoice

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok", "invoices": len(store), "disclaimer": DISCLAIMER}

    @app.get("/currencies")
    def currencies() -> dict:
        return {"currencies": DEFAULT_RATES.table(), "note": DISCLAIMER}

    @app.post("/totals/preview")
    def totals_preview(payload: InvoiceIn) -> dict:
        try:
            number = payload.number or next_invoice_number(
                store.keys(), payload.issue_date.year)
            invoice = payload.to_invoice(number)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        totals = invoice.totals()
        return {
            "number": invoice.number,
            "currency": invoice.currency,
            "due_date": invoice.due_date.isoformat(),
            "totals": totals.to_dict(),
            "grand_total_pkr": str(DEFAULT_RATES.to_pkr(
                totals.grand_total, invoice.currency)),
            "amount_in_words": amount_in_words(totals.grand_total, invoice.currency),
        }

    @app.post("/invoices", status_code=201)
    def create_invoice(payload: InvoiceIn) -> dict:
        try:
            number = payload.number or next_invoice_number(
                store.keys(), payload.issue_date.year)
            check_unique(number, store.keys())
            invoice = payload.to_invoice(number)
        except ValueError as exc:
            status = 409 if "duplicate" in str(exc) else 422
            raise HTTPException(status_code=status, detail=str(exc)) from exc
        store[invoice.number] = invoice
        return invoice.to_dict()

    @app.get("/invoices")
    def list_invoices(status: str | None = None, client: str | None = None,
                      as_of: date | None = None) -> dict:
        invoices = sorted(store.values(), key=lambda inv: inv.number)
        if status:
            invoices = [inv for inv in invoices
                        if (inv.effective_status(as_of).value if as_of
                            else inv.status.value) == status.lower()]
        if client:
            invoices = [inv for inv in invoices
                        if client.lower() in inv.client.display_name.lower()]
        return {"count": len(invoices),
                "invoices": [inv.to_dict(as_of=as_of) for inv in invoices]}

    @app.get("/invoices/{number}")
    def read_invoice(number: str, as_of: date | None = None) -> dict:
        return get_invoice(number).to_dict(as_of=as_of)

    @app.post("/invoices/{number}/payments")
    def record_payment(number: str, payload: PaymentIn) -> dict:
        invoice = get_invoice(number)
        try:
            invoice.record_payment(payload.to_model())
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return invoice.to_dict()

    @app.post("/invoices/{number}/status")
    def change_status(number: str, payload: StatusIn) -> dict:
        invoice = get_invoice(number)
        try:
            invoice.transition(payload.status)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return invoice.to_dict()

    @app.get("/overdue")
    def overdue(as_of: date = Query(...)) -> dict:
        result = []
        for inv in overdue_invoices(store.values(), as_of):
            result.append({
                "number": inv.number, "client": inv.client.display_name,
                "currency": inv.currency, "balance_due": str(inv.balance_due),
                "due_date": inv.due_date.isoformat(),
                "days_overdue": days_overdue(inv, as_of),
                "late_fee": str(late_fee(inv, as_of)),
            })
        return {"as_of": as_of.isoformat(), "count": len(result),
                "overdue": result, "aging": aging_report(store.values(), as_of)}

    @app.get("/analytics")
    def analytics(as_of: date | None = None) -> dict:
        return summarize(store.values(), as_of=as_of)

    @app.get("/invoices/{number}/html", response_class=HTMLResponse)
    def invoice_html(number: str, as_of: date | None = None) -> str:
        return render_invoice_html(get_invoice(number), as_of=as_of)

    return app


app = create_app()
