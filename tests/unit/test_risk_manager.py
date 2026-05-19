from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest

from algo1.core.errors import MissingStopLossError
from algo1.core.models import Order
from algo1.core.types import OrderType, Side
from algo1.risk.manager import RiskManager

INITIAL_EQUITY = Decimal("10000")


@pytest.fixture
def rm() -> RiskManager:
    return RiskManager(initial_equity=INITIAL_EQUITY)


def _order(*, stop_loss_price: Decimal | None = None) -> Order:
    return Order(
        client_order_id=str(uuid4()),
        symbol="BTC-PERP",
        side=Side.LONG,
        order_type=OrderType.MARKET,
        quantity=Decimal("0.1"),
        stop_loss_price=stop_loss_price,
        created_at=datetime(2026, 1, 1, tzinfo=UTC),
        strategy_id="test",
    )


# ── validate_order ─────────────────────────────────────────────────────────────


def test_validate_order_passes_when_stop_loss_present(rm: RiskManager) -> None:
    order = _order(stop_loss_price=Decimal("58000"))
    rm.validate_order(order)  # should not raise


def test_validate_order_raises_when_stop_loss_missing(rm: RiskManager) -> None:
    order = _order(stop_loss_price=None)
    with pytest.raises(MissingStopLossError) as exc_info:
        rm.validate_order(order)
    assert "BTC-PERP" in str(exc_info.value)


# ── __init__ validation ────────────────────────────────────────────────────────


def test_init_raises_on_zero_equity() -> None:
    with pytest.raises(ValueError, match="initial_equity"):
        RiskManager(initial_equity=Decimal("0"))


def test_init_raises_on_negative_equity() -> None:
    with pytest.raises(ValueError, match="initial_equity"):
        RiskManager(initial_equity=Decimal("-1"))


def test_init_raises_on_zero_risk_pct() -> None:
    with pytest.raises(ValueError, match="risk_per_trade_pct"):
        RiskManager(initial_equity=INITIAL_EQUITY, risk_per_trade_pct=Decimal("0"))


def test_init_raises_on_risk_pct_above_one() -> None:
    with pytest.raises(ValueError, match="risk_per_trade_pct"):
        RiskManager(initial_equity=INITIAL_EQUITY, risk_per_trade_pct=Decimal("1.01"))


def test_init_raises_on_zero_drawdown_pct() -> None:
    with pytest.raises(ValueError, match="max_drawdown_pct"):
        RiskManager(initial_equity=INITIAL_EQUITY, max_drawdown_pct=Decimal("0"))


def test_init_raises_on_drawdown_pct_above_one() -> None:
    with pytest.raises(ValueError, match="max_drawdown_pct"):
        RiskManager(initial_equity=INITIAL_EQUITY, max_drawdown_pct=Decimal("1.01"))


# ── position_size ──────────────────────────────────────────────────────────────


def test_position_size_basic(rm: RiskManager) -> None:
    # 1% of 10,000 = $100 at risk. Entry 100, stop 95 = $5 distance.
    # Size = 100 / 5 = 20.0 units
    size = rm.position_size(
        entry_price=Decimal("100"),
        stop_loss_price=Decimal("95"),
        equity=Decimal("10000"),
    )
    assert size == Decimal("20")


def test_position_size_tight_stop(rm: RiskManager) -> None:
    # 1% of 10,000 = $100 at risk. Entry 100, stop 99 = $1 distance.
    # Size = 100 / 1 = 100 units
    size = rm.position_size(
        entry_price=Decimal("100"),
        stop_loss_price=Decimal("99"),
        equity=Decimal("10000"),
    )
    assert size == Decimal("100")


def test_position_size_short_side(rm: RiskManager) -> None:
    # Short: entry 100, stop 105 = $5 distance (abs). Same result as long.
    size = rm.position_size(
        entry_price=Decimal("100"),
        stop_loss_price=Decimal("105"),
        equity=Decimal("10000"),
    )
    assert size == Decimal("20")


def test_position_size_custom_risk_pct() -> None:
    rm2 = RiskManager(initial_equity=Decimal("10000"), risk_per_trade_pct=Decimal("0.02"))
    # 2% of 10,000 = $200. Entry 100, stop 90 = $10 distance. Size = 20.
    size = rm2.position_size(
        entry_price=Decimal("100"),
        stop_loss_price=Decimal("90"),
        equity=Decimal("10000"),
    )
    assert size == Decimal("20")


def test_position_size_zero_distance_raises(rm: RiskManager) -> None:
    with pytest.raises(ValueError, match="zero"):
        rm.position_size(
            entry_price=Decimal("100"),
            stop_loss_price=Decimal("100"),
            equity=Decimal("10000"),
        )


def test_position_size_zero_equity_raises(rm: RiskManager) -> None:
    with pytest.raises(ValueError, match="equity must be positive"):
        rm.position_size(
            entry_price=Decimal("100"),
            stop_loss_price=Decimal("95"),
            equity=Decimal("0"),
        )


def test_position_size_negative_equity_raises(rm: RiskManager) -> None:
    with pytest.raises(ValueError, match="equity must be positive"):
        rm.position_size(
            entry_price=Decimal("100"),
            stop_loss_price=Decimal("95"),
            equity=Decimal("-500"),
        )
