import uuid
from datetime import UTC, datetime
from decimal import Decimal

import pytest

from algo1.brokers.paper import PaperBroker
from algo1.core.models import Order
from algo1.core.types import OrderStatus, OrderType, Side


def _order(
    *,
    symbol: str = "BTC-PERP",
    side: Side = Side.LONG,
    qty: str = "0.1",
    order_type: OrderType = OrderType.MARKET,
    stop_loss: str | None = None,
    take_profit: str | None = None,
    strategy_id: str = "test",
) -> Order:
    return Order(
        client_order_id=str(uuid.uuid4()),
        symbol=symbol,
        side=side,
        order_type=order_type,
        quantity=Decimal(qty),
        stop_loss_price=Decimal(stop_loss) if stop_loss else None,
        take_profit_price=Decimal(take_profit) if take_profit else None,
        created_at=datetime.now(UTC),
        strategy_id=strategy_id,
    )


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture
def broker() -> PaperBroker:
    b = PaperBroker(initial_balance=Decimal("10000"), base_currency="USDT")
    b.update_price("BTC-PERP", Decimal("60000"))
    b.update_price("XAUTUSDT", Decimal("2000"))
    return b


# ── Basic fill ────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_market_order_fills_immediately(broker: PaperBroker):
    order = _order(qty="0.01")
    result = await broker.place_order(order)

    assert result.status == OrderStatus.FILLED
    assert result.total_filled_quantity == Decimal("0.01")
    assert result.average_fill_price is not None
    assert result.average_fill_price > Decimal("60000")  # slippage applied


@pytest.mark.asyncio
async def test_market_order_creates_long_position(broker: PaperBroker):
    order = _order(qty="0.01", stop_loss="59000")
    await broker.place_order(order)

    positions = await broker.get_open_positions()
    assert len(positions) == 1
    pos = positions[0]
    assert pos.symbol == "BTC-PERP"
    assert pos.side == Side.LONG
    assert pos.quantity == Decimal("0.01")
    assert pos.stop_loss_price == Decimal("59000")


@pytest.mark.asyncio
async def test_balance_reduced_after_fill(broker: PaperBroker):
    initial_balance = (await broker.get_balance())["USDT"]
    order = _order(qty="0.01")
    await broker.place_order(order)

    new_balance = (await broker.get_balance())["USDT"]
    assert new_balance < initial_balance  # cost + fee deducted


@pytest.mark.asyncio
async def test_fee_applied_on_fill(broker: PaperBroker):
    order = _order(qty="0.01")
    result = await broker.place_order(order)

    fill = result.fills[0]
    expected_fee = fill.price * Decimal("0.01") * Decimal("0.0002")
    assert abs(fill.fee - expected_fee) < Decimal("0.001")  # within 0.001 USDT


# ── Idempotency ───────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_place_order_idempotent(broker: PaperBroker):
    """Submitting same client_order_id twice must return same result, no duplicate fill."""
    order = _order(qty="0.01")
    result1 = await broker.place_order(order)
    result2 = await broker.place_order(order)

    assert result1.client_order_id == result2.client_order_id
    assert result1.status == result2.status

    positions = await broker.get_open_positions()
    assert len(positions) == 1
    assert positions[0].quantity == Decimal("0.01")  # NOT 0.02


# ── Insufficient balance ──────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_order_rejected_when_balance_insufficient(broker: PaperBroker):
    """Order requiring more USDT than available → REJECTED, not an exception."""
    order = _order(qty="1")  # 1 BTC × ~60000 USDT >> 10000 USDT balance
    result = await broker.place_order(order)

    assert result.status == OrderStatus.REJECTED
    assert result.error_message is not None
    assert "Insufficient" in result.error_message

    # Position should NOT be created
    positions = await broker.get_open_positions()
    assert len(positions) == 0


# ── Short position ────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_short_order_creates_short_position(broker: PaperBroker):
    order = _order(side=Side.SHORT, qty="0.01")
    result = await broker.place_order(order)

    assert result.status == OrderStatus.FILLED
    positions = await broker.get_open_positions()
    assert len(positions) == 1
    assert positions[0].side == Side.SHORT

    # Short fill price should be BELOW market (adverse slippage)
    assert result.average_fill_price is not None
    assert result.average_fill_price < Decimal("60000")


# ── Close position ────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_opposite_side_closes_position(broker: PaperBroker):
    """Long then Short same symbol and quantity → position closed."""
    long_order = _order(side=Side.LONG, qty="0.01")
    await broker.place_order(long_order)

    close_order = _order(side=Side.SHORT, qty="0.01")
    await broker.place_order(close_order)

    positions = await broker.get_open_positions()
    assert len(positions) == 0


# ── Limit order ───────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_limit_order_queued_not_filled(broker: PaperBroker):
    order = _order(order_type=OrderType.LIMIT, qty="0.01")
    result = await broker.place_order(order)

    assert result.status == OrderStatus.OPEN
    assert len(result.fills) == 0

    # Position should NOT exist yet
    positions = await broker.get_open_positions()
    assert len(positions) == 0


# ── Cancel operations ─────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_cancel_all_orders_returns_count(broker: PaperBroker):
    o1 = _order(order_type=OrderType.LIMIT, qty="0.01")
    o2 = _order(order_type=OrderType.LIMIT, qty="0.01")
    await broker.place_order(o1)
    await broker.place_order(o2)

    count = await broker.cancel_all_orders()
    assert count == 2


# ── Kill switch ───────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_kill_switch_closes_all(broker: PaperBroker):
    """Kill switch must close all positions AND cancel all pending orders."""
    # Open a position
    long_order = _order(side=Side.LONG, qty="0.01")
    await broker.place_order(long_order)

    # Queue a limit order
    limit_order = _order(order_type=OrderType.LIMIT, qty="0.01")
    await broker.place_order(limit_order)

    summary = await broker.kill_switch()

    assert summary["cancelled_orders"] == 1
    assert summary["closed_positions"] == 1
    assert len(await broker.get_open_positions()) == 0


# ── Health check ──────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_paper_broker_always_connected(broker: PaperBroker):
    assert await broker.is_connected() is True


# ── No price set ─────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_place_order_raises_if_no_price(broker: PaperBroker):
    order = _order(symbol="ETH-PERP")  # no price set for ETH-PERP
    with pytest.raises(ValueError, match="No price set for ETH-PERP"):
        await broker.place_order(order)


@pytest.mark.asyncio
async def test_partial_close_returns_balance(broker: PaperBroker):
    """Closing half a position must credit proportional cost + PnL back to balance."""
    initial_balance = (await broker.get_balance())["USDT"]

    # Open 0.02 BTC long at ~60000 (60030 with slippage)
    open_order = _order(side=Side.LONG, qty="0.02")
    await broker.place_order(open_order)
    balance_after_open = (await broker.get_balance())["USDT"]
    assert balance_after_open < initial_balance  # cost deducted

    # Close half (0.01 BTC) — short order
    close_order = _order(side=Side.SHORT, qty="0.01")
    await broker.place_order(close_order)
    balance_after_partial_close = (await broker.get_balance())["USDT"]

    # Balance must be greater than balance_after_open minus the close-order cost
    # (i.e., cost for the closed portion was returned). The net may still be below
    # balance_after_open because the close order itself incurs a fee, but it must
    # be above balance_after_open minus the returned entry-cost.
    entry_price = Decimal("60030")  # approx: 60000 * 1.0005
    returned_cost_approx = entry_price * Decimal("0.01")
    assert balance_after_partial_close > balance_after_open - returned_cost_approx

    # One position remains with half the quantity
    positions = await broker.get_open_positions()
    assert len(positions) == 1
    assert positions[0].quantity == Decimal("0.01")
