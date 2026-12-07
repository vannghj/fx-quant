"""Random-walk OHLC data for pipeline tests.

Returns are i.i.d., so no strategy has a real edge on this data. Use it to
check the code runs and the engine has no lookahead, never to judge a strategy.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def synthetic_ohlc(
    n_bars: int = 2500,
    seed: int | None = 42,
    start: str = "2015-01-01",
    freq: str = "B",
    start_price: float = 1.10,
    annual_vol: float = 0.08,
    periods_per_year: float = 261.0,
) -> pd.DataFrame:
    """Geometric random walk shaped like a daily FX series (EUR/USD-ish).

    Default: 2500 business days (~10 years), 8% annualized vol.
    Open is the previous close; high/low extend beyond open/close by a
    random intrabar range, so high >= max(open, close) and low <= min(open, close).
    """
    rng = np.random.default_rng(seed)
    index = pd.date_range(start=start, periods=n_bars, freq=freq, name="time")

    bar_vol = annual_vol / np.sqrt(periods_per_year)
    log_ret = rng.normal(0.0, bar_vol, n_bars)
    log_ret[0] = 0.0
    close = start_price * np.exp(np.cumsum(log_ret))
    open_ = np.concatenate([[start_price], close[:-1]])

    wick = np.abs(rng.normal(0.0, bar_vol / 2, (2, n_bars)))
    high = np.maximum(open_, close) * (1.0 + wick[0])
    low = np.minimum(open_, close) * (1.0 - wick[1])
    volume = rng.integers(1_000, 10_000, n_bars).astype(float)

    return pd.DataFrame(
        {"open": open_, "high": high, "low": low, "close": close, "volume": volume},
        index=index,
    )
