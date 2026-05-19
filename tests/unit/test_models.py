import datetime as dt
from decimal import Decimal

from algo1.core.models import Order, OrderResult, Position, Signal
from algo1.core.types import OrderStatus, OrderType, Side, Timeframe


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.UTC)


# ── Position tests ────────────────────────────────────────────────────────────

def test_position_long_unrealized_pnl_profit():
    pos = Position(
        symbol="BTC-PERP",
        side=Side.LONG,
        quantity=Decimal("0.1"),
        entry_price=Decimal("60000"),
        current_price=Decimal("62000"),
        opened_at=_utcnow(),
        strategy_id="test",
    )
    assert pos.unrealized_pnl == Decimal("200")  # (62000 - 60000) * 0.1


def test_position_long_unrealized_pnl_loss():
    pos = Position(
        symbol="BTC-PERP",
        side=Side.LONG,
        quantity=Decimal("0.1"),
        entry_price=Decimal("60000"),
        current_price=Decimal("58000"),
        opened_at=_utcnow(),
        strategy_id="test",
    )
    assert pos.unrealized_pnl == Decimal("-200")  # (58000 - 60000) * 0.1


def test_position_short_unrealized_pnl_profit():
    pos = Position(
        symbol="XAUTUSDT",
        side=Side.SHORT,
        quantity=Decimal("1"),
        entry_price=Decimal("2000"),
        current_price=Decimal("1950"),
        opened_at=_utcnow(),
        strategy_id="test",
    )
    assert pos.unrealized_pnl == Decimal("50")  # (2000 - 1950) * 1


def test_position_r_multiple_long():
    pos = Position(
        symbol="BTC-PERP",
        side=Side.LONG,
        quantity=Decimal("1"),
        entry_price=Decimal("100"),
        current_price=Decimal("110"),
        stop_loss_price=Decimal("95"),   # risk = 5 per unit
        opened_at=_utcnow(),
        strategy_id="test",
    )
    # profit = (110 - 100) * 1 = 10, risk = 5 * 1 = 5 → R = 2.0
    assert pos.r_multiple == Decimal("2")


def test_position_r_multiple_none_when_no_stop_loss():
    pos = Position(
        symbol="BTC-PERP",
        side=Side.LONG,
        quantity=Decimal("1"),
        entry_price=Decimal("100"),
        current_price=Decimal("110"),
        stop_loss_price=None,
        opened_at=_utcnow(),
        strategy_id="test",
    )
    assert pos.r_multiple is None


# ── OrderResult tests ─────────────────────────────────────────────────────────

def test_order_result_filled_is_terminal():
    result = OrderResult(
        client_order_id="abc",
        exchange_order_id="x1",
        status=OrderStatus.FILLED,
        timestamp=_utcnow(),
    )
    assert result.is_terminal is True


def test_order_result_open_not_terminal():
    result = OrderResult(
        client_order_id="abc",
        exchange_order_id="x1",
        status=OrderStatus.OPEN,
        timestamp=_utcnow(),
    )
    assert result.is_terminal is False


def test_order_result_rejected_is_terminal():
    result = OrderResult(
        client_order_id="abc",
        exchange_order_id=None,
        status=OrderStatus.REJECTED,
        error_message="Insufficient margin",
        timestamp=_utcnow(),
    )
    assert result.is_terminal is True


# ── Signal tests ──────────────────────────────────────────────────────────────

def test_signal_is_immutable():
    sig = Signal(
        symbol="BTC-PERP",
        side=Side.LONG,
        timestamp=_utcnow(),
        strategy_id="ma_crossover",
        timeframe=Timeframe.H1,
    )
    try:
        sig.symbol = "ETH-PERP"  # type: ignore[misc]
        raise AssertionError("Should raise")
    except AssertionError:
        raise
    except Exception:
        pass  # expected — frozen model


def test_order_is_immutable():
    import uuid
    order = Order(
        client_order_id=str(uuid.uuid4()),
        symbol="BTC-PERP",
        side=Side.LONG,
        order_type=OrderType.MARKET,
        quantity=Decimal("0.01"),
        created_at=_utcnow(),
        strategy_id="test",
    )
    try:
        order.quantity = Decimal("1")  # type: ignore[misc]
        raise AssertionError("Should raise")
    except AssertionError:
        raise
    except Exception:
        pass  # expected — frozen model
