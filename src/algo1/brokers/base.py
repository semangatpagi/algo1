from __future__ import annotations

from abc import ABC, abstractmethod
from decimal import Decimal
from typing import Any

from ..core.models import Order, OrderResult, Position
from ..core.types import OrderId, Symbol


class BrokerAdapter(ABC):
    """
    Abstract interface for all broker adapters (paper, Hyperliquid, MEXC, ExNess).

    All methods are async. Implementations MUST be idempotent on place_order:
    submitting the same client_order_id twice must return the same result.
    """

    # ── Core operations ───────────────────────────────────────────────────────

    @abstractmethod
    async def place_order(self, order: Order) -> OrderResult:
        """Submit an order. Idempotent on client_order_id."""
        ...

    @abstractmethod
    async def cancel_order(self, exchange_order_id: OrderId, symbol: Symbol) -> bool:
        """Cancel a pending order. Returns True if cancelled, False if not found."""
        ...

    @abstractmethod
    async def get_open_positions(self) -> list[Position]:
        """Return all currently open positions."""
        ...

    @abstractmethod
    async def get_balance(self) -> dict[str, Decimal]:
        """Return account balances. Key = currency symbol (e.g. 'USDT')."""
        ...

    @abstractmethod
    async def cancel_all_orders(self) -> int:
        """Cancel all pending orders. Returns count of orders cancelled."""
        ...

    @abstractmethod
    async def close_all_positions(self) -> list[OrderResult]:
        """
        Close all open positions with market orders.
        Called by kill_switch. Must attempt all positions even if one fails.
        """
        ...

    @abstractmethod
    async def is_connected(self) -> bool:
        """Health check. Returns True if the broker can accept orders."""
        ...

    # ── Composite operations ──────────────────────────────────────────────────

    async def kill_switch(self) -> dict[str, Any]:
        """
        Emergency stop: cancel all pending orders + close all open positions.

        This is a HARD STOP. It does not ask for confirmation.
        Returns a summary dict for logging/alerting.
        """
        cancelled = await self.cancel_all_orders()
        closed = await self.close_all_positions()
        return {
            "cancelled_orders": cancelled,
            "closed_positions": len(closed),
            "close_results": [r.status.value for r in closed],
        }
