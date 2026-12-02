"""Rule-based field extraction from invoice text.

The parser is line oriented: invoice text is mostly "label: value" lines plus a
table of line items. Table columns are detected by two or more spaces, a tab or
a pipe, which covers the fixed-width text that comes out of PDF extraction and
out of most ERP exports.
"""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal

from .models import Invoice, LineItem
from .normalize import clean, parse_amount, parse_date

_CELL_SPLIT = re.compile(r"\s*\|\s*|\s{2,}")
_LETTERS = re.compile(r"[A-Za-z\u0600-\u06FF]")
_ROW_INDEX = re.compile(r"^\d{1,3}$")

INVOICE_NUMBER = (
    r"(?:invoice|bill|receipt)\s*(?:no\.?|number|#)\s*[:#]?\s*([A-Za-z0-9][A-Za-z0-9\-/_.]*)"
    r"|(?:فاتورة|إيصال|ايصال)\s*(?:رقم)?\s*[:：]?\s*([A-Za-z0-9][A-Za-z0-9\-/_.]*)"
    r"|رقم\s*(?:الفاتورة|الإيصال|الايصال)\s*[:：]?\s*([A-Za-z0-9][A-Za-z0-9\-/_.]*)"
)

ISSUE_DATE = r"(?:invoice\s*date|date\s*of\s*issue|issued(?:\s*on)?|تاريخ\s*الفاتورة|تاريخ\s*(?:الإصدار|الاصدار)|التاريخ)"
DUE_DATE = r"(?:due\s*date|payment\s*due|due\s*on|تاريخ\s*(?:الاستحقاق|الدفع|السداد))"

SUBTOTAL = (
    r"(?:sub\s*-?\s*total|net\s*(?:amount|total)|total\s*(?:before|excl\.?|excluding)\s*(?:tax|vat)"
    r"|المجموع\s*الفرعي|(?:الإجمالي|الاجمالي)\s*(?:قبل|بدون)\s*الضريبة|الصافي)"
)
TAX = r"(?:\bvat\b|\btax\b|ضريبة(?:\s*القيمة\s*المضافة)?)\s*(?:\(?\s*\d{1,2}(?:\.\d+)?\s*%\s*\)?)?"
TOTAL = (
    r"(?:grand\s*total|total(?:\s*(?:amount|due|payable))?|amount\s*due|balance\s*due"
    r"|(?:الإجمالي|الاجمالي)|المجموع\s*الكلي|(?:إجمالي|اجمالي)\s*المبلغ|المبلغ\s*المستحق|المجموع)"
)

VENDOR = (
    r"(?:vendor|seller|merchant|supplier|company|from"
    r"|اسم\s*(?:الشركة|المورد|البائع|المتجر)|البائع|المورد|الشركة)"
)

CURRENCY_CODES = ("EGP", "USD", "SAR", "AED", "EUR", "GBP", "KWD", "QAR", "JOD", "MAD", "OMR", "BHD")
CURRENCY_SYMBOLS = (
    ("ج.م", "EGP"), ("ر.س", "SAR"), ("د.إ", "AED"), ("درهم", "AED"),
    ("ريال", "SAR"), ("جنيه", "EGP"), ("دولار", "USD"),
    ("$", "USD"), ("€", "EUR"), ("£", "GBP"),
)

_AMOUNT_START = re.compile(r"^(?:[A-Z]{3}\s*)?[-+(\d$\u20ac\u00a3]")
_TAX_LINE = r"^\s*(?:\bvat\b|\btax\b|ضريبة)"

_TOTAL_WORDS = re.compile(
    r"\b(sub\s*-?total|total|vat|tax|balance|amount\s*due)\b"
    r"|المجموع|الإجمالي|الاجمالي|الضريبة|ضريبة|المستحق|الصافي",
    re.IGNORECASE,
)


def _lines(text: str) -> list[str]:
    return clean(text).split("\n")


def _first_group(pattern: str, lines: list[str]) -> str | None:
    regex = re.compile(pattern, re.IGNORECASE)
    for line in lines:
        match = regex.search(line)
        if match:
            for group in match.groups():
                if group:
                    return group.strip()
    return None


def _amount_after(pattern: str, lines: list[str], skip: tuple[str, ...] = ()) -> tuple[Decimal | None, str | None]:
    """Find the first line matching ``pattern`` and parse the money value after it."""
    regex = re.compile(pattern + r"\s*[:：]?\s*(.+)$", re.IGNORECASE)
    skips = [re.compile(skip_pattern, re.IGNORECASE) for skip_pattern in skip]
    for line in lines:
        if any(skip_regex.search(line) for skip_regex in skips):
            continue
        match = regex.search(line)
        if not match:
            continue
        raw_value = match.group(1).strip()
        # "VAT 14%: 140.00" leaves "14%: 140.00" here; drop the rate.
        raw_value = re.sub(r"^\(?\s*\d{1,2}(?:\.\d+)?\s*%\s*\)?\s*[:：]?\s*", "", raw_value)
        # A label match is only a money value when a number actually follows it;
        # this keeps "VAT No: 100-234-567" from being read as a tax amount.
        if not _AMOUNT_START.match(raw_value):
            continue
        value = parse_amount(raw_value)
        if value is not None:
            return value, line.strip()
    return None, None


def _date_after(pattern: str, lines: list[str], skip: tuple[str, ...] = ()) -> date | None:
    regex = re.compile(pattern + r"\s*[:：]?\s*(.+)$", re.IGNORECASE)
    skips = [re.compile(skip_pattern, re.IGNORECASE) for skip_pattern in skip]
    for line in lines:
        if any(skip_regex.search(line) for skip_regex in skips):
            continue
        match = regex.search(line)
        if not match:
            continue
        value = parse_date(match.group(1))
        if value is not None:
            return value
    return None


def detect_currency(text: str) -> str | None:
    for code in CURRENCY_CODES:
        if re.search(rf"\b{code}\b", text, re.IGNORECASE):
            return code
    for symbol, code in CURRENCY_SYMBOLS:
        if symbol in text:
            return code
    return None


def detect_vendor(lines: list[str]) -> str | None:
    """Use a vendor label when there is one, otherwise the first plausible name line."""
    labelled = _first_group(VENDOR + r"\s*[:：]\s*(.+)$", lines)
    if labelled:
        return labelled
    for line in lines:
        stripped = line.strip()
        if len(stripped) < 3 or ":" in stripped or "：" in stripped:
            continue
        if not _LETTERS.search(stripped):
            continue
        return stripped
    return None


def extract_line_items(lines: list[str]) -> list[LineItem]:
    items: list[LineItem] = []
    for line in lines:
        stripped = line.strip()
        if len(stripped) < 4:
            continue
        cells = [cell.strip() for cell in _CELL_SPLIT.split(stripped) if cell.strip()]
        if len(cells) < 2:
            continue
        if _TOTAL_WORDS.search(cells[0]):
            continue
        if len(cells) >= 3 and _ROW_INDEX.match(cells[0]):
            cells = cells[1:]
        description = cells[0]
        if not _LETTERS.search(description) or ":" in description:
            continue

        numbers = []
        for cell in cells[1:]:
            value = parse_amount(cell)
            if value is None:
                numbers = []
                break
            numbers.append(value)
        if not numbers:
            continue

        quantity = unit_price = None
        if len(numbers) >= 3:
            quantity, unit_price = numbers[0], numbers[1]
        elif len(numbers) == 2:
            unit_price = numbers[0]
        items.append(
            LineItem(
                description=description,
                quantity=quantity,
                unit_price=unit_price,
                amount=numbers[-1],
            )
        )
    return items


def extract_fields(text: str) -> Invoice:
    """Extract every field the rules can find. Checks are added later."""
    lines = _lines(text)
    cleaned = "\n".join(lines)

    subtotal, _ = _amount_after(SUBTOTAL, lines)
    tax, _ = _amount_after(TAX, lines)
    total, _ = _amount_after(TOTAL, lines, skip=(SUBTOTAL, _TAX_LINE))

    return Invoice(
        vendor=detect_vendor(lines),
        invoice_number=_first_group(INVOICE_NUMBER, lines),
        issue_date=_date_after(ISSUE_DATE, lines, skip=(DUE_DATE,)),
        due_date=_date_after(DUE_DATE, lines),
        currency=detect_currency(cleaned),
        line_items=extract_line_items(lines),
        subtotal=subtotal,
        tax_amount=tax,
        total=total,
    )
