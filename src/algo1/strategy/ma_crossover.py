from __future__ import annotations

from decimal import Decimal

import pandas as pd

from ..core.models import Signal
from ..core.types import Side, Symbol, Timeframe
from .base import Strategy


class MACrossover(Strategy):
    """
    EMA fast/slow crossover. Stop-and-reverse: LONG on golden cross,
    SHORT on death cross. Emits a Signal ONLY on the crossover bar
    (a fresh transition), never every bar the condition holds.

    Stop loss is a fixed percentage from entry. Take profit is unused
    (exit happens via the opposite crossover).
    """

    def __init__(
        self,
        symbol: Symbol,
        timeframe: Timeframe,
        strategy_id: str,
        fast_period: int = 20,
        slow_period: int = 50,
        stop_loss_pct: Decimal = Decimal("0.02"),
    ) -> None:
        super().__init__()
        if not (0 < fast_period < slow_period):
            raise ValueError(
                f"fast_period must be > 0 and < slow_period "
                f"(got fast_period={fast_period}, slow_period={slow_period})"
            )
        if not (Decimal(0) < stop_loss_pct < Decimal(1)):
            raise ValueError(
                f"stop_loss_pct must be in (0, 1), got {stop_loss_pct}"
            )

        self.symbol = symbol
        self.timeframe = timeframe
        self.strategy_id = strategy_id
        self.fast_period = fast_period
        self.slow_period = slow_period
        self.stop_loss_pct = stop_loss_pct

    def on_bar(self, ohlcv: pd.DataFrame) -> Signal | None:
        # Need the current bar plus the previous one to detect a transition.
        if len(ohlcv) < self.slow_period + 1:
            return None

        close = ohlcv["close"]
        fast = close.ewm(span=self.fast_period, adjust=False).mean()
        slow = close.ewm(span=self.slow_period, adjust=False).mean()

        fast_prev = float(fast.iloc[-2])
        fast_now = float(fast.iloc[-1])
        slow_prev = float(slow.iloc[-2])
        slow_now = float(slow.iloc[-1])

        if fast_prev <= slow_prev and fast_now > slow_now:
            side = Side.LONG
        elif fast_prev >= slow_prev and fast_now < slow_now:
            side = Side.SHORT
        else:
            return None

        entry_price = Decimal(str(float(close.iloc[-1])))
        if side == Side.LONG:
            stop_loss_price = entry_price * (Decimal(1) - self.stop_loss_pct)
            note = f"golden cross {self.fast_period}/{self.slow_period} EMA"
        else:
            stop_loss_price = entry_price * (Decimal(1) + self.stop_loss_pct)
            note = f"death cross {self.fast_period}/{self.slow_period} EMA"

        timestamp = pd.Timestamp(ohlcv.index[-1]).to_pydatetime()

        return Signal(
            symbol=self.symbol,
            side=side,
            timestamp=timestamp,
            strategy_id=self.strategy_id,
            timeframe=self.timeframe,
            stop_loss_price=stop_loss_price,
            take_profit_price=None,
            notes=note,
        )
