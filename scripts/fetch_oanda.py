"""Download OANDA candles to data/<INSTRUMENT>_<GRAN>.parquet.

Example:
    python scripts/fetch_oanda.py EUR_USD --granularity D --start 2010-01-01
"""

from __future__ import annotations

import argparse
from pathlib import Path

from dotenv import load_dotenv

from fxquant.data.loader import save_parquet
from fxquant.data.oanda import fetch_candles


def main() -> None:
    load_dotenv()
    p = argparse.ArgumentParser()
    p.add_argument("instrument", help="e.g. EUR_USD")
    p.add_argument("--granularity", default="D")
    p.add_argument("--start", default="2010-01-01")
    p.add_argument("--end", default=None)
    p.add_argument("--out-dir", default="data")
    a = p.parse_args()

    df = fetch_candles(a.instrument, a.granularity, a.start, a.end)
    out = Path(a.out_dir) / f"{a.instrument}_{a.granularity}.parquet"
    save_parquet(df, out)
    print(f"saved {len(df)} bars {df.index[0]} -> {df.index[-1]} to {out}")


if __name__ == "__main__":
    main()
