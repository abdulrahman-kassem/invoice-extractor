"""Optional gap filling with an OpenAI-compatible chat model.

The rules stay in charge: the model is only asked to fill fields the rules left
empty. Any failure raises LLMError and the caller keeps the rule-based result, so
a missing or broken key never blocks extraction.
"""

from __future__ import annotations

import json
import re

import httpx

from .config import Settings

SYSTEM_PROMPT = (
    "You extract structured data from invoice text. "
    "Reply with a single JSON object and nothing else. "
    "Use null for anything that is not stated in the text. Never guess amounts. "
    "Keys: vendor, invoice_number, issue_date, due_date, currency, subtotal, "
    "tax_amount, total, line_items. "
    "Dates are ISO 8601 (yyyy-mm-dd). currency is an ISO 4217 code. "
    "line_items is a list of objects with description, quantity, unit_price, amount."
)

_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.MULTILINE)


class LLMError(RuntimeError):
    """Raised when the configured model endpoint cannot produce usable JSON."""


def extract_with_llm(text: str, settings: Settings) -> dict:
    payload = {
        "model": settings.llm_model,
        "temperature": 0,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": text[:8000]},
        ],
    }
    headers = {
        "Authorization": f"Bearer {settings.llm_api_key}",
        "Content-Type": "application/json",
    }
    try:
        response = httpx.post(
            f"{settings.llm_base_url}/chat/completions",
            json=payload,
            headers=headers,
            timeout=settings.llm_timeout,
        )
        response.raise_for_status()
        content = response.json()["choices"][0]["message"]["content"]
    except (httpx.HTTPError, KeyError, IndexError, ValueError) as exc:
        raise LLMError(type(exc).__name__) from exc

    cleaned = _FENCE.sub("", content).strip()
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise LLMError("model did not return JSON") from exc
    if not isinstance(data, dict):
        raise LLMError("model returned a non-object")
    return data
