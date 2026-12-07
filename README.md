# fx-quant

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
tests/                  engine sanity tests (lookahead, costs), data loader tests
```

## Setup

Requires Python 3.10+. Clone the repo into a folder that is not synced by
iCloud or OneDrive (on macOS, not inside Desktop or Documents if those are
synced), for example `~/Projects/fx-quant`. See [Troubleshooting](#troubleshooting).

macOS / Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
pytest
```

Windows (PowerShell):

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
pytest
```

Activate the virtual environment in every new terminal before running the
commands below (`source .venv/bin/activate` on macOS/Linux,
`.venv\Scripts\Activate.ps1` on Windows). From then on the commands are the
same on every platform.

## Quick start

Smoke test on synthetic data (no account needed):

```bash
python scripts/run_backtest.py --synthetic --strategy ma_cross
python scripts/run_backtest.py --synthetic --strategy tsmom
```

Metrics print to the terminal and the equity chart is saved to `reports/`.
Open it with `open reports/ma_cross_EUR_USD.png` on macOS or
`start reports\ma_cross_EUR_USD.png` on Windows.

Change strategy parameters with `--param`:

```bash
python scripts/run_backtest.py --synthetic --strategy ma_cross --param fast=20 --param slow=100
```

Synthetic data is a random walk, so a Sharpe near zero is expected. It only
checks that the pipeline works.

### Real data

Option A: OANDA practice account (free). Copy `.env.example` to `.env`
(`cp .env.example .env` on macOS/Linux, `Copy-Item .env.example .env` on
Windows), add your API key, then:

```bash
python scripts/fetch_oanda.py EUR_USD --granularity D --start 2010-01-01
python scripts/run_backtest.py --data data/EUR_USD_D.parquet --symbol EUR_USD --strategy tsmom
```

Option B: Dukascopy historical export (CSV with `Gmt time,Open,High,Low,Close,Volume`):

```bash
python scripts/run_backtest.py --data EURUSD_Candlestick_1_D.csv --symbol EUR_USD --strategy ma_cross --param fast=20 --param slow=100
```

Intraday files can be resampled on load, e.g. `--resample 4h`.

## Backtest conventions

- Signal at bar `t` uses data up to the close of `t` and is applied from `t+1`.
- Position is a fraction of equity (`-1..1`) times `--leverage`.
- Each position change pays half the spread. Default spreads live in
  `instruments.py`; override with `--spread-pips`.
- Not modeled yet: swap/rollover, extra slippage, news spread widening.

## Adding a strategy

Write a function `(prices: DataFrame, **params) -> Series` returning target
position in `[-1, 1]` per bar, then register it in `strategies/__init__.py`.

## Troubleshooting

- `ModuleNotFoundError: No module named 'fxquant'` on macOS although
  `pip install -e .` succeeded: the repo is probably inside an iCloud-synced
  folder. iCloud marks the files in `.venv` as hidden, and recent Python
  versions skip hidden `.pth` files, which is how the editable install is
  found. Move the repo out of the synced folder, delete `.venv` and run the
  setup again.
- `command not found: python` on macOS: the virtual environment is not
  active. Run `source .venv/bin/activate` first, or use `python3` to create it.

## Roadmap

- [ ] Swap/rollover costs
- [ ] Multi-pair portfolio backtest (G10 basket)
- [ ] Walk-forward / out-of-sample evaluation
- [ ] Carry strategy (needs interest rate data)
- [ ] Paper trading on OANDA practice
