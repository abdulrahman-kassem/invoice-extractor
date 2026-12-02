from decimal import Decimal
from pathlib import Path

from app.service import extract

SAMPLES = Path(__file__).resolve().parent.parent / "samples"


def load(name: str) -> str:
    return (SAMPLES / name).read_text(encoding="utf-8")


def test_english_invoice_fields():
    invoice = extract(load("invoice_01_en.txt"))
    assert invoice.vendor == "NILE CARE CLINIC"
    assert invoice.invoice_number == "INV-2026-0417"
    assert invoice.issue_date.isoformat() == "2026-03-14"
    assert invoice.due_date.isoformat() == "2026-04-13"
    assert invoice.currency == "EGP"
    assert len(invoice.line_items) == 3
    assert invoice.subtotal == Decimal("1000.00")
    assert invoice.tax_amount == Decimal("140.00")
    assert invoice.total == Decimal("1140.00")
    assert invoice.needs_review is False
    assert invoice.confidence == 1.0


def test_arabic_invoice_with_arabic_indic_digits():
    invoice = extract(load("invoice_02_ar.txt"))
    assert invoice.vendor == "عيادة النيل للرعاية الصحية"
    assert invoice.invoice_number == "INV-2026-0512"
    assert invoice.issue_date.isoformat() == "2026-03-20"
    assert invoice.due_date.isoformat() == "2026-04-19"
    assert [item.description for item in invoice.line_items] == [
        "استشارة عامة",
        "تحليل دم شامل",
        "أشعة صدر",
    ]
    assert invoice.total == Decimal("1083.00")
    assert invoice.needs_review is False


def test_line_quantity_and_unit_price_are_kept_apart():
    invoice = extract(load("invoice_01_en.txt"))
    first = invoice.line_items[0]
    assert first.quantity == Decimal("2.00")
    assert first.unit_price == Decimal("250.00")
    assert first.amount == Decimal("500.00")


def test_mismatched_totals_are_flagged_with_a_reason():
    invoice = extract(load("invoice_03_mismatch.txt"))
    assert invoice.needs_review is True
    failed = [check.name for check in invoice.checks if not check.passed]
    assert failed == ["totals_reconcile"]
    detail = next(check.detail for check in invoice.checks if check.name == "totals_reconcile")
    assert "318.15" in detail
    assert "400.00" in detail


def test_vat_registration_number_is_not_read_as_tax():
    invoice = extract(load("invoice_01_en.txt"))
    assert invoice.tax_amount == Decimal("140.00")


def test_total_rows_are_not_line_items():
    invoice = extract(load("invoice_01_en.txt"))
    descriptions = [item.description.lower() for item in invoice.line_items]
    assert not any("total" in description or "vat" in description for description in descriptions)


def test_vendor_falls_back_to_the_first_name_line():
    invoice = extract("ACME TRADING LLC\nInvoice No: X-1\nCurrency: USD\nTotal: 10.00")
    assert invoice.vendor == "ACME TRADING LLC"
    assert invoice.invoice_number == "X-1"


def test_unparseable_text_is_flagged_not_crashed():
    invoice = extract("this document has no numbers in it at all")
    assert invoice.needs_review is True
    assert invoice.total is None
    assert invoice.line_items == []


def test_use_llm_without_a_key_keeps_the_rule_output():
    invoice = extract(load("invoice_01_en.txt"), use_llm=True)
    assert invoice.extracted_with == "rules"
    assert invoice.total == Decimal("1140.00")
