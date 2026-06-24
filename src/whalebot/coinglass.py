"""Coinglass API client and event parser."""

from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from typing import Any

import httpx

from whalebot.config import Config
from whalebot.models import EventType, Side, WhaleEvent


class CoinglassError(Exception):
    """Raised when the Coinglass API returns an error."""


class CoinglassClient:
    """Thin async client for the Coinglass v4 Futures API."""

    def __init__(self, api_key: str | None = None, base_url: str | None = None) -> None:
        self.api_key = api_key or Config.COINGLASS_API_KEY
        self.base_url = (base_url or Config.COINGLASS_BASE_URL).rstrip("/")

    @property
    def _headers(self) -> dict[str, str]:
        if not self.api_key:
            raise CoinglassError("Coinglass API key is required")
        return {
            "Authorization": self.api_key,
            "Accept": "application/json",
        }

    async def _get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        url = f"{self.base_url}/{path.lstrip('/')}"
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.get(url, headers=self._headers, params=params)
            if response.status_code != 200:
                raise CoinglassError(
                    f"Coinglass {response.status_code}: {response.text[:500]}"
                )
            data = response.json()
            if not isinstance(data, dict):
                raise CoinglassError(f"Unexpected response type: {type(data).__name__}")
            return data

    async def fetch_liquidation_orders(
        self,
        start_time: int,
        end_time: int,
        min_liquidation_amount: float | None = None,
        exchange: str | None = None,
        symbol: str | None = None,
    ) -> list[WhaleEvent]:
        """Fetch recent liquidation orders and convert them to WhaleEvents."""
        params: dict[str, Any] = {
            "start_time": start_time,
            "end_time": end_time,
        }
        if min_liquidation_amount is not None:
            params["min_liquidation_amount"] = min_liquidation_amount
        if exchange:
            params["exchange"] = exchange
        if symbol:
            params["symbol"] = symbol

        data = await self._get("/futures/liquidation/order", params)
        rows = data.get("data", [])
        if rows is None:
            rows = []
        if not isinstance(rows, list):
            raise CoinglassError(
                f"Expected list of liquidation orders, got {type(rows).__name__}"
            )
        return [_parse_liquidation(row) for row in rows]

    async def fetch_whale_positions(
        self,
        custom_url: str | None = None,
    ) -> list[WhaleEvent]:
        """Fetch whale open positions from a custom/private endpoint if configured."""
        url = custom_url or Config.WHALE_POSITION_URL
        if not url:
            return []
        if url.startswith("http"):
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.get(url, headers=self._headers)
                if response.status_code != 200:
                    raise CoinglassError(
                        f"Whale position endpoint {response.status_code}: {response.text[:500]}"
                    )
                return _parse_whale_position_response(response.json())
        # Treat as a relative Coinglass path
        return _parse_whale_position_response(await self._get(url))


def _parse_liquidation(raw: dict[str, Any]) -> WhaleEvent:
    """Parse a single Coinglass liquidation order row."""
    symbol = str(raw.get("symbol") or raw.get("coin") or "UNKNOWN")
    exchange = str(raw.get("exchange", "UNKNOWN"))

    # Side mapping: forced buy == short liquidated, forced sell == long liquidated.
    side_str = str(raw.get("side", "")).upper()
    if side_str in ("BUY", "SHORT", "SELL_SHORT"):
        side = Side.LONG  # short was liquidated (market buy)
        event_type = EventType.LIQUIDATION
    elif side_str in ("SELL", "LONG", "BUY_LONG"):
        side = Side.SHORT  # long was liquidated (market sell)
        event_type = EventType.LIQUIDATION
    else:
        side = Side.LONG if side_str.startswith("BUY") else Side.SHORT
        event_type = EventType.LIQUIDATION

    notional = float(raw.get("liquidationAmount") or raw.get("liquidation_amount") or 0.0)
    price_raw = raw.get("price") or raw.get("liquidationPrice") or raw.get("liquidation_price")
    price = float(price_raw) if price_raw is not None else None
    timestamp_ms = raw.get("time") or raw.get("liquidationTime") or raw.get("timestamp")
    timestamp = _ms_to_datetime(timestamp_ms)
    pnl = float(raw.get("pnl") or raw.get("realisedPnl") or notional or 0.0)

    event_id = hashlib.sha256(
        f"{exchange}:{symbol}:{side.value}:{notional}:{timestamp.isoformat()}".encode()
    ).hexdigest()[:24]

    return WhaleEvent(
        event_id=event_id,
        event_type=event_type,
        symbol=symbol,
        exchange=exchange,
        side=side,
        notional_usd=notional,
        price=price,
        pnl_usd=pnl,
        timestamp=timestamp,
        raw=raw,
    )


def _parse_whale_position_response(data: Any) -> list[WhaleEvent]:
    """Parse a custom whale-position response.

    Since the shape is not public, we accept a list of rows or a dict with a data key.
    """
    if isinstance(data, dict):
        rows = data.get("data", [])
    elif isinstance(data, list):
        rows = data
    else:
        return []
    if not isinstance(rows, list):
        return []
    return [_parse_whale_position_row(row) for row in rows]


def _parse_whale_position_row(raw: dict[str, Any]) -> WhaleEvent:
    """Parse a custom whale open-position row."""
    symbol = str(raw.get("symbol") or raw.get("coin") or "UNKNOWN")
    exchange = str(raw.get("exchange", "UNKNOWN"))
    side_str = str(raw.get("side") or raw.get("positionSide") or "LONG").upper()
    side = Side.LONG if side_str.startswith("LONG") else Side.SHORT
    event_type = EventType.LONG_OPEN if side == Side.LONG else EventType.SHORT_OPEN
    notional = float(raw.get("notional") or raw.get("amount") or 0.0)
    price = float(raw.get("price") or raw.get("entryPrice") or 0.0) or None
    pnl = float(raw.get("pnl") or raw.get("unrealisedPnl") or raw.get("roi") or 0.0) or None
    timestamp = _ms_to_datetime(
        raw.get("time") or raw.get("updateTime") or raw.get("timestamp")
    )
    event_id = hashlib.sha256(
        f"{exchange}:{symbol}:{side.value}:{notional}:{timestamp.isoformat()}:position".encode()
    ).hexdigest()[:24]
    return WhaleEvent(
        event_id=event_id,
        event_type=event_type,
        symbol=symbol,
        exchange=exchange,
        side=side,
        notional_usd=notional,
        price=price,
        pnl_usd=pnl,
        timestamp=timestamp,
        raw=raw,
    )


def _ms_to_datetime(value: Any) -> datetime:
    """Convert a millisecond timestamp to a UTC datetime."""
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    try:
        ms = int(value)
    except (TypeError, ValueError):
        return datetime.now(timezone.utc)
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc)
