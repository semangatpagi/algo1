import pandas as pd
import pytest

from algo1.strategy.base import Strategy


def test_strategy_cannot_be_instantiated_directly() -> None:
    with pytest.raises(TypeError):
        Strategy()  # type: ignore[abstract]


def test_subclass_without_on_bar_cannot_instantiate() -> None:
    class Incomplete(Strategy):
        pass

    with pytest.raises(TypeError):
        Incomplete()  # type: ignore[abstract]


def test_subclass_with_on_bar_instantiates_and_returns_none() -> None:
    class NullStrategy(Strategy):
        def on_bar(self, ohlcv: pd.DataFrame) -> None:
            return None

    strat = NullStrategy()
    assert strat.on_bar(pd.DataFrame({"close": [1.0, 2.0]})) is None
