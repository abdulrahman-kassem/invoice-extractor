from datetime import date
from decimal import Decimal

import pytest

from app.normalize import clean_line, parse_amount, parse_date, to_ascii_digits


def test_arabic_indic_digits_converted():
    assert to_ascii_digits("١٢٣٤٥") == "12345"
    assert to_ascii_digits("۱۲۳") == "123"


def test_amount_with_thousands_separator():
    assert parse_amount("1,234.56") == Decimal("1234.56")


def test_amount_with_arabic_decimal_separator():
    assert parse_amount("١٢٣٤٫٥٦") == Decimal("1234.56")


def test_amount_negative_in_parentheses():
    assert parse_amount("(120.00)") == Decimal("-120.00")


def test_amount_with_currency_prefix():
    assert parse_amount("EGP 90") == Decimal("90.00")


def test_amount_keeps_two_decimals():
    assert parse_amount("140") == Decimal("140.00")


def test_amount_that_is_not_a_number():
    assert parse_amount("n/a") is None
    assert parse_amount(None) is None


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("2026-03-14", date(2026, 3, 14)),
        ("2026/03/14", date(2026, 3, 14)),
        ("14/03/2026", date(2026, 3, 14)),
        ("20/3/26", date(2026, 3, 20)),
        ("14 March 2026", date(2026, 3, 14)),
        ("March 14, 2026", date(2026, 3, 14)),
        ("١٤ مارس ٢٠٢٦", date(2026, 3, 14)),
        ("date: 01/02/2026 (net 30)", date(2026, 2, 1)),
    ],
)
def test_parse_date_formats(raw, expected):
    assert parse_date(raw) == expected


def test_impossible_date_returns_none():
    assert parse_date("31/02/2026") is None


def test_text_that_is_not_a_date():
    assert parse_date("see attached") is None
    assert parse_date(None) is None


def test_clean_line_strips_tatweel_and_non_breaking_space():
    assert clean_line("مـوعـد\u00a0الزيارة") == "موعد الزيارة"


def test_clean_line_preserves_column_spacing():
    assert clean_line("Item          Qty") == "Item          Qty"
