"""Run a strategy backtest and print metrics + save an equity chart.

Examples:
    # offline smoke test on synthetic data
    python scripts/run_backtest.py --synthetic --strategy ma_cross

    # real data downloaded by fetch_oanda.py or a Dukascopy CSV
    python scripts/run_backtest.py --data data/EUR_USD_D.parquet --symbol EUR_USD --strategy tsmom
    python scripts/run_backtest.py --data EURUSD.csv --symbol EUR_USD --strategy ma_cross --param fast=20 --param slow=100
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from fxquant.backtest import run_backtest, summarize
from fxquant.data import load_csv, load_parquet, resample_ohlc, synthetic_ohlc
from fxquant.instruments import get_instrument
from fxquant.plotting import plot_equity
from fxquant.strategies import STRATEGIES


def _parse_params(items: list[str]) -> dict:
    out = {}
    for item in items:
        k, v = item.split("=", 1)
        try:
            out[k] = json.loads(v)
        except json.JSONDecodeError:
            out[k] = v
    return out


def main() -> None:
    p = argparse.ArgumentParser()
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument("--data", help="path to .parquet or .csv OHLC file")
    src.add_argument("--synthetic", action="store_true", help="use random-walk data (pipeline test only)")
    p.add_argument("--symbol", default="EUR_USD")
    p.add_argument("--strategy", choices=sorted(STRATEGIES), default="ma_cross")
    p.add_argument("--param", action="append", default=[], help="strategy param, e.g. fast=20")
    p.add_argument("--resample", default=None, help="e.g. 1D, 4h")
    p.add_argument("--spread-pips", type=float, default=None)
    p.add_argument("--leverage", type=float, default=1.0)
    p.add_argument("--out-dir", default="reports")
    a = p.parse_args()

    if a.synthetic:
        prices = synthetic_ohlc()
    elif a.data.endswith(".parquet"):
        prices = load_parquet(a.data)
    else:
        prices = load_csv(a.data)
    if a.resample:
        prices = resample_ohlc(prices, a.resample)

    inst = get_instrument(a.symbol, a.spread_pips)
    params = _parse_params(a.param)
    signal = STRATEGIES[a.strategy](prices, **params)
    result = run_backtest(prices, signal, inst, leverage=a.leverage)

    stats = summarize(result)
    print(f"{a.strategy} on {inst.symbol} (spread {inst.spread_pips} pips, leverage {a.leverage}x) params={params}")
    for k, v in stats.items():
        print(f"  {k:>16}: {v}")

    chart = plot_equity(result, f"{a.strategy} {inst.symbol}", Path(a.out_dir) / f"{a.strategy}_{inst.symbol}.png")
    print(f"chart saved to {chart}")


if __name__ == "__main__":
    main()
