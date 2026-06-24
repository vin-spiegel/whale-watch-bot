"""Telegram notification formatter and sender."""

from __future__ import annotations

import asyncio

from telegram import Bot

from whalebot.config import Config
from whalebot.models import EventType, WhaleEvent


class TelegramNotifier:
    """Sends whale alerts to a Telegram chat."""

    def __init__(self, bot_token: str | None = None, chat_id: str | None = None) -> None:
        self.bot_token = bot_token or Config.TELEGRAM_BOT_TOKEN
        self.chat_id = chat_id or Config.TELEGRAM_CHAT_ID

    def _format(self, event: WhaleEvent) -> str:
        icon = {
            EventType.LIQUIDATION: "🚨",
            EventType.LONG_OPEN: "🟢",
            EventType.SHORT_OPEN: "🔴",
            EventType.UNKNOWN: "⚪",
        }.get(event.event_type, "⚪")

        event_label = {
            EventType.LIQUIDATION: "고래 청산",
            EventType.LONG_OPEN: "고래 롱 진입",
            EventType.SHORT_OPEN: "고래 숏 진입",
            EventType.UNKNOWN: "고래 이벤트",
        }.get(event.event_type, "고래 이벤트")

        side_emoji = "🟢" if event.side == event.event_type.LONG_OPEN else "🔴" if event.event_type == EventType.SHORT_OPEN else "⚠️"
        if event.event_type == EventType.LIQUIDATION:
            side_emoji = "🔥"

        lines = [
            f"{icon} *{event_label}* {icon}",
            "",
            f"* 심볼:* `{event.symbol}`",
            f"* 거래소:* {event.exchange}",
            f"* 방향:* {event.side.value} {side_emoji}",
            f"* 금액:* `${event.notional_usd:,.2f}`",
        ]

        if event.price is not None:
            lines.append(f"* 가격:* `${event.price:,.2f}`")
        if event.pnl_usd is not None:
            lines.append(f"* PnL:* `${event.pnl_usd:,.2f}`")

        lines.append(f"* 시간:* `{event.timestamp.strftime('%Y-%m-%d %H:%M:%S UTC')}`")
        return "\n".join(lines)

    async def send(self, event: WhaleEvent) -> bool:
        """Send a single alert.  Returns True on success."""
        if not self.bot_token or not self.chat_id:
            raise RuntimeError("Telegram bot token and chat id are required")
        bot = Bot(token=self.bot_token)
        await bot.send_message(
            chat_id=self.chat_id,
            text=self._format(event),
            parse_mode="Markdown",
        )
        return True

    async def send_batch(self, events: list[WhaleEvent]) -> int:
        """Send multiple alerts sequentially with a tiny delay."""
        sent = 0
        for event in events:
            try:
                await self.send(event)
                sent += 1
                await asyncio.sleep(0.3)
            except Exception:
                # Caller is responsible for logging; we just count successes.
                pass
        return sent
