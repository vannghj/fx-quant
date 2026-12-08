"""Read HistData.com "Generic ASCII" 1-minute bar files.

Download from https://www.histdata.com/download-free-forex-data/ :
Generic ASCII -> 1-Minute Bar Quotes -> pair -> year (or month for the
current year). Put the .zip files in data/histdata/ and run
scripts/build_histdata.py.

File format (per HistData's specification):
- one CSV per zip, e.g. DAT_ASCII_EURUSD_M1_2025.csv or ..._M1_202611.csv
- rows: "YYYYMMDD HHMMSS;open;high;low;close;volume", no header
- prices are BID quotes; there is no ask, so spread must be modeled
- timestamps are EST without daylight saving, i.e. fixed UTC-5
- volume is always 0
"""

from __future__ import annotations

import re
import zipfile
from pathlib import Path

import pandas as pd

from fxquant.data.loader import normalize_ohlc

EST_FIXED_OFFSET = pd.Timedelta(hours=5)  # UTC = EST (no DST) + 5h
_PAIR_RE = re.compile(r"(?:DAT_ASCII|HISTDATA_COM_ASCII)_([A-Z]{6})_M1", re.IGNORECASE)
# Period in the zip name: "..._M1_2025.zip" (year) or "..._M1202611.zip" (month).
_PERIOD_RE = re.compile(r"_M1_?(\d{4})(\d{2})?\.zip$", re.IGNORECASE)


def _period_key(name: str) -> tuple[int, int]:
    """Sort key: (year, month), with a yearly file as month 0 so monthly files of that year come after it."""
    m = _PERIOD_RE.search(Path(name).name)
    if not m:
        return (9999, 99)
    return (int(m.group(1)), int(m.group(2) or 0))


def pair_from_name(name: str) -> str:
    """'HISTDATA_COM_ASCII_EURUSD_M1_2025.zip' -> 'EUR_USD'."""
    m = _PAIR_RE.search(Path(name).name)
    if not m:
        raise ValueError(f"not a HistData ASCII M1 file name: {name}")
    sym = m.group(1).upper()
    return f"{sym[:3]}_{sym[3:]}"


def read_histdata_csv(source) -> pd.DataFrame:
    """Parse one HistData ASCII M1 CSV (path or file object) into UTC bars."""
    df = pd.read_csv(
        source,
        sep=";",
        header=None,
        names=["time", "open", "high", "low", "close", "volume"],
        dtype={"time": str},
    )
    est = pd.to_datetime(df["time"], format="%Y%m%d %H%M%S")
    df.index = pd.DatetimeIndex(est + EST_FIXED_OFFSET, name="time")
    df = df.drop(columns=["time", "volume"])
    return normalize_ohlc(df, drop_flat=False)


def read_histdata_zip(path: str | Path) -> tuple[str, pd.DataFrame]:
    """Return (instrument, M1 bars in UTC) from one HistData zip."""
    path = Path(path)
    with zipfile.ZipFile(path) as zf:
        csvs = [n for n in zf.namelist() if n.lower().endswith(".csv")]
        if len(csvs) != 1:
            raise ValueError(f"{path.name}: expected one .csv inside, found {csvs}")
        with zf.open(csvs[0]) as fh:
            bars = read_histdata_csv(fh)
    return pair_from_name(csvs[0]), bars


def load_histdata_dir(folder: str | Path) -> dict[str, pd.DataFrame]:
    """Read every HistData zip in `folder` and merge them per instrument.

    Files are read in period order (from the zip name). Where a yearly and a
    monthly file overlap, duplicate minutes keep the monthly file's bar.
    """
    parts: dict[str, list[pd.DataFrame]] = {}
    for path in sorted(Path(folder).glob("*.zip"), key=lambda p: (_period_key(p.name), p.name)):
        inst, bars = read_histdata_zip(path)
        parts.setdefault(inst, []).append(bars)
    return {inst: normalize_ohlc(pd.concat(frames), drop_flat=False) for inst, frames in sorted(parts.items())}
