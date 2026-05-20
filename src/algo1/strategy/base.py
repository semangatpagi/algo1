from __future__ import annotations

from abc import ABC, abstractmethod

import pandas as pd

from ..core.models import Signal


class Strategy(ABC):
    """
    Abstract interface for all strategies.

    `on_bar` is called once per CLOSED bar. The caller must pass an OHLCV
    DataFrame whose last row is the most recent CLOSED bar — never a
    still-forming bar. This makes look-ahead bias impossible by construction.
    """

    @abstractmethod
    def on_bar(self, ohlcv: pd.DataFrame) -> Signal | None:
        """Return a Signal if there is a setup on the last bar, else None.

        The DataFrame must have columns ``open``, ``high``, ``low``, ``close``
        (``volume`` is optional, currently unused) and a ``DatetimeIndex``
        sorted ascending. The last row is the most recent CLOSED bar.
        """
        ...
