"""Moving-average crossover (trend following)."""

from __future__ import annotations

import pandas as pd


def ma_cross(prices: pd.DataFrame, fast: int = 50, slow: int = 200, long_only: bool = False) -> pd.Series:
    """+1 when fast MA > slow MA, -1 (or 0 if long_only) otherwise.

    Uses only data up to each bar's close; the engine shifts it by one bar.
    """
    if fast >= slow:
        raise ValueError("fast must be < slow")
    close = prices["close"]
    f = close.rolling(fast).mean()
    s = close.rolling(slow).mean()
    sig = (f > s).astype(float) - (0.0 if long_only else (f < s).astype(float))
    sig[s.isna()] = 0.0
    return sig.rename("signal")
