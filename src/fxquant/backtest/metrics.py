"""Performance metrics."""

from __future__ import annotations

import numpy as np
import pandas as pd

from fxquant.backtest.engine import BacktestResult


def periods_per_year(index: pd.DatetimeIndex) -> float:
    if len(index) < 2:
        return 252.0
    span_years = (index[-1] - index[0]).total_seconds() / (365.25 * 86400)
    return (len(index) - 1) / span_years if span_years > 0 else 252.0


def max_drawdown(equity: pd.Series) -> float:
    peak = equity.cummax()
    return float((equity / peak - 1.0).min())


def summarize(result: BacktestResult) -> dict:
    r = result.returns
    ppy = periods_per_year(r.index)
    years = len(r) / ppy if ppy else np.nan
    final = float(result.equity.iloc[-1])
    cagr = final ** (1 / years) - 1 if years and final > 0 else -1.0
    vol = float(r.std() * np.sqrt(ppy))
    sharpe = float(r.mean() / r.std() * np.sqrt(ppy)) if r.std() > 0 else 0.0
    changes = result.position.diff().fillna(result.position)
    n_trades = int((changes != 0).sum())
    return {
        "bars": len(r),
        "years": round(years, 2),
        "total_return": round(final - 1, 4),
        "cagr": round(cagr, 4),
        "ann_vol": round(vol, 4),
        "sharpe": round(sharpe, 2),
        "max_drawdown": round(max_drawdown(result.equity), 4),
        "n_trades": n_trades,
        "annual_turnover": round(float(result.turnover.sum() / years), 2) if years else np.nan,
        "cost_drag_ann": round(float(result.costs.sum() / years), 4) if years else np.nan,
        "time_in_market": round(float((result.position != 0).mean()), 3),
    }
