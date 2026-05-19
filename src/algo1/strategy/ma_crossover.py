from __future__ import annotations

from decimal import Decimal

import pandas as pd

from ..core.models import Signal
from ..core.types import Symbol, Timeframe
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
        # Real signal logic added in a later task.
        return None
