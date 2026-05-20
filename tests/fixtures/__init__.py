from __future__ import annotations

import numpy as np
import pandas as pd

# Must match MACrossover defaults — keep in sync if those defaults change.
FAST_PERIOD = 20
SLOW_PERIOD = 50


def ohlcv_from_closes(closes: np.ndarray) -> pd.DataFrame:
    """Build an OHLCV DataFrame from a close series (OHLC all = close)."""
    idx = pd.date_range("2026-01-01", periods=len(closes), freq="h")
    c = pd.Series(closes, index=idx, dtype="float64")
    return pd.DataFrame({"open": c, "high": c, "low": c, "close": c}, index=idx)


def golden_cross_df() -> pd.DataFrame:
    """OHLCV sliced so the LAST bar is exactly a 20/50 EMA golden cross."""
    closes = np.concatenate([np.linspace(100, 50, 60), np.linspace(50, 130, 60)])
    df = ohlcv_from_closes(closes)
    fast = df["close"].ewm(span=FAST_PERIOD, adjust=False).mean()
    slow = df["close"].ewm(span=SLOW_PERIOD, adjust=False).mean()
    cross = (fast > slow) & (fast.shift(1) <= slow.shift(1))
    arr = cross.to_numpy()
    assert arr.any(), "fixture must contain a golden cross"
    pos = int(arr.argmax())
    return df.iloc[: pos + 1]


def death_cross_df() -> pd.DataFrame:
    """OHLCV sliced so the LAST bar is exactly a 20/50 EMA death cross."""
    closes = np.concatenate([np.linspace(50, 130, 60), np.linspace(130, 50, 60)])
    df = ohlcv_from_closes(closes)
    fast = df["close"].ewm(span=FAST_PERIOD, adjust=False).mean()
    slow = df["close"].ewm(span=SLOW_PERIOD, adjust=False).mean()
    cross = (fast < slow) & (fast.shift(1) >= slow.shift(1))
    arr = cross.to_numpy()
    assert arr.any(), "fixture must contain a death cross"
    pos = int(arr.argmax())
    return df.iloc[: pos + 1]
