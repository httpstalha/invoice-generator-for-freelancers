"""Decimal money arithmetic for invoices.

Rounding rules (documented, deterministic):
- All money is ``Decimal``; floats are converted through ``str`` so binary
  float noise never enters a total.
- Every line gross, line discount, tax, withholding and total is quantised
  to 2 decimal places with ROUND_HALF_UP at the step where it is produced.
- Order of operations: line gross -> line discount -> subtotal ->
  invoice-level discount (percent *or* fixed) -> taxable amount ->
  sales tax/VAT added and withholding tax deducted, both computed on the
  taxable amount -> grand total.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

CENT = Decimal("0.01")
ZERO = Decimal("0.00")


def D(value) -> Decimal:
    """Convert int/str/Decimal (and float, via str) to Decimal safely."""
    if isinstance(value, Decimal):
        return value
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"not a valid amount: {value!r}") from exc


def q2(value) -> Decimal:
    """Quantise to 2 decimal places, ROUND_HALF_UP."""
    return D(value).quantize(CENT, rounding=ROUND_HALF_UP)


def check_percent(name: str, value) -> Decimal:
    pct = D(value)
    if pct < 0 or pct > 100:
        raise ValueError(f"{name} must be between 0 and 100, got {pct}")
    return pct


@dataclass(frozen=True)
class Totals:
    gross_subtotal: Decimal      # sum of qty * unit price, before line discounts
    line_discount_total: Decimal
    subtotal: Decimal            # after line discounts
    invoice_discount: Decimal
    taxable_amount: Decimal      # subtotal - invoice discount
    tax_amount: Decimal          # sales tax / VAT added
    withholding_amount: Decimal  # withholding tax deducted
    grand_total: Decimal

    def to_dict(self) -> dict:
        return {k: str(v) for k, v in self.__dict__.items()}


def line_amounts(quantity, unit_price, discount_percent=0) -> tuple[Decimal, Decimal, Decimal]:
    """Return (gross, discount, net) for one line item."""
    qty, price = D(quantity), D(unit_price)
    if qty <= 0:
        raise ValueError(f"quantity must be positive, got {qty}")
    if price < 0:
        raise ValueError(f"unit price must not be negative, got {price}")
    pct = check_percent("line discount percent", discount_percent)
    gross = q2(qty * price)
    discount = q2(gross * pct / Decimal("100"))
    return gross, discount, gross - discount


def compute_totals(items, *, discount_percent=0, discount_amount=0,
                   tax_percent=0, withholding_percent=0) -> Totals:
    """Compute invoice totals from line items (objects with qty/price/discount)."""
    items = list(items)
    if not items:
        raise ValueError("an invoice needs at least one line item")
    gross_total = ZERO
    line_discount_total = ZERO
    for item in items:
        gross, discount, _net = line_amounts(
            item.quantity, item.unit_price, item.discount_percent)
        gross_total += gross
        line_discount_total += discount
    subtotal = gross_total - line_discount_total

    pct = check_percent("discount percent", discount_percent)
    fixed = D(discount_amount)
    if fixed < 0:
        raise ValueError("discount amount must not be negative")
    if pct > 0 and fixed > 0:
        raise ValueError("use either a percent discount or a fixed discount, not both")
    invoice_discount = q2(subtotal * pct / Decimal("100")) if pct else q2(fixed)
    if invoice_discount > subtotal:
        raise ValueError("discount cannot exceed the subtotal")

    taxable = subtotal - invoice_discount
    tax_pct = check_percent("tax percent", tax_percent)
    wht_pct = check_percent("withholding percent", withholding_percent)
    tax_amount = q2(taxable * tax_pct / Decimal("100"))
    withholding_amount = q2(taxable * wht_pct / Decimal("100"))
    grand_total = taxable + tax_amount - withholding_amount
    if grand_total < 0:
        raise ValueError("grand total cannot be negative; check tax/withholding percents")
    return Totals(
        gross_subtotal=q2(gross_total),
        line_discount_total=q2(line_discount_total),
        subtotal=q2(subtotal),
        invoice_discount=q2(invoice_discount),
        taxable_amount=q2(taxable),
        tax_amount=tax_amount,
        withholding_amount=withholding_amount,
        grand_total=q2(grand_total),
    )


def format_money(amount, currency: str = "USD") -> str:
    """Format as e.g. ``USD 1,250.00`` (negative amounts keep their sign)."""
    value = q2(amount)
    sign = "-" if value < 0 else ""
    return f"{currency.upper()} {sign}{abs(value):,.2f}"
