import pytest
from fastapi.testclient import TestClient

from invoicegen.api import create_app
from invoicegen.cli import main

PAYLOAD = {
    "freelancer": {"name": "Ali Raza (sample)", "email": "ali.raza@example.com",
                   "city": "Bahawalpur"},
    "client": {"name": "Sarah Miller", "company": "Bright Studio LLC",
               "country": "United States", "email": "sarah@example.com"},
    "items": [{"description": "Website development (hours)", "quantity": "40",
               "unit_price": "25"}],
    "issue_date": "2026-01-05",
    "payment_terms": "Net 14",
    "currency": "USD",
    "status": "sent",
}


@pytest.fixture
def client():
    return TestClient(create_app(seed=False))


@pytest.fixture
def seeded():
    return TestClient(create_app(seed=True))


class TestApi:
    def test_health(self, seeded):
        body = seeded.get("/health").json()
        assert body["status"] == "ok" and body["invoices"] == 8
        assert "not tax advice" in body["disclaimer"]

    def test_currencies(self, client):
        codes = {c["code"] for c in client.get("/currencies").json()["currencies"]}
        assert {"USD", "PKR", "EUR", "GBP"} <= codes

    def test_create_auto_number(self, client):
        response = client.post("/invoices", json=PAYLOAD)
        assert response.status_code == 201
        body = response.json()
        assert body["number"] == "INV-2026-0001"
        assert body["due_date"] == "2026-01-19"
        assert body["totals"]["grand_total"] == "1000.00"

    def test_create_duplicate_conflict(self, client):
        client.post("/invoices", json={**PAYLOAD, "number": "INV-2026-0001"})
        response = client.post("/invoices", json={**PAYLOAD, "number": "INV-2026-0001"})
        assert response.status_code == 409

    def test_create_invalid_rejected(self, client):
        bad = {**PAYLOAD, "currency": "XYZ"}
        assert client.post("/invoices", json=bad).status_code == 422
        bad_items = {**PAYLOAD, "items": [{"description": "x", "quantity": "-1",
                                           "unit_price": "10"}]}
        assert client.post("/invoices", json=bad_items).status_code == 422

    def test_totals_preview(self, client):
        body = client.post("/totals/preview", json={
            **PAYLOAD, "discount_percent": "10", "withholding_percent": "5"}).json()
        # 1000 - 10% = 900 taxable; -5% WHT = 855
        assert body["totals"]["grand_total"] == "855.00"
        assert body["amount_in_words"] == "Eight hundred fifty-five dollars only"
        assert body["grand_total_pkr"] == "238117.50"

    def test_list_and_filter(self, seeded):
        assert seeded.get("/invoices").json()["count"] == 8
        paid = seeded.get("/invoices", params={"status": "paid"}).json()
        assert paid["count"] == 2
        sarah = seeded.get("/invoices", params={"client": "sarah"}).json()
        assert sarah["count"] == 2

    def test_get_missing_404(self, client):
        assert client.get("/invoices/INV-2026-9999").status_code == 404

    def test_record_payment_flow(self, client):
        client.post("/invoices", json=PAYLOAD)
        body = client.post("/invoices/INV-2026-0001/payments", json={
            "amount": "400", "paid_on": "2026-01-10", "method": "wise"}).json()
        assert body["balance_due"] == "600.00" and body["status"] == "sent"
        body = client.post("/invoices/INV-2026-0001/payments", json={
            "amount": "600", "paid_on": "2026-01-15"}).json()
        assert body["status"] == "paid" and body["balance_due"] == "0.00"

    def test_overpayment_422(self, client):
        client.post("/invoices", json=PAYLOAD)
        response = client.post("/invoices/INV-2026-0001/payments", json={
            "amount": "1001", "paid_on": "2026-01-10"})
        assert response.status_code == 422

    def test_status_transition_endpoint(self, client):
        client.post("/invoices", json={**PAYLOAD, "status": "draft"})
        ok = client.post("/invoices/INV-2026-0001/status", json={"status": "sent"})
        assert ok.json()["status"] == "sent"
        bad = client.post("/invoices/INV-2026-0001/status", json={"status": "draft"})
        assert bad.status_code == 422

    def test_overdue_endpoint(self, seeded):
        body = seeded.get("/overdue", params={"as_of": "2026-03-31"}).json()
        assert body["count"] == 4
        first = body["overdue"][0]
        assert first["number"] == "INV-2026-0004"
        assert first["days_overdue"] == 35
        assert "aging" in body

    def test_analytics_endpoint(self, seeded):
        body = seeded.get("/analytics", params={"as_of": "2026-03-31"}).json()
        assert body["total_billed_pkr"] == "1371459.50"
        assert body["overdue_count"] == 4

    def test_html_endpoint(self, seeded):
        response = seeded.get("/invoices/INV-2026-0001/html")
        assert response.status_code == 200
        assert "text/html" in response.headers["content-type"]
        assert "INV-2026-0001" in response.text


class TestCli:
    def test_demo(self, capsys):
        assert main(["demo"]) == 0
        out = capsys.readouterr().out
        assert "INV-2026-0001" in out and "INV-2026-0008" in out

    def test_create_totals(self, capsys):
        assert main(["create", "--quantity", "40", "--unit-price", "25"]) == 0
        out = capsys.readouterr().out
        assert "Grand total: USD 1,000.00" in out
        assert "One thousand dollars only" in out

    def test_totals_with_withholding(self, capsys):
        assert main(["totals", "--currency", "PKR", "--unit-price", "150000",
                     "--withholding-percent", "5"]) == 0
        assert "PKR 142,500.00" in capsys.readouterr().out

    def test_create_writes_html(self, tmp_path, capsys):
        target = tmp_path / "inv.html"
        assert main(["create", "--output", str(target)]) == 0
        assert "INV-2026-0001" in target.read_text(encoding="utf-8")

    def test_overdue_and_remind(self, capsys):
        assert main(["overdue", "--as-of", "2026-03-31"]) == 0
        assert "INV-2026-0004" in capsys.readouterr().out
        assert main(["remind", "--as-of", "2026-03-31",
                     "--language", "roman_urdu"]) == 0
        assert "Assalam o alaikum" in capsys.readouterr().out

    def test_render_sample(self, tmp_path):
        target = tmp_path / "sample.html"
        assert main(["render", "--number", "INV-2026-0003",
                     "--output", str(target)]) == 0
        assert "Withholding" in target.read_text(encoding="utf-8")

    def test_render_missing_returns_1(self, tmp_path):
        assert main(["render", "--number", "INV-2026-9999",
                     "--output", str(tmp_path / "x.html")]) == 1

    def test_analytics_cli(self, capsys):
        assert main(["analytics"]) == 0
        assert "total_billed_pkr" in capsys.readouterr().out

    def test_bad_currency_returns_1(self, capsys):
        assert main(["create", "--currency", "XYZ"]) == 1
        assert "error:" in capsys.readouterr().err
