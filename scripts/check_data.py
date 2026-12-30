"""Validate the sample CSVs in data/ import cleanly with no row errors."""
from __future__ import annotations

import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from invoicegen.dataio import import_invoices_csv  # noqa: E402
from invoicegen.sample import sample_freelancer  # noqa: E402


def main() -> int:
    invoices_path = ROOT / "data" / "sample_invoices.csv"
    invoices, errors = import_invoices_csv(
        invoices_path.read_text(encoding="utf-8"), sample_freelancer())
    for error in errors:
        print(f"ERROR {invoices_path.name}: {error}")
    print(f"{invoices_path.name}: {len(invoices)} invoices, {len(errors)} errors")

    clients_path = ROOT / "data" / "sample_clients.csv"
    with clients_path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    bad = [r for r in rows if not r.get("name") or "@" not in (r.get("email") or "")]
    for row in bad:
        print(f"ERROR {clients_path.name}: bad client row {row}")
    print(f"{clients_path.name}: {len(rows)} clients, {len(bad)} errors")
    return 1 if errors or bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
