from decimal import Decimal

import numpy as np
import pandas as pd
import pytest

from algo1.core.types import Side, Timeframe
from algo1.strategy.ma_crossover import MACrossover
from tests.fixtures import ohlcv_from_closes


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


# ── on_bar: warmup / no-signal ────────────────────────────────────────────────


def test_on_bar_returns_none_during_warmup() -> None:
    mc = _mc()
    df = ohlcv_from_closes(np.linspace(100, 110, 30))  # 30 < slow_period + 1
    assert mc.on_bar(df) is None


def test_on_bar_returns_none_on_flat_market() -> None:
    mc = _mc()
    df = ohlcv_from_closes(np.full(120, 100.0))  # constant price, no crossover
    assert mc.on_bar(df) is None


def test_on_bar_returns_none_when_already_crossed() -> None:
    """Anti-spam: after a cross, subsequent bars where fast > slow persists must not emit."""
    # Cross happens early in the rise; last bar is far past it (no fresh transition)
    mc = _mc()
    closes = np.concatenate([np.linspace(100, 50, 60), np.linspace(50, 130, 80)])
    df = ohlcv_from_closes(closes)
    assert mc.on_bar(df) is None


# ── on_bar: golden cross → LONG ───────────────────────────────────────────────


def test_on_bar_golden_cross_emits_long(golden_cross_ohlcv: pd.DataFrame) -> None:
    mc = _mc()
    signal = mc.on_bar(golden_cross_ohlcv)
    assert signal is not None
    assert signal.side == Side.LONG
    assert signal.symbol == "BTC-PERP"
    assert signal.timeframe == Timeframe.H1
    assert signal.strategy_id == "ma_cross_test"
    assert signal.take_profit_price is None
    entry = Decimal(str(float(golden_cross_ohlcv["close"].iloc[-1])))
    assert signal.stop_loss_price == entry * (Decimal(1) - Decimal("0.02"))
    assert signal.stop_loss_price < entry


def test_on_bar_signal_timestamp_is_last_bar(golden_cross_ohlcv: pd.DataFrame) -> None:
    mc = _mc()
    signal = mc.on_bar(golden_cross_ohlcv)
    assert signal is not None
    expected = pd.Timestamp(golden_cross_ohlcv.index[-1]).to_pydatetime()
    assert signal.timestamp == expected


# ── on_bar: death cross → SHORT ───────────────────────────────────────────────


def test_on_bar_death_cross_emits_short(death_cross_ohlcv: pd.DataFrame) -> None:
    mc = _mc()
    signal = mc.on_bar(death_cross_ohlcv)
    assert signal is not None
    assert signal.side == Side.SHORT
    entry = Decimal(str(float(death_cross_ohlcv["close"].iloc[-1])))
    assert signal.stop_loss_price == entry * (Decimal(1) + Decimal("0.02"))
    assert signal.stop_loss_price > entry


# ── on_bar: custom params honoured ────────────────────────────────────────────


def test_on_bar_custom_stop_loss_pct(golden_cross_ohlcv: pd.DataFrame) -> None:
    mc = _mc(stop_loss_pct=Decimal("0.05"))
    signal = mc.on_bar(golden_cross_ohlcv)
    assert signal is not None
    entry = Decimal(str(float(golden_cross_ohlcv["close"].iloc[-1])))
    assert signal.stop_loss_price == entry * (Decimal(1) - Decimal("0.05"))
