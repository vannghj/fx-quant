import numpy as np
import pandas as pd
import pytest

from fxquant.data import load_csv, load_parquet, resample_ohlc, save_parquet, synthetic_ohlc
from fxquant.data import oanda

DUKASCOPY_CSV = """Gmt time,Open,High,Low,Close,Volume
31.01.2020 00:00:00.000,1.1030,1.1095,1.1013,1.1092,120000.5
01.02.2020 00:00:00.000,1.1092,1.1092,1.1092,1.1092,0
02.02.2020 00:00:00.000,1.1092,1.1092,1.1092,1.1092,0
03.02.2020 00:00:00.000,1.1090,1.1100,1.1040,1.1060,98000.0
"""


def test_dukascopy_csv_is_day_first_and_drops_flat_weekend(tmp_path):
    path = tmp_path / "eurusd.csv"
    path.write_text(DUKASCOPY_CSV)
    df = load_csv(path)
    assert list(df.columns) == ["open", "high", "low", "close", "volume"]
    assert df.index.name == "time"
    assert df.index.tz is None
    # 01.02.2020 / 02.02.2020 are the weekend flats (1-2 Feb), not 2 Jan / 2 Feb.
    assert list(df.index) == [pd.Timestamp("2020-01-31"), pd.Timestamp("2020-02-03")]
    assert load_csv(path, drop_flat=False).index[1] == pd.Timestamp("2020-02-01")


def test_dukascopy_local_time_is_converted_to_utc(tmp_path):
    path = tmp_path / "local.csv"
    path.write_text("Local time,Open,High,Low,Close,Volume\n01.02.2020 07:00:00.000 GMT+0700,1,1.1,0.9,1.05,10\n")
    assert load_csv(path).index[0] == pd.Timestamp("2020-02-01 00:00")


def test_generic_csv_and_missing_columns(tmp_path):
    ok = tmp_path / "ok.csv"
    ok.write_text("time,open,high,low,close\n2021-03-02T00:00:00Z,1,2,0.5,1.5\n2021-03-01T00:00:00Z,1,2,0.5,1.2\n")
    df = load_csv(ok)
    assert df.index.is_monotonic_increasing
    assert "volume" not in df.columns

    bad = tmp_path / "bad.csv"
    bad.write_text("time,open,close\n2021-03-01,1,2\n")
    with pytest.raises(ValueError, match="missing OHLC"):
        load_csv(bad)


def test_parquet_round_trip_creates_folder(tmp_path):
    prices = synthetic_ohlc(n_bars=50, seed=3)
    out = save_parquet(prices, tmp_path / "nested" / "dir" / "EUR_USD_D.parquet")
    back = load_parquet(out)
    pd.testing.assert_frame_equal(back, prices, check_freq=False)


def test_resample_ohlc():
    idx = pd.date_range("2024-01-01", periods=48, freq="h", name="time")
    close = np.arange(48, dtype=float) + 100
    hourly = pd.DataFrame(
        {"open": close - 0.5, "high": close + 1, "low": close - 1, "close": close, "volume": 1.0}, index=idx
    )
    h4 = resample_ohlc(hourly, "4h")
    assert len(h4) == 12
    first = h4.iloc[0]
    assert (first["open"], first["high"], first["low"], first["close"], first["volume"]) == (99.5, 104, 99, 103, 4)
    assert len(resample_ohlc(hourly, "4H")) == 12  # old alias still accepted
    assert len(resample_ohlc(hourly, "1D")) == 2

    daily = synthetic_ohlc(n_bars=20, seed=0)  # business days only
    weekly = resample_ohlc(daily, "1D")
    assert len(weekly) == 20  # weekend buckets are dropped, not filled


def test_synthetic_shape_and_invariants():
    df = synthetic_ohlc()
    assert len(df) == 2500
    assert isinstance(df.index, pd.DatetimeIndex)
    assert (df["high"] >= df[["open", "close"]].max(axis=1)).all()
    assert (df["low"] <= df[["open", "close"]].min(axis=1)).all()
    assert (df["low"] > 0).all()
    pd.testing.assert_frame_equal(synthetic_ohlc(n_bars=100, seed=5), synthetic_ohlc(n_bars=100, seed=5))


# --- OANDA (offline, HTTP is mocked) ---------------------------------------


def _candle(day: int, complete: bool = True) -> dict:
    t = pd.Timestamp("2020-01-01", tz="UTC") + pd.Timedelta(days=day)
    p = {"o": "1.1", "h": "1.2", "l": "1.0", "c": f"{1.1 + day / 1e4:.5f}"}
    return {"time": t.strftime("%Y-%m-%dT%H:%M:%S.000000000Z"), "complete": complete, "volume": 7, "mid": p}


class _Resp:
    def __init__(self, payload, status=200):
        self._payload, self.status_code, self.text = payload, status, str(payload)

    def json(self):
        return self._payload


class _FakeSession:
    def __init__(self, pages):
        self.pages, self.calls = list(pages), []

    def get(self, url, headers=None, params=None, timeout=None):
        self.calls.append({"url": url, "headers": headers, "params": dict(params)})
        return self.pages.pop(0)


def test_oanda_requires_key(monkeypatch):
    monkeypatch.delenv("OANDA_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match=r"\.env"):
        oanda.fetch_candles("EUR_USD", "D", "2020-01-01", None)


def test_oanda_paginates_and_drops_incomplete(monkeypatch):
    monkeypatch.setattr(oanda, "MAX_COUNT", 3)
    session = _FakeSession(
        [
            _Resp({"candles": [_candle(0), _candle(1), _candle(2)]}),
            _Resp({"candles": [_candle(3), _candle(4), _candle(5)]}),
            _Resp({"candles": [_candle(6), _candle(7, complete=False)]}),  # short page -> stop
        ]
    )
    df = oanda.fetch_candles("EUR_USD", "D", "2020-01-01", None, api_key="secret", env="practice", session=session)

    assert len(df) == 7  # day 7 is still forming and is dropped
    assert df.index[0] == pd.Timestamp("2020-01-01") and df.index[-1] == pd.Timestamp("2020-01-07")
    assert len(session.calls) == 3
    first, second = session.calls[0], session.calls[1]
    assert first["url"] == "https://api-fxpractice.oanda.com/v3/instruments/EUR_USD/candles"
    assert first["params"]["from"] == "2020-01-01T00:00:00Z"
    assert first["params"]["includeFirst"] == "true"
    assert second["params"]["from"] == _candle(2)["time"] and second["params"]["includeFirst"] == "false"
    for call in session.calls:
        assert "to" not in call["params"]
        assert call["headers"]["Authorization"] == "Bearer secret"
        assert "secret" not in str(call["params"]) and "secret" not in call["url"]


def test_oanda_stops_at_end(monkeypatch):
    monkeypatch.setattr(oanda, "MAX_COUNT", 3)
    session = _FakeSession(
        [
            _Resp({"candles": [_candle(0), _candle(1), _candle(2)]}),
            _Resp({"candles": [_candle(3), _candle(4), _candle(5)]}),
        ]
    )
    df = oanda.fetch_candles("EUR_USD", "D", "2020-01-01", "2020-01-05", api_key="k", session=session)
    assert len(session.calls) == 2  # never asks for a third page
    assert df.index[-1] == pd.Timestamp("2020-01-04")  # end is exclusive


def test_oanda_api_error_is_readable():
    session = _FakeSession([_Resp({"errorMessage": "Invalid value specified for 'instrument'"}, status=400)])
    with pytest.raises(RuntimeError, match="400.*Invalid value"):
        oanda.fetch_candles("EUR_XXX", "D", "2020-01-01", None, api_key="k", session=session)
