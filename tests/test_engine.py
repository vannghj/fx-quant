import numpy as np
import pandas as pd
import pytest

from fxquant.backtest import run_backtest, summarize
from fxquant.data import synthetic_ohlc
from fxquant.instruments import get_instrument
from fxquant.strategies import ma_cross, tsmom


@pytest.fixture
def prices():
    return synthetic_ohlc(n_bars=600, seed=1)


def test_no_lookahead_perfect_foresight_is_not_rewarded(prices):
    """A signal equal to the *current* bar's return direction would be a
    perfect predictor if the engine did not shift it. After the 1-bar shift
    it should be useless on a random walk."""
    inst = get_instrument("EUR_USD", spread_pips=0.0)
    cheat = np.sign(prices["close"].pct_change()).fillna(0.0)
    res = run_backtest(prices, cheat, inst)
    assert abs(summarize(res)["sharpe"]) < 1.5


def test_future_signal_would_win(prices):
    """Sanity check the other way: a signal that peeks at the NEXT bar
    (shift(-1)) must look amazing, proving the engine applies signals at t+1."""
    inst = get_instrument("EUR_USD", spread_pips=0.0)
    peek = np.sign(prices["close"].pct_change().shift(-1)).fillna(0.0)
    res = run_backtest(prices, peek, inst)
    assert summarize(res)["sharpe"] > 5


def test_costs_reduce_returns(prices):
    sig = ma_cross(prices, fast=5, slow=20)
    free = run_backtest(prices, sig, get_instrument("EUR_USD", spread_pips=0.0))
    paid = run_backtest(prices, sig, get_instrument("EUR_USD", spread_pips=2.0))
    assert paid.equity.iloc[-1] < free.equity.iloc[-1]
    assert paid.costs.sum() > 0


def test_flat_signal_is_flat(prices):
    res = run_backtest(prices, pd.Series(0.0, index=prices.index), get_instrument("EUR_USD"))
    assert res.equity.iloc[-1] == pytest.approx(1.0)


def test_jpy_pip_size():
    assert get_instrument("USD_JPY").pip_size == 0.01
    assert get_instrument("EUR_USD").pip_size == 0.0001
    assert get_instrument("XAU_USD").pip_size == 0.01


def test_tsmom_respects_cap(prices):
    sig = tsmom(prices, max_pos=0.5)
    assert sig.abs().max() <= 0.5 + 1e-12
