"""Runtime configuration, read once from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    llm_api_key: str
    llm_base_url: str
    llm_model: str
    llm_timeout: float

    @property
    def llm_enabled(self) -> bool:
        """True when an OpenAI-compatible endpoint has been configured."""
        return bool(self.llm_api_key)


def load_settings() -> Settings:
    return Settings(
        llm_api_key=os.getenv("LLM_API_KEY", "").strip(),
        llm_base_url=(os.getenv("LLM_BASE_URL", "").strip() or "https://api.openai.com/v1").rstrip("/"),
        llm_model=os.getenv("LLM_MODEL", "").strip() or "gpt-4o-mini",
        llm_timeout=float(os.getenv("LLM_TIMEOUT", "").strip() or 30),
    )


settings = load_settings()
