"""Download daily candles from Yahoo Finance to data/<INSTRUMENT>_D.parquet.

No account needed. Same file naming as fetch_oanda.py, so run_backtest.py
works the same way on either source.

Examples:
    python scripts/fetch_yahoo.py                    # all default pairs
    python scripts/fetch_yahoo.py EUR_USD USD_JPY --start 2005-01-01
"""

from __future__ import annotations

import argparse
import time
from pathlib import Path

import pandas as pd

from fxquant.data.loader import save_parquet
from fxquant.data.quality import check_ohlc, drop_bad_ticks
from fxquant.data.yahoo import DEFAULT_INSTRUMENTS, fetch_daily, yahoo_symbol


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("instruments", nargs="*", default=DEFAULT_INSTRUMENTS, help="e.g. EUR_USD USD_JPY (default: 10 pairs)")
    p.add_argument("--start", default="1990-01-01")
    p.add_argument("--end", default=None)
    p.add_argument("--out-dir", default="data")
    p.add_argument("--pause", type=float, default=1.0, help="seconds between requests")
    p.add_argument("--raw", action="store_true", help="save as downloaded, without dropping bad ticks")
    a = p.parse_args()

    rows, failed = [], []
    for i, inst in enumerate(a.instruments):
        if i:
            time.sleep(a.pause)
        try:
            df = fetch_daily(inst, a.start, a.end)
        except Exception as exc:  # keep going so one bad symbol does not stop the batch
            failed.append(inst)
            print(f"{inst}: FAILED ({exc})")
            continue
        dropped = []
        if not a.raw:
            df, bad = drop_bad_ticks(df)
            dropped = [d.date().isoformat() for d in bad]
        out = save_parquet(df, Path(a.out_dir) / f"{inst}_D.parquet")
        q = check_ohlc(df)
        rows.append(
            {"instrument": inst, "yahoo": yahoo_symbol(inst), "dropped": len(dropped)}
            | {k: v for k, v in q.items() if k != "bad_tick_dates"}
        )
        note = f", dropped bad ticks {', '.join(dropped)}" if dropped else ""
        print(f"{inst}: {q['bars']} bars {q['start']} -> {q['end']} saved to {out}{note}")

    if rows:
        print()
        print(pd.DataFrame(rows).set_index("instrument").to_string())
    if failed:
        raise SystemExit(f"failed: {', '.join(failed)}")


if __name__ == "__main__":
    main()
