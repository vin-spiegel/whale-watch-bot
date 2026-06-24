"""Main polling bot."""

from __future__ import annotations

import asyncio
import logging
import signal
from datetime import datetime, timedelta, timezone
from typing import Any

from whalebot.coinglass import CoinglassClient, CoinglassError
from whalebot.config import Config
from whalebot.models import WhaleEvent
from whalebot.telegram import TelegramNotifier

logger = logging.getLogger("whalebot")


class WhaleBot:
    """Polls Coinglass and pushes whale events to Telegram."""

    def __init__(
        self,
        coinglass: CoinglassClient | None = None,
        notifier: TelegramNotifier | None = None,
        min_notional_usd: float | None = None,
        poll_interval_seconds: int | None = None,
        lookback_seconds: int | None = None,
    ) -> None:
        self.client = coinglass or CoinglassClient()
        self.notifier = notifier or TelegramNotifier()
        self.min_notional_usd = min_notional_usd if min_notional_usd is not None else Config.MIN_NOTIONAL_USD
        self.poll_interval_seconds = poll_interval_seconds if poll_interval_seconds is not None else Config.POLL_INTERVAL_SECONDS
        self.lookback_seconds = lookback_seconds if lookback_seconds is not None else Config.LOOKBACK_SECONDS
        self._seen: set[str] = set()
        self._running = False

    async def _fetch_events(self, since: datetime, until: datetime) -> list[WhaleEvent]:
        events: list[WhaleEvent] = []
        try:
            liq_events = await self.client.fetch_liquidation_orders(
                start_time=int(since.timestamp() * 1000),
                end_time=int(until.timestamp() * 1000),
                min_liquidation_amount=1.0,  # Filter server-side if possible, then client-side.
            )
            events.extend(liq_events)
        except CoinglassError as exc:
            logger.warning("Coinglass liquidation fetch failed: %s", exc)

        try:
            pos_events = await self.client.fetch_whale_positions()
            events.extend(pos_events)
        except CoinglassError as exc:
            logger.warning("Coinglass whale position fetch failed: %s", exc)

        return events

    def _filter(self, events: list[WhaleEvent]) -> list[WhaleEvent]:
        """Keep events above the notional threshold and unseen."""
        filtered: list[WhaleEvent] = []
        for event in events:
            if event.notional_usd < self.min_notional_usd:
                continue
            if event.event_id in self._seen:
                continue
            self._seen.add(event.event_id)
            filtered.append(event)
            # Bound memory for long-running process.
            if len(self._seen) > 10_000:
                self._seen.pop()
        return filtered

    async def _tick(self) -> int:
        now = datetime.now(timezone.utc)
        since = now - timedelta(seconds=self.lookback_seconds)
        events = await self._fetch_events(since, now)
        new_events = self._filter(events)
        if not new_events:
            return 0
        logger.info("Sending %d whale event(s)", len(new_events))
        sent = 0
        for event in new_events:
            try:
                await self.notifier.send(event)
                sent += 1
            except Exception as exc:
                logger.exception("Failed to send telegram alert: %s", exc)
                # Remove from seen so we retry next tick.
                self._seen.discard(event.event_id)
        return sent

    async def run(self) -> None:
        """Run the polling loop until stopped."""
        self._running = True
        logger.info("WhaleBot started (threshold $%.0f)", self.min_notional_usd)

        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            loop.add_signal_handler(sig, self.stop)

        while self._running:
            try:
                await self._tick()
            except Exception:
                logger.exception("Unexpected error in main loop")
            await asyncio.sleep(self.poll_interval_seconds)

        logger.info("WhaleBot stopped")

    def stop(self) -> None:
        self._running = False


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    missing = Config.validate()
    if missing:
        logger.error("Missing required environment variables: %s", ", ".join(missing))
        return 1

    bot = WhaleBot()
    try:
        asyncio.run(bot.run())
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
