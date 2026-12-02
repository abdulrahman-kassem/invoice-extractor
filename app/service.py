"""Extraction pipeline: rules, optional LLM gap filling, then validation."""

from __future__ import annotations

from decimal import Decimal

from .config import settings as default_settings
from .llm import LLMError, extract_with_llm
from .models import Invoice, LineItem
from .normalize import parse_amount, parse_date
from .rules import extract_fields
from .validate import run_checks


def extract(text: str, use_llm: bool = False, settings=None) -> Invoice:
    """Turn invoice text into a validated ``Invoice``."""
    settings = settings or default_settings
    invoice = extract_fields(text)
    extracted_with = "rules"

    if use_llm and settings.llm_enabled:
        try:
            invoice = _merge(invoice, extract_with_llm(text, settings))
            extracted_with = "rules+llm"
        except LLMError:
            # Keep the rule-based record; the response still says "rules".
            pass

    checks = run_checks(invoice)
    passed = sum(1 for check in checks if check.passed)
    return invoice.model_copy(
        update={
            "checks": checks,
            "confidence": round(passed / len(checks), 2) if checks else 0.0,
            "needs_review": any(not check.passed for check in checks),
            "extracted_with": extracted_with,
        }
    )


def _merge(invoice: Invoice, data: dict) -> Invoice:
    """Fill only the fields the rules left empty."""
    updates: dict = {}

    for field in ("vendor", "invoice_number", "currency"):
        value = data.get(field)
        if getattr(invoice, field) is None and isinstance(value, str) and value.strip():
            updates[field] = value.strip()

    for field in ("issue_date", "due_date"):
        if getattr(invoice, field) is None:
            value = data.get(field)
            parsed = parse_date(value) if isinstance(value, str) else None
            if parsed:
                updates[field] = parsed

    for field in ("subtotal", "tax_amount", "total"):
        if getattr(invoice, field) is None:
            value = _amount(data.get(field))
            if value is not None:
                updates[field] = value

    if not invoice.line_items and isinstance(data.get("line_items"), list):
        items = []
        for raw in data["line_items"]:
            if not isinstance(raw, dict):
                continue
            amount = _amount(raw.get("amount"))
            description = raw.get("description")
            if amount is None or not isinstance(description, str) or not description.strip():
                continue
            items.append(
                LineItem(
                    description=description.strip(),
                    quantity=_amount(raw.get("quantity")),
                    unit_price=_amount(raw.get("unit_price")),
                    amount=amount,
                )
            )
        if items:
            updates["line_items"] = items

    return invoice.model_copy(update=updates) if updates else invoice


def _amount(value) -> Decimal | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return Decimal(str(value)).quantize(Decimal("0.01"))
    if isinstance(value, str):
        return parse_amount(value)
    return None
