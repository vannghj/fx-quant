"""Time-series momentum with volatility targeting.

Sign of the past `lookback` return, scaled so the position targets
`target_vol` annualized volatility (capped at max_pos).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from fxquant.backtest.metrics import periods_per_year


def tsmom(
    prices: pd.DataFrame,
    lookback: int = 60,
    vol_window: int = 60,
    target_vol: float = 0.10,
    max_pos: float = 1.0,
) -> pd.Series:
    close = prices["close"]
    ret = close.pct_change()
    direction = np.sign(close / close.shift(lookback) - 1.0)
    ann_vol = ret.rolling(vol_window).std() * np.sqrt(periods_per_year(close.index))
    size = (target_vol / ann_vol).clip(upper=max_pos)
    sig = (direction * size).fillna(0.0)
    return sig.rename("signal")
