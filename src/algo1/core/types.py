from decimal import Decimal
from enum import StrEnum

# Type aliases — use these throughout, never raw str/Decimal
Symbol = str       # e.g. "BTC-PERP", "XAUTUSDT"
Price = Decimal
Quantity = Decimal
OrderId = str      # exchange-assigned order ID
ClientOrderId = str  # our internal idempotency key


class Side(StrEnum):
    LONG = "LONG"
    SHORT = "SHORT"

    def opposite(self) -> "Side":
        return Side.SHORT if self == Side.LONG else Side.LONG


class OrderType(StrEnum):
    MARKET = "MARKET"
    LIMIT = "LIMIT"


class OrderStatus(StrEnum):
    PENDING = "PENDING"
    OPEN = "OPEN"
    FILLED = "FILLED"
    PARTIALLY_FILLED = "PARTIALLY_FILLED"
    CANCELLED = "CANCELLED"
    REJECTED = "REJECTED"

    def is_terminal(self) -> bool:
        return self in {OrderStatus.FILLED, OrderStatus.CANCELLED, OrderStatus.REJECTED}


class TradingMode(StrEnum):
    PAPER = "paper"
    LIVE = "live"


class Timeframe(StrEnum):
    M1 = "1m"
    M5 = "5m"
    M15 = "15m"
    M30 = "30m"
    H1 = "1h"
    H4 = "4h"
    D1 = "1d"
