"""Vectorized single-instrument backtest.

Conventions (read these before trusting any result):
- `signal` at bar t is the target position decided with data up to the
  CLOSE of bar t. It is applied from bar t+1 (shifted by one bar), so the
  strategy never trades on information it could not have had.
- Position is a fraction of equity in notional terms, in [-1, 1],
  then multiplied by `leverage`.
- Costs: every change in position pays half the spread (in price terms,
  converted to a return) plus an optional commission rate on notional.
- Not modeled yet: swap/rollover, slippage beyond spread, spread widening
  around news, weekend gaps on stops. Add them before going live.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from fxquant.instruments import Instrument


@dataclass
class BacktestResult:
    returns: pd.Series  # net per-bar strategy returns
    gross_returns: pd.Series
    costs: pd.Series
    position: pd.Series  # position actually held during each bar
    equity: pd.Series  # cumulative equity starting at 1.0

    @property
    def turnover(self) -> pd.Series:
        return self.position.diff().abs().fillna(self.position.abs())


def run_backtest(
    prices: pd.DataFrame,
    signal: pd.Series,
    instrument: Instrument,
    leverage: float = 1.0,
    commission_rate: float = 0.0,
) -> BacktestResult:
    if not signal.index.equals(prices.index):
        signal = signal.reindex(prices.index)
    close = prices["close"]
    signal = signal.clip(-1.0, 1.0).fillna(0.0)

    position = signal.shift(1).fillna(0.0) * leverage
    bar_ret = close.pct_change().fillna(0.0)
    gross = position * bar_ret

    trade_size = position.diff().abs().fillna(position.abs())
    half_spread_ret = (instrument.spread_pips * instrument.pip_size / 2.0) / close
    costs = trade_size * (half_spread_ret + commission_rate)

    net = gross - costs
    equity = (1.0 + net).cumprod()
    if (equity <= 0).any():
        first = equity.index[np.argmax(equity.values <= 0)]
        equity.loc[first:] = 0.0
        net.loc[first:] = 0.0
    return BacktestResult(returns=net, gross_returns=gross, costs=costs, position=position, equity=equity)
