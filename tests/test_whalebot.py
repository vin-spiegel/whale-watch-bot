"""Tests for the whalebot package."""

from __future__ import annotations

import os

# Set environment variables BEFORE importing Config so defaults are populated.
os.environ["COINGLASS_API_KEY"] = "test-cg-key"
os.environ["TELEGRAM_BOT_TOKEN"] = "test-tg-token"
os.environ["TELEGRAM_CHAT_ID"] = "test-chat-id"
os.environ["MIN_NOTIONAL_USD"] = "5000000"
os.environ["POLL_INTERVAL_SECONDS"] = "1"
os.environ["LOOKBACK_SECONDS"] = "120"

from datetime import datetime, timezone
from typing import Any

import pytest
import respx
from httpx import Response

from whalebot.bot import WhaleBot
from whalebot.coinglass import CoinglassClient
from whalebot.config import Config
from whalebot.models import EventType, Side, WhaleEvent
from whalebot.telegram import TelegramNotifier


@pytest.fixture(autouse=True)
def _env():
    # Re-assert between tests in case a previous test mutated them.
    os.environ["COINGLASS_API_KEY"] = "test-cg-key"
    os.environ["TELEGRAM_BOT_TOKEN"] = "test-tg-token"
    os.environ["TELEGRAM_CHAT_ID"] = "test-chat-id"
    os.environ["MIN_NOTIONAL_USD"] = "5000000"
    os.environ["POLL_INTERVAL_SECONDS"] = "1"
    os.environ["LOOKBACK_SECONDS"] = "120"
    yield


class TestModels:
    def test_whaale_event_creation(self):
        event = WhaleEvent(
            event_id="abc123",
            event_type=EventType.LIQUIDATION,
            symbol="BTCUSDT",
            exchange="Binance",
            side=Side.SHORT,
            notional_usd=6_000_000.0,
            price=65_000.0,
            pnl_usd=6_000_000.0,
            timestamp=datetime(2026, 6, 25, 12, 0, 0, tzinfo=timezone.utc),
            raw={},
        )
        assert event.event_type == EventType.LIQUIDATION
        assert event.side == Side.SHORT
        assert event.notional_usd == 6_000_000.0


class TestCoinglassParsing:
    def test_parse_liquidation_buy(self):
        client = CoinglassClient(api_key="x", base_url="http://example.com")
        raw = {
            "symbol": "BTCUSDT",
            "exchange": "Binance",
            "side": "BUY",
            "liquidationAmount": 7_000_000,
            "price": 66_000,
            "time": 1_720_000_000_000,
            "pnl": 7_000_000,
        }
        event = client._parse_liquidation if hasattr(client, "_parse_liquidation") else None
        from whalebot.coinglass import _parse_liquidation

        event = _parse_liquidation(raw)
        assert event.side == Side.LONG  # buy liquidation = short got rekt
        assert event.event_type == EventType.LIQUIDATION
        assert event.notional_usd == 7_000_000.0
        assert event.price == 66_000.0

    def test_parse_liquidation_sell(self):
        from whalebot.coinglass import _parse_liquidation

        raw = {
            "coin": "ETH",
            "exchange": "Bybit",
            "side": "SELL",
            "liquidation_amount": 5_500_000,
            "liquidationPrice": 3_500,
            "timestamp": 1_720_000_000_000,
        }
        event = _parse_liquidation(raw)
        assert event.side == Side.SHORT  # sell liquidation = long got rekt
        assert event.symbol == "ETH"
        assert event.notional_usd == 5_500_000.0


class TestConfig:
    def test_validate_passes(self):
        assert Config.validate() == []

    def test_min_notional_parsing(self):
        assert Config.MIN_NOTIONAL_USD == 5_000_000.0


class TestBotFiltering:
    def test_filter_removes_below_threshold(self):
        bot = WhaleBot(min_notional_usd=5_000_000)
        events = [
            WhaleEvent(
                event_id="big",
                event_type=EventType.LIQUIDATION,
                symbol="BTCUSDT",
                exchange="Binance",
                side=Side.SHORT,
                notional_usd=6_000_000.0,
                price=None,
                pnl_usd=None,
                timestamp=datetime.now(timezone.utc),
                raw={},
            ),
            WhaleEvent(
                event_id="small",
                event_type=EventType.LIQUIDATION,
                symbol="ETHUSDT",
                exchange="Binance",
                side=Side.LONG,
                notional_usd=1_000_000.0,
                price=None,
                pnl_usd=None,
                timestamp=datetime.now(timezone.utc),
                raw={},
            ),
        ]
        result = bot._filter(events)
        assert len(result) == 1
        assert result[0].event_id == "big"

    def test_dedup(self):
        bot = WhaleBot(min_notional_usd=1_000_000)
        events = [
            WhaleEvent(
                event_id="dup",
                event_type=EventType.LIQUIDATION,
                symbol="BTCUSDT",
                exchange="Binance",
                side=Side.SHORT,
                notional_usd=6_000_000.0,
                price=None,
                pnl_usd=None,
                timestamp=datetime.now(timezone.utc),
                raw={},
            )
        ]
        assert len(bot._filter(events)) == 1
        assert len(bot._filter(events)) == 0


class TestTelegramFormatter:
    def test_format_contains_key_info(self):
        notifier = TelegramNotifier(bot_token="x", chat_id="y")
        event = WhaleEvent(
            event_id="fmt1",
            event_type=EventType.LIQUIDATION,
            symbol="BTCUSDT",
            exchange="Binance",
            side=Side.SHORT,
            notional_usd=6_000_000.0,
            price=65_000.0,
            pnl_usd=6_000_000.0,
            timestamp=datetime(2026, 6, 25, 12, 0, 0, tzinfo=timezone.utc),
            raw={},
        )
        text = notifier._format(event)
        assert "고래 청산" in text
        assert "BTCUSDT" in text
        assert "$6,000,000.00" in text
        assert "65,000.00" in text
        assert "SHORT" in text


class TestCoinglassApiIntegration:
    @respx.mock
    async def test_fetch_liquidation_orders(self):
        route = respx.get("https://api.coinglass.com/api/v4/futures/liquidation/order").mock(
            return_value=Response(
                200,
                json={
                    "data": [
                        {
                            "symbol": "BTCUSDT",
                            "exchange": "Binance",
                            "side": "SELL",
                            "liquidationAmount": 6_000_000,
                            "price": 65_000,
                            "time": 1_720_000_000_000,
                        }
                    ]
                },
            )
        )

        client = CoinglassClient(api_key="x")
        events = await client.fetch_liquidation_orders(
            start_time=1_719_999_900_000, end_time=1_720_000_100_000
        )

        assert route.called
        assert len(events) == 1
        assert events[0].symbol == "BTCUSDT"
        assert events[0].notional_usd == 6_000_000.0

    @respx.mock
    async def test_bot_tick_sends_alert(self):
        # Mock Coinglass
        cg_route = respx.get("https://api.coinglass.com/api/v4/futures/liquidation/order").mock(
            return_value=Response(
                200,
                json={
                    "data": [
                        {
                            "symbol": "BTCUSDT",
                            "exchange": "Binance",
                            "side": "SELL",
                            "liquidationAmount": 6_000_000,
                            "price": 65_000,
                            "time": 1_720_000_000_000,
                            "pnl": 6_000_000,
                        }
                    ]
                },
            )
        )

        # Mock Telegram
        tg_route = respx.post(
            "https://api.telegram.org/bottest-tg-token/sendMessage"
        ).mock(
            return_value=Response(
                200,
                json={
                    "ok": True,
                    "result": {
                        "message_id": 1,
                        "date": 1_720_000_000,
                        "chat": {"id": 123, "type": "private"},
                        "text": "mock",
                    },
                },
            )
        )

        bot = WhaleBot()
        sent = await bot._tick()
        assert cg_route.called
        assert tg_route.called
        assert sent == 1
