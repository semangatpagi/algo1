from decimal import Decimal

import pytest

from algo1.core.types import Timeframe
from algo1.strategy.ma_crossover import MACrossover


def _mc(**kwargs: object) -> MACrossover:
    params: dict[str, object] = {
        "symbol": "BTC-PERP",
        "timeframe": Timeframe.H1,
        "strategy_id": "ma_cross_test",
    }
    params.update(kwargs)
    return MACrossover(**params)  # type: ignore[arg-type]


def test_construction_sets_defaults() -> None:
    mc = _mc()
    assert mc.symbol == "BTC-PERP"
    assert mc.timeframe == Timeframe.H1
    assert mc.strategy_id == "ma_cross_test"
    assert mc.fast_period == 20
    assert mc.slow_period == 50
    assert mc.stop_loss_pct == Decimal("0.02")


def test_construction_accepts_custom_params() -> None:
    mc = _mc(fast_period=5, slow_period=13, stop_loss_pct=Decimal("0.05"))
    assert mc.fast_period == 5
    assert mc.slow_period == 13
    assert mc.stop_loss_pct == Decimal("0.05")


def test_fast_must_be_less_than_slow() -> None:
    with pytest.raises(ValueError, match="fast_period"):
        _mc(fast_period=50, slow_period=50)
    with pytest.raises(ValueError, match="fast_period"):
        _mc(fast_period=60, slow_period=50)


def test_periods_must_be_positive() -> None:
    with pytest.raises(ValueError, match="fast_period"):
        _mc(fast_period=0, slow_period=50)
    with pytest.raises(ValueError, match="fast_period"):
        _mc(fast_period=1, slow_period=0)


def test_stop_loss_pct_must_be_in_open_unit_interval() -> None:
    with pytest.raises(ValueError, match="stop_loss_pct"):
        _mc(stop_loss_pct=Decimal("0"))
    with pytest.raises(ValueError, match="stop_loss_pct"):
        _mc(stop_loss_pct=Decimal("1"))
