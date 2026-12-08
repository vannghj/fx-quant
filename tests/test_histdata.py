import importlib.util
import zipfile
from pathlib import Path

import pandas as pd
import pytest

from fxquant.data import resample_ohlc
from fxquant.data.histdata import load_histdata_dir, pair_from_name, read_histdata_zip

ROOT = Path(__file__).resolve().parents[1]


def _write_zip(folder: Path, zip_name: str, csv_name: str, rows: list[str]) -> Path:
    path = folder / zip_name
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr(csv_name, "\n".join(rows) + "\n")
        zf.writestr(csv_name.replace(".csv", ".txt"), "status file, ignored")
    return path


def test_pair_from_name():
    assert pair_from_name("HISTDATA_COM_ASCII_EURUSD_M1_2025.zip") == "EUR_USD"
    assert pair_from_name("DAT_ASCII_XAUUSD_M1_202611.csv") == "XAU_USD"
    with pytest.raises(ValueError):
        pair_from_name("EURUSD.zip")


def test_read_zip_converts_fixed_est_to_utc(tmp_path):
    rows = [
        "20240115 235900;1.09500;1.09510;1.09490;1.09505;0",  # winter
        "20240701 000000;1.07000;1.07020;1.06990;1.07010;0",  # summer: still +5h, no DST
    ]
    path = _write_zip(tmp_path, "HISTDATA_COM_ASCII_EURUSD_M1_2024.zip", "DAT_ASCII_EURUSD_M1_2024.csv", rows)
    inst, df = read_histdata_zip(path)
    assert inst == "EUR_USD"
    assert list(df.index) == [pd.Timestamp("2024-01-16 04:59"), pd.Timestamp("2024-07-01 05:00")]
    assert list(df.columns) == ["open", "high", "low", "close"]
    assert df["close"].tolist() == [1.09505, 1.07010]


def test_load_dir_merges_yearly_and_monthly_files(tmp_path):
    _write_zip(
        tmp_path,
        "HISTDATA_COM_ASCII_USDJPY_M12025.zip",  # real download name: no "_" before the year
        "DAT_ASCII_USDJPY_M1_2025.csv",
        ["20251231 120000;150.000;150.010;149.990;150.005;0", "20251231 120100;150.005;150.020;150.000;150.010;0"],
    )
    _write_zip(
        tmp_path,
        "HISTDATA_COM_ASCII_USDJPY_M1202601.zip",
        "DAT_ASCII_USDJPY_M1_202601.csv",
        ["20251231 120100;150.005;150.030;150.000;150.020;0", "20260102 090000;151.000;151.010;150.990;151.000;0"],
    )
    _write_zip(tmp_path, "HISTDATA_COM_ASCII_EURUSD_M1_2025.zip", "DAT_ASCII_EURUSD_M1_2025.csv", ["20250102 000000;1.03;1.031;1.029;1.030;0"])

    data = load_histdata_dir(tmp_path)
    assert sorted(data) == ["EUR_USD", "USD_JPY"]
    jpy = data["USD_JPY"]
    assert len(jpy) == 3  # the duplicated 12:01 minute is kept once
    assert jpy.loc[pd.Timestamp("2025-12-31 17:01"), "close"] == 150.020  # later (monthly) file wins
    assert jpy.index.is_monotonic_increasing


def test_m1_resamples_to_m5_and_m15():
    idx = pd.date_range("2024-03-05 00:00", periods=30, freq="1min", name="time")
    close = pd.Series(range(30), index=idx, dtype=float) + 100
    m1 = pd.DataFrame({"open": close, "high": close + 0.5, "low": close - 0.5, "close": close})
    m5 = resample_ohlc(m1, "5min")
    m15 = resample_ohlc(m1, "15min")
    assert len(m5) == 6 and len(m15) == 2
    assert m5.iloc[0].tolist() == [100.0, 104.5, 99.5, 104.0]
    assert m15.iloc[1].tolist() == [115.0, 129.5, 114.5, 129.0]


def test_timeframe_labels():
    spec = importlib.util.spec_from_file_location("build_histdata", ROOT / "scripts" / "build_histdata.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert [mod.timeframe_label(r) for r in ["5min", "15min", "1h", "4h", "5T"]] == ["M5", "M15", "H1", "H4", "M5"]
    with pytest.raises(ValueError):
        mod.timeframe_label("1D")
