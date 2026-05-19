from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from ..core.models import Fill, Order, OrderResult, Position
from ..core.types import OrderId, OrderStatus, OrderType, Side, Symbol
from .base import BrokerAdapter

# Simulation constants
_SLIPPAGE_PCT = Decimal("0.0005")  # 0.05% adverse slippage on market orders
_FEE_PCT = Decimal("0.0002")       # 0.02% taker fee


class PaperBroker(BrokerAdapter):
    """
    In-memory paper trading simulator. No network calls, no real money.

    Usage:
        broker = PaperBroker(initial_balance=Decimal("10000"))
        broker.update_price("BTC-PERP", Decimal("60000"))
        result = await broker.place_order(order)
    """

    def __init__(
        self,
        initial_balance: Decimal = Decimal("10000"),
        base_currency: str = "USDT",
    ) -> None:
        self._balance: dict[str, Decimal] = {base_currency: initial_balance}
        self._base_currency = base_currency
        self._positions: dict[Symbol, Position] = {}
        self._open_orders: dict[str, Order] = {}   # keyed by client_order_id
        self._fills: list[Fill] = []
        self._results: dict[str, OrderResult] = {}  # idempotency cache
        self._prices: dict[Symbol, Decimal] = {}

    # ── Price feed ────────────────────────────────────────────────────────────

    def update_price(self, symbol: Symbol, price: Decimal) -> None:
        """Feed the current market price. Must be called before placing orders."""
        self._prices[symbol] = price

    def _require_price(self, symbol: Symbol) -> Decimal:
        if symbol not in self._prices:
            raise ValueError(f"No price set for {symbol}. Call update_price() first.")
        return self._prices[symbol]

    # ── BrokerAdapter implementation ──────────────────────────────────────────

    async def place_order(self, order: Order) -> OrderResult:
        # Idempotency: same client_order_id → same result
        if order.client_order_id in self._results:
            return self._results[order.client_order_id]

        if order.order_type == OrderType.MARKET:
            result = await self._fill_market(order)
        else:
            result = self._queue_limit(order)

        self._results[order.client_order_id] = result
        return result

    async def cancel_order(self, exchange_order_id: OrderId, symbol: Symbol) -> bool:
        for cid, _order in list(self._open_orders.items()):
            if f"paper_{cid}" == exchange_order_id:
                del self._open_orders[cid]
                self._results[cid] = OrderResult(
                    client_order_id=cid,
                    exchange_order_id=exchange_order_id,
                    status=OrderStatus.CANCELLED,
                    timestamp=datetime.now(UTC),
                )
                return True
        return False

    async def get_open_positions(self) -> list[Position]:
        return list(self._positions.values())

    async def get_balance(self) -> dict[str, Decimal]:
        return dict(self._balance)

    async def cancel_all_orders(self) -> int:
        count = len(self._open_orders)
        for cid in list(self._open_orders.keys()):
            self._open_orders.pop(cid)
            self._results[cid] = OrderResult(
                client_order_id=cid,
                exchange_order_id=f"paper_{cid}",
                status=OrderStatus.CANCELLED,
                timestamp=datetime.now(UTC),
            )
        return count

    async def close_all_positions(self) -> list[OrderResult]:
        results: list[OrderResult] = []
        for symbol, position in list(self._positions.items()):
            close_order = Order(
                client_order_id=str(uuid.uuid4()),
                symbol=symbol,
                side=position.side.opposite(),
                order_type=OrderType.MARKET,
                quantity=position.quantity,
                created_at=datetime.now(UTC),
                strategy_id="kill_switch",
            )
            result = await self._fill_market(close_order)
            self._results[close_order.client_order_id] = result
            results.append(result)
        return results

    async def is_connected(self) -> bool:
        return True

    # ── Internal helpers ──────────────────────────────────────────────────────

    async def _fill_market(self, order: Order) -> OrderResult:
        market_price = self._require_price(order.symbol)

        # Adverse slippage: long pays more, short receives less
        if order.side == Side.LONG:
            fill_price = market_price * (1 + _SLIPPAGE_PCT)
        else:
            fill_price = market_price * (1 - _SLIPPAGE_PCT)

        fill_price = fill_price.quantize(Decimal("0.00001"))
        cost = fill_price * order.quantity
        fee = (cost * _FEE_PCT).quantize(Decimal("0.00001"))

        available = self._balance.get(self._base_currency, Decimal(0))
        if cost + fee > available:
            return OrderResult(
                client_order_id=order.client_order_id,
                exchange_order_id=None,
                status=OrderStatus.REJECTED,
                error_message=(
                    f"Insufficient margin: need {cost + fee:.2f} {self._base_currency},"
                    f" have {available:.2f} {self._base_currency}"
                ),
                timestamp=datetime.now(UTC),
            )

        self._balance[self._base_currency] = available - cost - fee

        fill = Fill(
            fill_id=str(uuid.uuid4()),
            order_id=str(uuid.uuid4()),
            client_order_id=order.client_order_id,
            symbol=order.symbol,
            side=order.side,
            quantity=order.quantity,
            price=fill_price,
            fee=fee,
            fee_currency=self._base_currency,
            timestamp=datetime.now(UTC),
        )
        self._fills.append(fill)
        self._update_position(order, fill)

        return OrderResult(
            client_order_id=order.client_order_id,
            exchange_order_id=fill.order_id,
            status=OrderStatus.FILLED,
            fills=[fill],
            timestamp=datetime.now(UTC),
        )

    def _queue_limit(self, order: Order) -> OrderResult:
        self._open_orders[order.client_order_id] = order
        return OrderResult(
            client_order_id=order.client_order_id,
            exchange_order_id=f"paper_{order.client_order_id}",
            status=OrderStatus.OPEN,
            timestamp=datetime.now(UTC),
        )

    def _update_position(self, order: Order, fill: Fill) -> None:
        symbol = order.symbol

        if symbol not in self._positions:
            # New position
            self._positions[symbol] = Position(
                symbol=symbol,
                side=order.side,
                quantity=fill.quantity,
                entry_price=fill.price,
                current_price=fill.price,
                stop_loss_price=order.stop_loss_price,
                take_profit_price=order.take_profit_price,
                opened_at=fill.timestamp,
                strategy_id=order.strategy_id,
            )
            return

        existing = self._positions[symbol]

        if existing.side == order.side:
            # Add to position — average entry price
            total_qty = existing.quantity + fill.quantity
            avg_price = (
                existing.entry_price * existing.quantity + fill.price * fill.quantity
            ) / total_qty
            self._positions[symbol] = Position(
                symbol=symbol,
                side=existing.side,
                quantity=total_qty,
                entry_price=avg_price.quantize(Decimal("0.00001")),
                current_price=fill.price,
                stop_loss_price=order.stop_loss_price or existing.stop_loss_price,
                take_profit_price=order.take_profit_price or existing.take_profit_price,
                opened_at=existing.opened_at,
                strategy_id=order.strategy_id,
            )
        else:
            # Opposite side — reduce or close
            if fill.quantity >= existing.quantity:
                # Full close: return original cost + PnL to balance
                if existing.side == Side.LONG:
                    pnl = (fill.price - existing.entry_price) * existing.quantity
                else:
                    pnl = (existing.entry_price - fill.price) * existing.quantity
                returned_cost = existing.entry_price * existing.quantity
                self._balance[self._base_currency] = (
                    self._balance.get(self._base_currency, Decimal(0))
                    + returned_cost
                    + pnl
                )
                del self._positions[symbol]
            else:
                # Partial close: return cost + PnL for the closed portion
                closed_qty = fill.quantity
                if existing.side == Side.LONG:
                    pnl_on_closed = (fill.price - existing.entry_price) * closed_qty
                else:
                    pnl_on_closed = (existing.entry_price - fill.price) * closed_qty
                returned_cost = existing.entry_price * closed_qty
                self._balance[self._base_currency] = (
                    self._balance.get(self._base_currency, Decimal(0))
                    + returned_cost
                    + pnl_on_closed
                )
                remaining_qty = existing.quantity - fill.quantity
                self._positions[symbol] = Position(
                    symbol=symbol,
                    side=existing.side,
                    quantity=remaining_qty,
                    entry_price=existing.entry_price,
                    current_price=fill.price,
                    stop_loss_price=existing.stop_loss_price,
                    take_profit_price=existing.take_profit_price,
                    opened_at=existing.opened_at,
                    strategy_id=existing.strategy_id,
                )
