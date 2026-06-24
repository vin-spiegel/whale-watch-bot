"""Configuration loaded from environment variables."""

from __future__ import annotations

import os


class Config:
    """Bot configuration."""

    COINGLASS_API_KEY: str = os.getenv("COINGLASS_API_KEY", "")
    COINGLASS_BASE_URL: str = os.getenv(
        "COINGLASS_BASE_URL", "https://api.coinglass.com/api/v4"
    )
    TELEGRAM_BOT_TOKEN: str = os.getenv("TELEGRAM_BOT_TOKEN", "")
    TELEGRAM_CHAT_ID: str = os.getenv("TELEGRAM_CHAT_ID", "")

    # Thresholds
    MIN_NOTIONAL_USD: float = float(os.getenv("MIN_NOTIONAL_USD", "5_000_000").replace("_", ""))
    POLL_INTERVAL_SECONDS: int = int(os.getenv("POLL_INTERVAL_SECONDS", "60"))
    LOOKBACK_SECONDS: int = int(os.getenv("LOOKBACK_SECONDS", "120"))

    # Optional extra: a custom whale-position REST endpoint. Coinglass does not
    # publicly document one, but Prime/Enterprise users may have a private URL.
    # If set, the bot will also poll it for LONG/SHORT OPEN events.
    WHALE_POSITION_URL: str = os.getenv("WHALE_POSITION_URL", "")

    @classmethod
    def validate(cls) -> list[str]:
        """Return list of missing required settings."""
        missing: list[str] = []
        if not cls.COINGLASS_API_KEY:
            missing.append("COINGLASS_API_KEY")
        if not cls.TELEGRAM_BOT_TOKEN:
            missing.append("TELEGRAM_BOT_TOKEN")
        if not cls.TELEGRAM_CHAT_ID:
            missing.append("TELEGRAM_CHAT_ID")
        return missing
