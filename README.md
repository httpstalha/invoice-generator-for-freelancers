# Invoice Generator for Freelancers

[![CI](https://github.com/httpstalha/invoice-generator-for-freelancers/actions/workflows/ci.yml/badge.svg)](https://github.com/httpstalha/invoice-generator-for-freelancers/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.12-blue)
![License](https://img.shields.io/badge/license-MIT-green)

Pakistani freelancers on Upwork, Fiverr and direct-client work usually build
invoices in Word or Excel — and that is exactly where the money leaks: a
total typed by hand, a discount applied twice, withholding tax forgotten,
a USD amount converted at whatever rate someone remembered, and a payment
follow-up that never gets sent because writing the reminder feels awkward.

**Invoice Generator for Freelancers** does the boring parts correctly and
offline: Decimal money math with line and invoice discounts, sales tax/VAT
and withholding tax, multi-currency totals converted to PKR with manual
rates, amount-in-words, a proper draft → sent → paid/overdue/cancelled
lifecycle, partial payments, late fees with aging buckets, ready-to-paste
English and Roman Urdu payment reminders, recurring retainer invoices,
billing analytics, printable HTML invoices and CSV import/export — through
a FastAPI service, a Streamlit dashboard and a CLI.

> **Offline and private:** no external APIs, no live exchange-rate fetching
> and no real client data. The bundled sample freelancer, clients and
> amounts are synthetic. IBANs are only ever shown masked
> (`PK36 **** **** **** 6702`).

> **Not tax advice:** sales-tax and withholding percentages are configurable
> examples. Set them to whatever applies to your own situation, and confirm
> with a qualified tax consultant.

## Features

- **Invoices done properly** — freelancer profile (city, bank/IBAN masked,
  Payoneer/Wise), client (company, country, email), line items with per-line
  discounts, auto-generated sequential numbers (`INV-2026-0001` style, per
  year), payment terms (Due on receipt, Net 7/14/30 or custom) and a status
  lifecycle with enforced transitions.
- **Money math you can trust** — `Decimal` arithmetic end to end, documented
  rounding (ROUND_HALF_UP to 2 places at each step), percent *or* fixed
  invoice discount, sales tax/VAT added and withholding tax deducted on the
  taxable amount, partial payments with balance-due tracking, and clear
  errors for overpayment, negative quantities, discounts over 100% and
  due dates before issue dates.
- **Multi-currency** — USD, EUR, GBP, PKR, AED, SAR, CAD and AUD with a
  small editable manual rate table to PKR (the rate your bank or
  Payoneer/Wise actually gave you is the one that matters), cross-currency
  conversion via the PKR pivot, and PKR equivalents on invoices and in
  analytics. Rates are never fetched live.
- **Amount in words** — a from-scratch number-to-words engine, e.g.
  *One thousand two hundred fifty dollars only*, including minor units
  (cents, pence, paisa).
- **Overdue engine** — days overdue, pro-rated monthly late fee with a cap,
  aging buckets (current, 1–30, 31–60, 61–90, 90+), and a reminder schedule
  (before due, on due, +3, +7, +14) with WhatsApp/email-ready templates in
  English and Roman Urdu.
- **Recurring retainers** — weekly/monthly schedules with month-end clamping
  (31 Jan → 28 Feb → 31 Mar) that generate draft invoices with continuing
  numbers, including across a year boundary.
- **Analytics** — billed/paid/outstanding in PKR, collection rate, average
  time to pay, and breakdowns by month, client and currency with top clients.
- **Printable HTML invoices** — self-contained, inline CSS, print-friendly,
  with totals table, amount in words, masked payment instructions and
  notes/terms. All user text is HTML-escaped.
- **CSV import/export** — one row per line item grouped by invoice number,
  round-trip safe, with row-level errors reported together instead of
  crashing on the first bad row.
- **Three interfaces** — FastAPI, Streamlit and CLI, plus synthetic sample
  data and a deterministic offline evaluation.

## Money-math rules

1. Line gross = quantity × unit price; line discount comes off the line.
2. Subtotal = sum of net lines. Invoice discount is a percent of the
   subtotal *or* a fixed amount, never both, never more than the subtotal.
3. Taxable amount = subtotal − invoice discount. Sales tax/VAT is added and
   withholding tax is deducted, both computed on the taxable amount.
4. Grand total = taxable + tax − withholding. Every step is quantised to
   2 decimal places with ROUND_HALF_UP, so totals are reproducible by hand.

Example: PKR 150,000 with 5% withholding deducted is PKR 142,500; a
USD 1,000 invoice at a manual rate of 278.50 is PKR 278,500 for your books.

## Quick start

```bash
pip install -r requirements.txt
pip install -e .

# List the synthetic sample invoices
invoice-generator-for-freelancers demo

# Build one invoice and see correct totals + amount in words
invoice-generator-for-freelancers create --client "Sarah Miller" \
  --description "Website development (hours)" --quantity 40 --unit-price 25 \
  --output invoice.html

# Local client with withholding tax deducted
invoice-generator-for-freelancers totals --currency PKR \
  --unit-price 150000 --withholding-percent 5

# Who is overdue, and what to send them (English or Roman Urdu)
invoice-generator-for-freelancers overdue --as-of 2026-03-31
invoice-generator-for-freelancers remind --as-of 2026-03-31 --language roman_urdu

# Billing analytics on the sample set, converted to PKR
invoice-generator-for-freelancers analytics
```

Example output:

```text
Invoice INV-2026-0001 for Sarah Miller
Issue 2026-01-05  Due 2026-01-19 (Net 14)
Subtotal: USD 1,000.00
Grand total: USD 1,000.00 (approx PKR 278,500.00)
Amount in words: One thousand dollars only
```

## API

```bash
uvicorn invoicegen.api:app --reload
```

| Endpoint | Description |
| --- | --- |
| `GET /health` | Status, invoice count, disclaimer |
| `GET /currencies` | Supported currencies and manual PKR rates |
| `POST /totals/preview` | Totals, PKR equivalent and amount in words, without saving |
| `POST /invoices` | Create an invoice (number auto-generated if omitted) |
| `GET /invoices` | List invoices; filter by `status`, `client`, `as_of` |
| `GET /invoices/{number}` | One invoice with totals, payments and balance |
| `POST /invoices/{number}/payments` | Record a (partial) payment |
| `POST /invoices/{number}/status` | Move through the lifecycle (validated) |
| `GET /overdue?as_of=YYYY-MM-DD` | Overdue list, late fees and aging buckets |
| `GET /analytics` | Billed/paid/outstanding, collection rate, breakdowns |
| `GET /invoices/{number}/html` | Printable HTML invoice |

## Dashboard and Docker

```bash
streamlit run app.py            # build invoices, sample data, analytics
docker compose up --build       # API on :8000, dashboard on :8501
```

## Project structure

| Module | Responsibility |
| --- | --- |
| `src/invoicegen/models.py` | Freelancer, client, line items, payments, invoice lifecycle |
| `src/invoicegen/money.py` | Decimal totals, discount/tax/withholding order, rounding |
| `src/invoicegen/currency.py` | Supported currencies, manual PKR rate table |
| `src/invoicegen/words.py` | Number-to-words and amount-in-words |
| `src/invoicegen/numbering.py` | `INV-YYYY-NNNN` generation, parsing, duplicate checks |
| `src/invoicegen/overdue.py` | Late fees, aging buckets, reminder schedule and templates |
| `src/invoicegen/recurring.py` | Weekly/monthly retainer schedules and draft generation |
| `src/invoicegen/analytics.py` | Billed/paid/outstanding, collection rate, breakdowns |
| `src/invoicegen/render.py` | Printable self-contained HTML invoice |
| `src/invoicegen/dataio.py` | CSV import/export with row-level errors |
| `src/invoicegen/sample.py` | Synthetic sample freelancer, clients and invoices |
| `src/invoicegen/schemas.py` | Pydantic request schemas |
| `src/invoicegen/api.py` | FastAPI application (in-memory store) |
| `src/invoicegen/cli.py` | Command-line interface |

Sample CSVs live in `data/`; `scripts/check_data.py` validates them and
`eval/run_eval.py` runs deterministic, hand-checkable scenarios.

## Tests

```bash
python -m pytest -q
python eval/run_eval.py
```

The suite covers money-math edge cases, lifecycle transitions, payment
rules, number-to-words, currency conversion, late fees and aging, recurring
schedules, CSV round-trips and bad rows, HTML escaping, the API through
`TestClient`, and CLI smoke tests.

## Roadmap

- PDF export alongside the printable HTML
- Persistent storage (SQLite) behind the same API
- Per-client default terms, currency and withholding settings
- Reminder export as a ready-to-send message list

## License

MIT — see [LICENSE](LICENSE). Built by Muhammad Talha Mazhar.
