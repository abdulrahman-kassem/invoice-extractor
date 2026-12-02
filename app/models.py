"""The output contract: an invoice and the checks that were run against it."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator

_CENT = Decimal("0.01")


class LineItem(BaseModel):
    description: str = Field(..., description="What was billed.")
    quantity: Optional[Decimal] = Field(None, description="Units billed, when the table has a quantity column.")
    unit_price: Optional[Decimal] = Field(None, description="Price per unit, when present.")
    amount: Decimal = Field(..., description="Line total as printed on the invoice.")

    @field_validator("unit_price", "amount", mode="after")
    @classmethod
    def _round_money(cls, value: Decimal | None) -> Decimal | None:
        return value if value is None else value.quantize(_CENT)


class ValidationCheck(BaseModel):
    """One rule that was evaluated, with the reason it passed or failed."""

    name: str
    passed: bool
    detail: str


class Invoice(BaseModel):
    vendor: Optional[str] = None
    invoice_number: Optional[str] = None
    issue_date: Optional[date] = None
    due_date: Optional[date] = None
    currency: Optional[str] = Field(None, description="ISO 4217 code, when it can be detected.")
    line_items: list[LineItem] = Field(default_factory=list)
    subtotal: Optional[Decimal] = None
    tax_amount: Optional[Decimal] = None
    total: Optional[Decimal] = None
    checks: list[ValidationCheck] = Field(default_factory=list)
    needs_review: bool = Field(True, description="True when at least one check failed.")
    confidence: float = Field(0.0, description="Share of checks that passed, 0 to 1.")
    extracted_with: Literal["rules", "rules+llm"] = "rules"

    @field_validator("subtotal", "tax_amount", "total", mode="after")
    @classmethod
    def _round_money(cls, value: Decimal | None) -> Decimal | None:
        return value if value is None else value.quantize(_CENT)


class ExtractRequest(BaseModel):
    text: str = Field(..., min_length=10, max_length=100_000)
    use_llm: bool = Field(False, description="Fill gaps with an LLM when one is configured.")


class HealthResponse(BaseModel):
    status: str
    llm_enabled: bool
