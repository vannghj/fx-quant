"""Sanity checks for OHLC data before trusting a backtest on it."""

from __future__ import annotations

import numpy as np
import pandas as pd


def find_bad_ticks(df: pd.DataFrame, spike_sigma: float = 6.0) -> pd.DatetimeIndex:
    """Bars that look like data errors rather than real moves.

    A bar is flagged when all of these hold:
    1. its close-to-close move is larger than `spike_sigma` robust sigmas,
    2. the next bar undoes it (the two-bar net move is under 25% of the spike),
    3. the bar itself looks wrong: either its open is already displaced in the
       spike's direction (the whole bar is misplaced, e.g. a misdated bar), or
       its close sits exactly on the bar's high or low.

    Rule 3 keeps real crisis whipsaws (big move, then partial rebound) that
    rules 1 and 2 alone would remove.
    """
    close = df["close"]
    ret = np.log(close).diff()
    sigma = 1.4826 * ret.abs().median()
    if not sigma > 0:
        return pd.DatetimeIndex([], name=df.index.name)
    net = np.log(close.shift(-1) / close.shift(1))
    spike = (ret.abs() > spike_sigma * sigma) & (net.abs() < 0.25 * ret.abs())

    open_gap = np.log(df["open"] / close.shift(1))
    displaced = (np.sign(open_gap) == np.sign(ret)) & (open_gap.abs() > 0.5 * ret.abs())
    at_extreme = np.isclose(close, df["high"], rtol=0, atol=1e-12) | np.isclose(close, df["low"], rtol=0, atol=1e-12)
    flagged = spike & (displaced | at_extreme)
    return df.index[flagged.fillna(False).to_numpy()]


def drop_bad_ticks(df: pd.DataFrame, spike_sigma: float = 6.0) -> tuple[pd.DataFrame, pd.DatetimeIndex]:
    """Return (cleaned frame, dropped dates)."""
    bad = find_bad_ticks(df, spike_sigma)
    return df.drop(index=bad), bad


def check_ohlc(df: pd.DataFrame, spike_sigma: float = 6.0, gap_days: int = 7) -> dict:
    """Summarize data problems that distort backtests.

    - flat_pct: share of bars with high == low (often only a close was recorded).
    - bad_ohlc: bars where high/low do not contain open/close.
    - bad_ticks: bars find_bad_ticks flags as data errors.
    - gaps: holes longer than `gap_days` calendar days between bars.
    """
    close = df["close"]
    ret = np.log(close).diff().dropna()
    bad = find_bad_ticks(df, spike_sigma)
    hi_ok = df["high"] >= df[["open", "close"]].max(axis=1) - 1e-12
    lo_ok = df["low"] <= df[["open", "close"]].min(axis=1) + 1e-12
    step = df.index.to_series().diff().dt.days

    return {
        "start": df.index[0].date().isoformat(),
        "end": df.index[-1].date().isoformat(),
        "bars": len(df),
        "years": round((df.index[-1] - df.index[0]).days / 365.25, 1),
        "flat_pct": round(float((df["high"] == df["low"]).mean() * 100), 1),
        "bad_ohlc": int((~(hi_ok & lo_ok)).sum()),
        "nan_bars": int(df[["open", "high", "low", "close"]].isna().any(axis=1).sum()),
        "bad_ticks": len(bad),
        "bad_tick_dates": [d.date().isoformat() for d in bad],
        "max_abs_ret_pct": round(float(ret.abs().max() * 100), 2),
        "max_ret_date": ret.abs().idxmax().date().isoformat(),
        "gaps": int((step > gap_days).sum()),
        "max_gap_days": int(step.max()) if len(step.dropna()) else 0,
    }
