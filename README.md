# fx-quant

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/vannghj/fx-quant/blob/main/notebooks/quickstart.ipynb)

Base project for forex quant research in Python: load data, run a vectorized
backtest with realistic costs, and test sample strategies.

> Research and education only. Not investment advice. Retail forex margin
> trading through offshore brokers is not licensed in Vietnam; check the law
> and use a properly regulated broker before trading real money.

## Structure

```
src/fxquant/
  instruments.py        pip size, default spreads per pair
  data/loader.py        load CSV/parquet -> normalized OHLC, resample
  data/oanda.py         download candles from OANDA v20 API
  data/synthetic.py     random-walk data for pipeline tests
  backtest/engine.py    vectorized backtest (1-bar signal delay, spread costs)
  backtest/metrics.py   CAGR, Sharpe, max drawdown, turnover, cost drag
  strategies/           ma_cross, tsmom (vol-targeted time-series momentum)
  plotting.py           equity + drawdown chart
scripts/
  fetch_oanda.py        download data to data/
  run_backtest.py       run a strategy, print metrics, save chart to reports/
tests/                  engine sanity tests (lookahead, costs)
```

## Setup

Requires Python 3.10+.

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
pytest
```

## Quick start

Smoke test on synthetic data (no account needed):

```powershell
python scripts/run_backtest.py --synthetic --strategy ma_cross
```

### Real data

Option A: OANDA practice account (free). Copy `.env.example` to `.env`,
add your API key, then:

```powershell
python scripts/fetch_oanda.py EUR_USD --granularity D --start 2010-01-01
python scripts/run_backtest.py --data data/EUR_USD_D.parquet --symbol EUR_USD --strategy tsmom
```

Option B: Dukascopy historical export (CSV with `Gmt time,Open,High,Low,Close,Volume`):

```powershell
python scripts/run_backtest.py --data EURUSD_Candlestick_1_D.csv --symbol EUR_USD --strategy ma_cross --param fast=20 --param slow=100
```

## Backtest conventions

- Signal at bar `t` uses data up to the close of `t` and is applied from `t+1`.
- Position is a fraction of equity (`-1..1`) times `--leverage`.
- Each position change pays half the spread. Default spreads live in
  `instruments.py`; override with `--spread-pips`.
- Not modeled yet: swap/rollover, extra slippage, news spread widening.

## Adding a strategy

Write a function `(prices: DataFrame, **params) -> Series` returning target
position in `[-1, 1]` per bar, then register it in `strategies/__init__.py`.

## Roadmap

- [ ] Swap/rollover costs
- [ ] Multi-pair portfolio backtest (G10 basket)
- [ ] Walk-forward / out-of-sample evaluation
- [ ] Carry strategy (needs interest rate data)
- [ ] Paper trading on OANDA practice
