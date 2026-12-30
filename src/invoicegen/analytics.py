"""Billing analytics, converted to PKR with manual rates.

Definitions (documented): *billed* counts sent/overdue/paid invoices
(drafts and cancelled are excluded); *paid* is money actually recorded;
*outstanding* is billed minus paid; collection rate is paid / billed.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date
from decimal import Decimal

from .currency import DEFAULT_RATES, ExchangeRates
from .models import InvoiceStatus
from .money import q2
from .overdue import aging_report, overdue_invoices

_BILLED = (InvoiceStatus.SENT, InvoiceStatus.OVERDUE, InvoiceStatus.PAID)


def _billed(invoices):
    return [inv for inv in invoices if inv.status in _BILLED]


def summarize(invoices, *, rates: ExchangeRates = DEFAULT_RATES,
              as_of: date | None = None) -> dict:
    invoices = list(invoices)
    billed = _billed(invoices)
    total_billed = sum((rates.to_pkr(inv.grand_total, inv.currency) for inv in billed),
                       Decimal("0"))
    total_paid = sum((rates.to_pkr(inv.amount_paid, inv.currency) for inv in billed),
                     Decimal("0"))
    outstanding = q2(total_billed - total_paid)
    collection_rate = (float(q2(total_paid / total_billed * 100))
                       if total_billed > 0 else 0.0)

    pay_days = []
    for inv in billed:
        if inv.status is InvoiceStatus.PAID and inv.payments:
            last = max(p.paid_on for p in inv.payments)
            pay_days.append((last - inv.issue_date).days)
    avg_days_to_pay = round(sum(pay_days) / len(pay_days), 1) if pay_days else None

    by_month: dict[str, dict] = defaultdict(
        lambda: {"billed_pkr": Decimal("0"), "paid_pkr": Decimal("0"), "count": 0})
    by_client: dict[str, dict] = defaultdict(
        lambda: {"billed_pkr": Decimal("0"), "paid_pkr": Decimal("0"), "count": 0})
    by_currency: dict[str, dict] = defaultdict(
        lambda: {"billed": Decimal("0"), "paid": Decimal("0"),
                  "billed_pkr": Decimal("0"), "count": 0})
    for inv in billed:
        billed_pkr = rates.to_pkr(inv.grand_total, inv.currency)
        paid_pkr = rates.to_pkr(inv.amount_paid, inv.currency)
        month = by_month[inv.issue_date.strftime("%Y-%m")]
        month["billed_pkr"] += billed_pkr
        month["paid_pkr"] += paid_pkr
        month["count"] += 1
        client = by_client[inv.client.display_name]
        client["billed_pkr"] += billed_pkr
        client["paid_pkr"] += paid_pkr
        client["count"] += 1
        cur = by_currency[inv.currency]
        cur["billed"] += inv.grand_total
        cur["paid"] += inv.amount_paid
        cur["billed_pkr"] += billed_pkr
        cur["count"] += 1

    def clean(group: dict) -> dict:
        return {k: {kk: (str(q2(vv)) if isinstance(vv, Decimal) else vv)
                    for kk, vv in sorted(v.items())}
                for k, v in sorted(group.items())}

    result = {
        "invoice_count": len(invoices),
        "billed_count": len(billed),
        "total_billed_pkr": str(q2(total_billed)),
        "total_paid_pkr": str(q2(total_paid)),
        "outstanding_pkr": str(outstanding),
        "collection_rate_percent": collection_rate,
        "average_days_to_pay": avg_days_to_pay,
        "by_month": clean(by_month),
        "by_client": clean(by_client),
        "by_currency": clean(by_currency),
        "top_clients": top_clients(invoices, rates=rates),
    }
    if as_of is not None:
        result["aging"] = aging_report(invoices, as_of)
        result["overdue_count"] = len(overdue_invoices(invoices, as_of))
    return result


def top_clients(invoices, *, rates: ExchangeRates = DEFAULT_RATES,
                limit: int = 5) -> list[dict]:
    if limit < 1:
        raise ValueError("limit must be at least 1")
    totals: dict[str, Decimal] = defaultdict(lambda: Decimal("0"))
    counts: dict[str, int] = defaultdict(int)
    for inv in _billed(list(invoices)):
        totals[inv.client.display_name] += rates.to_pkr(inv.grand_total, inv.currency)
        counts[inv.client.display_name] += 1
    ranked = sorted(totals.items(), key=lambda kv: kv[1], reverse=True)[:limit]
    return [{"client": name, "billed_pkr": str(q2(amount)),
             "invoice_count": counts[name]} for name, amount in ranked]
