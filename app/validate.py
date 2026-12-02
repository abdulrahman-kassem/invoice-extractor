"""Consistency checks that turn extracted numbers into something reviewable.

Extraction alone is not enough for invoices: a parser can read every number
correctly and still produce a wrong record when the document itself does not add
up. Each check returns a name, a verdict and a human-readable reason, so a
reviewer sees why a record was flagged instead of just a flag.
"""

from __future__ import annotations

from decimal import Decimal

from .models import Invoice, ValidationCheck

TOLERANCE = Decimal("0.02")


def _check(name: str, passed: bool, detail: str) -> ValidationCheck:
    return ValidationCheck(name=name, passed=passed, detail=detail)


def run_checks(invoice: Invoice) -> list[ValidationCheck]:
    checks: list[ValidationCheck] = []

    checks.append(
        _check(
            "invoice_number_present",
            invoice.invoice_number is not None,
            f"invoice number {invoice.invoice_number}"
            if invoice.invoice_number
            else "no invoice number found in the text",
        )
    )
    checks.append(
        _check(
            "currency_detected",
            invoice.currency is not None,
            f"currency {invoice.currency}"
            if invoice.currency
            else "no ISO currency code or known symbol found",
        )
    )
    checks.append(
        _check(
            "issue_date_present",
            invoice.issue_date is not None,
            f"issued {invoice.issue_date.isoformat()}"
            if invoice.issue_date
            else "no issue date found",
        )
    )
    if invoice.issue_date and invoice.due_date:
        checks.append(
            _check(
                "due_after_issue",
                invoice.due_date >= invoice.issue_date,
                f"issued {invoice.issue_date.isoformat()}, due {invoice.due_date.isoformat()}",
            )
        )
    checks.append(
        _check(
            "total_present",
            invoice.total is not None,
            f"total {invoice.total}" if invoice.total is not None else "no total amount found",
        )
    )
    checks.append(
        _check(
            "line_items_present",
            bool(invoice.line_items),
            f"{len(invoice.line_items)} line item(s) parsed",
        )
    )

    if invoice.line_items:
        wrong = [
            item.description
            for item in invoice.line_items
            if item.quantity is not None
            and item.unit_price is not None
            and abs(item.quantity * item.unit_price - item.amount) > TOLERANCE
        ]
        checks.append(
            _check(
                "line_arithmetic",
                not wrong,
                "quantity x unit price matches every line total"
                if not wrong
                else "quantity x unit price does not match: " + ", ".join(wrong),
            )
        )

        items_total = sum((item.amount for item in invoice.line_items), Decimal("0.00"))
        target = invoice.subtotal if invoice.subtotal is not None else invoice.total
        if target is not None:
            difference = items_total - target
            checks.append(
                _check(
                    "items_sum",
                    abs(difference) <= TOLERANCE,
                    f"line items sum to {items_total}, document shows {target}",
                )
            )

    if (
        invoice.subtotal is not None
        and invoice.tax_amount is not None
        and invoice.total is not None
    ):
        expected = invoice.subtotal + invoice.tax_amount
        checks.append(
            _check(
                "totals_reconcile",
                abs(expected - invoice.total) <= TOLERANCE,
                f"subtotal {invoice.subtotal} + tax {invoice.tax_amount} = {expected}, "
                f"document total {invoice.total}",
            )
        )
    elif invoice.subtotal is not None and invoice.total is not None:
        checks.append(
            _check(
                "totals_reconcile",
                abs(invoice.subtotal - invoice.total) <= TOLERANCE,
                f"subtotal {invoice.subtotal} vs total {invoice.total} (no tax line found)",
            )
        )

    return checks
