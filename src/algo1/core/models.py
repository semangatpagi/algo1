from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from .types import ClientOrderId, OrderId, OrderStatus, OrderType, Side, Symbol, Timeframe


class Signal(BaseModel):
    """Output from a strategy — intent to trade."""

    model_config = ConfigDict(frozen=True)

    symbol: Symbol
    side: Side
    timestamp: datetime
    strategy_id: str
    timeframe: Timeframe
    stop_loss_price: Decimal | None = None
    take_profit_price: Decimal | None = None
    notes: str = ""


class Order(BaseModel):
    """An instruction to place a trade at a broker."""

    model_config = ConfigDict(frozen=True)

    client_order_id: ClientOrderId
    symbol: Symbol
    side: Side
    order_type: OrderType
    quantity: Decimal
    price: Decimal | None = None           # required for LIMIT orders
    stop_loss_price: Decimal | None = None
    take_profit_price: Decimal | None = None
    created_at: datetime
    strategy_id: str


class Fill(BaseModel):
    """A single execution record returned by the broker."""

    model_config = ConfigDict(frozen=True)

    fill_id: str
    order_id: OrderId
    client_order_id: ClientOrderId
    symbol: Symbol
    side: Side
    quantity: Decimal
    price: Decimal
    fee: Decimal
    fee_currency: str
    timestamp: datetime


class Position(BaseModel):
    """A currently open position."""

    symbol: Symbol
    side: Side
    quantity: Decimal
    entry_price: Decimal
    current_price: Decimal
    stop_loss_price: Decimal | None = None
    take_profit_price: Decimal | None = None
    opened_at: datetime
    strategy_id: str

    @property
    def unrealized_pnl(self) -> Decimal:
        """Unrealized profit/loss in quote currency."""
        if self.side == Side.LONG:
            return (self.current_price - self.entry_price) * self.quantity
        return (self.entry_price - self.current_price) * self.quantity

    @property
    def r_multiple(self) -> Decimal | None:
        """How many R of profit/loss relative to the initial stop distance.

        A trade at 2R means profit equals 2× the amount risked.
        Returns None if no stop loss is set.
        """
        if self.stop_loss_price is None:
            return None
        risk_per_unit = abs(self.entry_price - self.stop_loss_price)
        if risk_per_unit == Decimal(0):
            return None
        total_risk = risk_per_unit * self.quantity
        return self.unrealized_pnl / total_risk


class OrderResult(BaseModel):
    """The broker's response to an order submission."""

    model_config = ConfigDict(frozen=True)

    client_order_id: ClientOrderId
    exchange_order_id: OrderId | None
    status: OrderStatus
    fills: list[Fill] = []
    error_message: str | None = None
    timestamp: datetime

    @property
    def is_terminal(self) -> bool:
        """True if this order will not receive further updates."""
        return self.status.is_terminal()

    @property
    def total_filled_quantity(self) -> Decimal:
        return sum((f.quantity for f in self.fills), Decimal(0))

    @property
    def average_fill_price(self) -> Decimal | None:
        if not self.fills:
            return None
        total_value = sum(f.price * f.quantity for f in self.fills)
        return total_value / self.total_filled_quantity
