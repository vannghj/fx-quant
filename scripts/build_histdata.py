"""Build M5/M15 parquet files from HistData.com 1-minute zips.

1. Download "Generic ASCII" -> "1-Minute Bar Quotes" zips from
   https://www.histdata.com/download-free-forex-data/ into data/histdata/
2. Run:
       python scripts/build_histdata.py                     # M5 and M15
       python scripts/build_histdata.py --timeframes 5min 15min 1h --keep-m1
3. Backtest:
       python scripts/run_backtest.py --data data/EUR_USD_M5.parquet --symbol EUR_USD --strategy ma_cross

Bars are in UTC, built from BID prices. Nothing is dropped: the bad-tick
rule in fxquant.data.quality is tuned for daily bars, and on 1-minute data
it flags real news and rollover moves (checked on 2022-2025 EUR_USD and
XAU_USD), so removing them would make intraday backtests look calmer than
the market was.
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

import pandas as pd

from fxquant.data.histdata import load_histdata_dir
from fxquant.data.loader import resample_ohlc, save_parquet
from fxquant.data.quality import check_ohlc


def timeframe_label(rule: str) -> str:
    """'5min' -> 'M5', '15min' -> 'M15', '1h' -> 'H1', '4h' -> 'H4'."""
    m = re.fullmatch(r"(\d+)\s*(min|t|h)", rule.strip().lower())
    if not m:
        raise ValueError(f"unsupported timeframe {rule!r}; use e.g. 5min, 15min, 1h, 4h")
    n, unit = m.groups()
    return f"{'M' if unit in ('min', 't') else 'H'}{int(n)}"


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--in-dir", default="data/histdata")
    p.add_argument("--out-dir", default="data")
    p.add_argument("--timeframes", nargs="+", default=["5min", "15min"])
    p.add_argument("--keep-m1", action="store_true", help="also save the 1-minute bars")
    a = p.parse_args()

    in_dir = Path(a.in_dir)
    if not any(in_dir.glob("*.zip")):
        raise SystemExit(f"no .zip files in {in_dir}/ - download HistData 'Generic ASCII' M1 zips there first")

    labels = {rule: timeframe_label(rule) for rule in a.timeframes}
    rows = []
    for inst, m1 in load_histdata_dir(in_dir).items():
        years = sorted(m1.index.year.unique())
        print(f"{inst}: {len(m1):,} M1 bars, years {years[0]}-{years[-1]} ({len(years)} years present)")
        if a.keep_m1:
            save_parquet(m1, Path(a.out_dir) / f"{inst}_M1.parquet")
        for rule, label in labels.items():
            bars = resample_ohlc(m1, rule)
            out = save_parquet(bars, Path(a.out_dir) / f"{inst}_{label}.parquet")
            q = check_ohlc(bars)
            rows.append({"file": out.name, **{k: q[k] for k in ("start", "end", "bars", "years", "flat_pct", "bad_ohlc", "nan_bars", "gaps", "max_gap_days")}})

    print()
    print(pd.DataFrame(rows).set_index("file").to_string())


if __name__ == "__main__":
    main()
