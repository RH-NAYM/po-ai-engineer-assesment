import pytest

from app.normalize import parse_date, parse_number, parse_yen, to_invoice


@pytest.mark.parametrize("text, expected", [
    ("2026年1月7日", "2026-01-07"), ("2026/01/18", "2026-01-18"), ("令和8年2月5日", "2026-02-05"),
    ("令和元年12月1日", "2019-12-01"), ("R8.2.5", "2026-02-05"), ("２０２６年３月３１日", "2026-03-31"),
    ("2026年2月30日", None), ("3/15", None), ("", None),
])
def test_dates(text, expected):
    assert parse_date(text) == expected


@pytest.mark.parametrize("text, expected", [
    ("¥1,250", 1250), ("△ 30,000", -30000), ("▲500", -500), ("(500)", -500), ("１，２００円", 1200),
    ("1.5", 1.5), ("-", None), ("", None), (None, None), ("12O0", None), ("397.000", None),
])
def test_numbers(text, expected):
    assert parse_number(text) == expected


def test_yen_has_no_decimals():
    assert parse_yen("100.5") is None


def test_reading_to_invoice(reading):
    invoice = to_invoice(reading)
    assert (invoice.issue_date, invoice.lines[0].amount, invoice.total) == ("2026-02-05", -30000, -33000)
    assert invoice.lines[0].quantity is None and invoice.lines[0].tax_rate == 10


def test_two_rates_without_a_rate_on_the_line_stay_unknown(reading):
    reading.taxes = [*reading.taxes, reading.taxes[0].model_copy(update={"rate": "8%"})]
    assert to_invoice(reading).lines[0].tax_rate is None


def test_lump_sum_repeated_as_unit_price_is_dropped(reading):
    reading.lines[0].unit_price = "△ 30,000"
    assert to_invoice(reading).lines[0].unit_price is None
