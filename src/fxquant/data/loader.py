"""Load OHLC data from CSV/parquet into one normalized shape, and resample it.

Normalized OHLC frame:
- index: tz-naive DatetimeIndex in UTC, named "time", sorted, no duplicates
- columns: lowercase "open", "high", "low", "close" (float), plus "volume" if present
"""

from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

OHLC = ["open", "high", "low", "close"]

# Column names (lowercased) that may hold the bar timestamp.
_TIME_COLUMNS = ["gmt time", "local time", "time", "datetime", "timestamp", "date"]

# Dukascopy exports, e.g. "01.02.2020 00:00:00.000" (day first) and
# "01.02.2020 00:00:00.000 GMT+0700" for the "Local time" variant.
_DUKASCOPY_FORMATS = ["%d.%m.%Y %H:%M:%S.%f", "%d.%m.%Y %H:%M:%S.%f GMT%z", "%d.%m.%Y %H:%M:%S"]


def _parse_times(values: pd.Series) -> pd.DatetimeIndex:
    """Parse timestamps to a tz-naive UTC DatetimeIndex.

    Dukascopy's day-first format is tried explicitly first, so "01.02.2020"
    is read as 1 Feb 2020 and never silently as 2 Jan.
    """
    sample = str(values.iloc[0]).strip()
    if re.match(r"^\d{2}\.\d{2}\.\d{4}", sample):
        for fmt in _DUKASCOPY_FORMATS:
            try:
                parsed = pd.to_datetime(values, format=fmt, utc=True)
                break
            except ValueError:
                continue
        else:
            raise ValueError(f"unrecognized Dukascopy timestamp format: {sample!r}")
    else:
        parsed = pd.to_datetime(values, utc=True)
    return pd.DatetimeIndex(parsed).tz_localize(None)


def normalize_ohlc(df: pd.DataFrame, drop_flat: bool = True) -> pd.DataFrame:
    """Return a normalized OHLC frame (see module docstring).

    drop_flat: drop bars with zero volume and high == low. Dukascopy exports
    include such bars for weekends and holidays when flats are not filtered;
    keeping them adds fake zero-return bars and skews annualization.
    """
    out = df.copy()
    out.columns = [str(c).strip().lower() for c in out.columns]

    if not isinstance(out.index, pd.DatetimeIndex):
        time_col = next((c for c in _TIME_COLUMNS if c in out.columns), None)
        if time_col is None:
            raise ValueError(f"no time column found; expected one of {_TIME_COLUMNS}, got {list(out.columns)}")
        out.index = _parse_times(out[time_col])
        out = out.drop(columns=[time_col])
    elif out.index.tz is not None:
        out.index = out.index.tz_convert("UTC").tz_localize(None)

    missing = [c for c in OHLC if c not in out.columns]
    if missing:
        raise ValueError(f"missing OHLC columns {missing}; got {list(out.columns)}")

    cols = OHLC + (["volume"] if "volume" in out.columns else [])
    out = out[cols].astype(float)
    out.index.name = "time"
    out = out[~out.index.duplicated(keep="last")].sort_index()
    out = out.dropna(subset=["close"])

    if drop_flat and "volume" in out.columns:
        flat = (out["volume"] == 0) & (out["high"] == out["low"])
        out = out[~flat]
    return out


def load_csv(path: str | Path, drop_flat: bool = True, **read_csv_kwargs) -> pd.DataFrame:
    """Load an OHLC CSV (Dukascopy, OANDA dump, or any file with a time column)."""
    df = pd.read_csv(path, **read_csv_kwargs)
    return normalize_ohlc(df, drop_flat=drop_flat)


def load_parquet(path: str | Path) -> pd.DataFrame:
    """Load an OHLC parquet file, e.g. one written by save_parquet."""
    df = pd.read_parquet(path)
    if not isinstance(df.index, pd.DatetimeIndex) and "time" in df.columns:
        df = df.set_index("time")
    return normalize_ohlc(df, drop_flat=False)


def save_parquet(df: pd.DataFrame, path: str | Path) -> Path:
    """Write an OHLC frame to parquet, creating parent folders as needed."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(path)
    return path


# Old pandas aliases that newer versions reject or warn about.
_RULE_ALIASES = {"H": "h", "T": "min", "S": "s", "L": "ms"}


def _normalize_rule(rule: str) -> str:
    m = re.fullmatch(r"(\d*)([A-Za-z]+)", rule.strip())
    if m and m.group(2) in _RULE_ALIASES:
        return m.group(1) + _RULE_ALIASES[m.group(2)]
    return rule


def resample_ohlc(df: pd.DataFrame, rule: str, offset: str | None = None) -> pd.DataFrame:
    """Resample OHLC bars to a coarser timeframe, e.g. "4h" or "1D".

    Bars are bucketed in UTC. For FX daily bars that close at 17:00 New York,
    pass an offset (e.g. offset="21h" or "22h", depending on DST).
    Empty buckets (weekends, holidays) are dropped.
    """
    agg = {"open": "first", "high": "max", "low": "min", "close": "last"}
    if "volume" in df.columns:
        agg["volume"] = "sum"
    out = df.resample(_normalize_rule(rule), offset=offset).agg(agg)
    return out.dropna(subset=["close"])
