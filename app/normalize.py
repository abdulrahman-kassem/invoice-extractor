"""Digit, amount and date parsing for Arabic and English invoice text.

Invoices mix Arabic-Indic digits (١٢٣), Arabic decimal separators (٫), thousands
separators, currency symbols and several date layouts. Everything in this module
takes a raw string and returns a typed value or None, never an exception.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import date
from decimal import Decimal, InvalidOperation

_CENT = Decimal("0.01")

_ARABIC_INDIC = {ord(a): ord(b) for a, b in zip("٠١٢٣٤٥٦٧٨٩", "0123456789")}
_EXTENDED_ARABIC_INDIC = {ord(a): ord(b) for a, b in zip("۰۱۲۳۴۵۶۷۸۹", "0123456789")}
_LETTER_FOLD = {"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ى": "ي", "ة": "ه"}

_NUMBER = re.compile(r"-?\d[\d,]*(?:\.\d+)?")
_MONTH_NAMES = {
    "january": 1, "jan": 1,
    "february": 2, "feb": 2,
    "march": 3, "mar": 3,
    "april": 4, "apr": 4,
    "may": 5,
    "june": 6, "jun": 6,
    "july": 7, "jul": 7,
    "august": 8, "aug": 8,
    "september": 9, "sep": 9, "sept": 9,
    "october": 10, "oct": 10,
    "november": 11, "nov": 11,
    "december": 12, "dec": 12,
    # Arabic month names, in their normalised spelling (see normalise_arabic).
    "يناير": 1, "فبراير": 2, "مارس": 3, "ابريل": 4, "مايو": 5, "يونيو": 6,
    "يوليو": 7, "اغسطس": 8, "سبتمبر": 9, "اكتوبر": 10, "نوفمبر": 11, "ديسمبر": 12,
}


def to_ascii_digits(text: str) -> str:
    """Convert Arabic-Indic and extended Arabic-Indic digits to 0-9."""
    return text.translate(_ARABIC_INDIC).translate(_EXTENDED_ARABIC_INDIC)


def normalise_arabic(text: str) -> str:
    """Fold Arabic letter variants so month names and labels compare reliably."""
    return "".join(_LETTER_FOLD.get(ch, ch) for ch in text)


def clean_line(line: str) -> str:
    """Normalise one line of invoice text without changing its meaning."""
    line = unicodedata.normalize("NFKC", line)
    line = line.replace("\u0640", "")            # tatweel
    line = line.replace("\u066b", ".")           # Arabic decimal separator
    line = line.replace("\u066c", ",")           # Arabic thousands separator
    line = line.replace("\u00a0", " ")           # non-breaking space
    line = line.replace("،", ",")                # Arabic comma
    line = to_ascii_digits(line)
    # Tabs become four spaces so a tab-separated table also splits on the
    # "two or more spaces" column rule used by the line-item parser.
    line = line.replace("\t", "    ")
    return line.rstrip()


def clean(text: str) -> str:
    """Normalise a whole document, keeping line structure."""
    return "\n".join(clean_line(line) for line in text.replace("\r\n", "\n").split("\n"))


def parse_amount(raw: str | None) -> Decimal | None:
    """Parse a money value from a messy cell: '1,234.56', '١٢٣٤٫٥٦', '(120.00)', 'EGP 90'."""
    if raw is None:
        return None
    text = to_ascii_digits(unicodedata.normalize("NFKC", str(raw)))
    text = text.replace("\u066b", ".").replace("\u00a0", " ")
    negative = text.strip().startswith("(") and text.strip().endswith(")")
    match = _NUMBER.search(text.replace(" ", ""))
    if not match:
        return None
    token = match.group(0).replace(",", "")
    try:
        value = Decimal(token)
    except InvalidOperation:
        return None
    if negative:
        value = -value
    try:
        return value.quantize(_CENT)
    except InvalidOperation:  # pragma: no cover - defensive
        return None


def parse_date(raw: str | None) -> date | None:
    """Parse a date written as 2026-03-14, 14/03/2026, 14 March 2026 or ١٤ مارس ٢٠٢٦."""
    if raw is None:
        return None
    text = to_ascii_digits(unicodedata.normalize("NFKC", raw)).strip()
    if not text:
        return None

    # Numeric layouts. Day-first is the default because that is what Egyptian
    # and most Gulf invoices use; ISO (yyyy-mm-dd) is detected first.
    numeric = re.search(r"\b(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})\b", text)
    if numeric:
        year, month, day = (int(part) for part in numeric.groups())
        return _safe_date(year, month, day)

    numeric = re.search(r"\b(\d{1,2})[-/.](\d{1,2})[-/.](\d{2,4})\b", text)
    if numeric:
        day, month, year = (int(part) for part in numeric.groups())
        if year < 100:
            year += 2000
        return _safe_date(year, month, day)

    # Month-name layouts: "14 March 2026" and "March 14, 2026".
    folded = normalise_arabic(text.lower())
    day_first = re.search(r"(\d{1,2})\s+([^\W\d_]+)\.?\s+(\d{4})", folded)
    if day_first:
        day, month_name, year = day_first.groups()
        month = _MONTH_NAMES.get(month_name)
        if month:
            return _safe_date(int(year), month, int(day))

    month_first = re.search(r"([^\W\d_]+)\.?\s+(\d{1,2}),?\s+(\d{4})", folded)
    if month_first:
        month_name, day, year = month_first.groups()
        month = _MONTH_NAMES.get(month_name)
        if month:
            return _safe_date(int(year), month, int(day))

    return None


def _safe_date(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None
