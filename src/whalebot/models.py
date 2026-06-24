"""Domain models for whale events."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Any


class EventType(str, Enum):
    LIQUIDATION = "LIQUIDATION"
    LONG_OPEN = "LONG_OPEN"
    SHORT_OPEN = "SHORT_OPEN"
    UNKNOWN = "UNKNOWN"


class Side(str, Enum):
    LONG = "LONG"
    SHORT = "SHORT"


@dataclass(frozen=True, slots=True)
class WhaleEvent:
    """A single whale event extracted from Coinglass."""

    event_id: str
    event_type: EventType
    symbol: str
    exchange: str
    side: Side
    notional_usd: float
    price: float | None
    pnl_usd: float | None
    timestamp: datetime
    raw: dict[str, Any]

    def __hash__(self) -> int:
        return hash(self.event_id)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, WhaleEvent):
            return NotImplemented
        return self.event_id == other.event_id
