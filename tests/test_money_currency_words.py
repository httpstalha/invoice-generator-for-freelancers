from decimal import Decimal

import pytest

from invoicegen.currency import ExchangeRates, get_currency, is_supported
from invoicegen.models import LineItem
from invoicegen.money import D, compute_totals, format_money, line_amounts, q2
from invoicegen.words import amount_in_words, number_to_words


def item(qty, price, discount=0):
    return LineItem("work", Decimal(str(qty)), Decimal(str(price)), Decimal(str(discount)))


class TestMoney:
    def test_simple_total(self):
        t = compute_totals([item(40, 25)])
        assert t.subtotal == Decimal("1000.00")
        assert t.grand_total == Decimal("1000.00")

    def test_line_discount(self):
        # 2 x 450 = 900, 10% off = 810
        t = compute_totals([item(2, 450, 10)])
        assert t.gross_subtotal == Decimal("900.00")
        assert t.line_discount_total == Decimal("90.00")
        assert t.grand_total == Decimal("810.00")

    def test_invoice_percent_discount(self):
        t = compute_totals([item(1, 500), item(1, 250)], discount_percent=10)
        assert t.subtotal == Decimal("750.00")
        assert t.invoice_discount == Decimal("75.00")
        assert t.grand_total == Decimal("675.00")

    def test_fixed_discount(self):
        t = compute_totals([item(1, 500)], discount_amount=50)
        assert t.grand_total == Decimal("450.00")

    def test_both_discounts_rejected(self):
        with pytest.raises(ValueError, match="either"):
            compute_totals([item(1, 500)], discount_percent=10, discount_amount=50)

    def test_fixed_discount_exceeds_subtotal(self):
        with pytest.raises(ValueError, match="exceed"):
            compute_totals([item(1, 100)], discount_amount=101)

    def test_sales_tax_added(self):
        # 80,000 + 16% = 92,800
        t = compute_totals([item(1, 80000)], tax_percent=16)
        assert t.tax_amount == Decimal("12800.00")
        assert t.grand_total == Decimal("92800.00")

    def test_withholding_deducted(self):
        # 150,000 - 5% WHT = 142,500
        t = compute_totals([item(1, 150000)], withholding_percent=5)
        assert t.withholding_amount == Decimal("7500.00")
        assert t.grand_total == Decimal("142500.00")

    def test_tax_and_withholding_on_taxable(self):
        # taxable 1,000; tax 10% = +100; WHT 5% = -50; total 1,050
        t = compute_totals([item(1, 1000)], tax_percent=10, withholding_percent=5)
        assert t.grand_total == Decimal("1050.00")

    def test_discount_before_tax(self):
        # 1,000 - 10% = 900 taxable; +10% tax = 990
        t = compute_totals([item(1, 1000)], discount_percent=10, tax_percent=10)
        assert t.taxable_amount == Decimal("900.00")
        assert t.grand_total == Decimal("990.00")

    def test_rounding_half_up(self):
        # 3 x 33.335 = 100.005 -> 100.01 (HALF_UP, not banker's)
        assert line_amounts(3, Decimal("33.335"))[0] == Decimal("100.01")
        assert q2("2.675") == Decimal("2.68")
        assert q2("2.674") == Decimal("2.67")

    def test_fractional_quantity(self):
        t = compute_totals([item("2.5", 40)])
        assert t.grand_total == Decimal("100.00")

    def test_zero_price_allowed(self):
        assert compute_totals([item(1, 0)]).grand_total == Decimal("0.00")

    @pytest.mark.parametrize("qty,price", [(0, 10), (-1, 10), (1, -5)])
    def test_bad_line_values(self, qty, price):
        with pytest.raises(ValueError):
            line_amounts(qty, price)

    @pytest.mark.parametrize("kwargs", [
        {"discount_percent": 101}, {"discount_percent": -1},
        {"tax_percent": 150}, {"withholding_percent": -0.5},
        {"discount_amount": -10},
    ])
    def test_bad_percents(self, kwargs):
        with pytest.raises(ValueError):
            compute_totals([item(1, 100)], **kwargs)

    def test_empty_items_rejected(self):
        with pytest.raises(ValueError, match="at least one"):
            compute_totals([])

    def test_float_input_no_binary_noise(self):
        assert D(0.1) + D(0.2) == Decimal("0.3")

    def test_bad_amount_string(self):
        with pytest.raises(ValueError):
            D("abc")

    def test_format_money(self):
        assert format_money(Decimal("1250"), "USD") == "USD 1,250.00"
        assert format_money(Decimal("-50"), "pkr") == "PKR -50.00"


class TestCurrency:
    def test_supported_codes(self):
        for code in ("USD", "EUR", "GBP", "PKR", "AED", "SAR"):
            assert is_supported(code)
        assert not is_supported("XYZ")

    def test_unknown_currency_raises(self):
        with pytest.raises(ValueError, match="unknown currency"):
            get_currency("XYZ")

    def test_to_pkr_default_rate(self):
        # 1,000 USD x 278.50 = 278,500 PKR
        assert ExchangeRates().to_pkr(1000, "USD") == Decimal("278500.00")

    def test_pkr_identity(self):
        assert ExchangeRates().to_pkr(5000, "PKR") == Decimal("5000.00")

    def test_override_rate(self):
        rates = ExchangeRates({"USD": Decimal("300")})
        assert rates.to_pkr(100, "USD") == Decimal("30000.00")

    def test_cross_conversion_via_pkr(self):
        # 100 USD = 27,850 PKR; / 301.20 = 92.46 EUR
        assert ExchangeRates().convert(100, "USD", "EUR") == Decimal("92.46")

    def test_same_currency_convert(self):
        assert ExchangeRates().convert("10.005", "USD", "USD") == Decimal("10.01")

    @pytest.mark.parametrize("overrides", [{"USD": 0}, {"USD": -5}, {"XYZ": 10}])
    def test_bad_overrides(self, overrides):
        with pytest.raises(ValueError):
            ExchangeRates(overrides)

    def test_table_lists_all(self):
        codes = {row["code"] for row in ExchangeRates().table()}
        assert {"USD", "PKR", "EUR", "GBP"} <= codes


class TestWords:
    @pytest.mark.parametrize("n,expected", [
        (0, "zero"), (1, "one"), (9, "nine"), (11, "eleven"), (19, "nineteen"),
        (20, "twenty"), (42, "forty-two"), (100, "one hundred"),
        (115, "one hundred fifteen"), (1000, "one thousand"),
        (1250, "one thousand two hundred fifty"),
        (100000, "one hundred thousand"),
        (1234567, "one million two hundred thirty-four thousand five hundred sixty-seven"),
        (1000000000, "one billion"),
    ])
    def test_number_to_words(self, n, expected):
        assert number_to_words(n) == expected

    @pytest.mark.parametrize("bad", [-1, 1.5, "10", True, 10**12])
    def test_number_to_words_rejects(self, bad):
        with pytest.raises(ValueError):
            number_to_words(bad)

    def test_amount_in_words_usd(self):
        assert amount_in_words(1250, "USD") == \
            "One thousand two hundred fifty dollars only"

    def test_amount_in_words_with_cents(self):
        assert amount_in_words(Decimal("1250.50"), "USD") == \
            "One thousand two hundred fifty dollars and fifty cents only"

    def test_amount_in_words_singular_and_pkr(self):
        assert amount_in_words(1, "PKR") == "One rupee only"
        assert amount_in_words(Decimal("142500"), "PKR") == \
            "One hundred forty-two thousand five hundred rupees only"

    def test_amount_in_words_zero_and_gbp_pence(self):
        assert amount_in_words(0, "EUR") == "Zero euros only"
        assert amount_in_words(Decimal("0.99"), "GBP") == \
            "Zero pounds and ninety-nine pence only"

    def test_amount_in_words_negative(self):
        with pytest.raises(ValueError):
            amount_in_words(-5, "USD")
