import pandas as pd
import pytest

from fxquant.data import synthetic_ohlc
from fxquant.data import yahoo
from fxquant.data.quality import check_ohlc, drop_bad_ticks, find_bad_ticks


class _Resp:
    def __init__(self, payload, status=200):
        self._payload, self.status_code, self.text = payload, status, str(payload)

    def json(self):
        return self._payload


class _Session:
    def __init__(self, resp):
        self.resp, self.calls = resp, []

    def get(self, url, params=None, headers=None, timeout=None):
        self.calls.append({"url": url, "params": params})
        return self.resp


def _payload(times_utc, closes, tz="Europe/London", volume=None):
    ts = [int(pd.Timestamp(t, tz="UTC").timestamp()) for t in times_utc]
    n = len(ts)
    return {
        "chart": {
            "result": [
                {
                    "meta": {"exchangeTimezoneName": tz},
                    "timestamp": ts,
                    "indicators": {
                        "quote": [
                            {
                                "open": closes,
                                "high": [None if c is None else c + 0.01 for c in closes],
                                "low": [None if c is None else c - 0.01 for c in closes],
                                "close": closes,
                                "volume": volume if volume is not None else [0] * n,
                            }
                        ]
                    },
                }
            ],
            "error": None,
        }
    }


def test_yahoo_symbols():
    assert yahoo.yahoo_symbol("EUR_USD") == "EURUSD=X"
    assert yahoo.yahoo_symbol("usd/jpy") == "USDJPY=X"
    assert yahoo.yahoo_symbol("XAU_USD") == "GC=F"
    assert len(yahoo.DEFAULT_INSTRUMENTS) == 10


def test_fetch_daily_dates_dst_nulls_and_today():
    # London midnight is 23:00 UTC in summer and 00:00 UTC in winter.
    times = ["2024-07-01 23:00", "2024-07-02 23:00", "2024-12-02 00:00", "2024-12-03 00:00", "2024-12-04 00:00"]
    closes = [1.07, None, 1.05, 1.06, 1.04]
    session = _Session(_Resp(_payload(times, closes)))
    now = pd.Timestamp("2024-12-04 15:00", tz="Europe/London")  # last bar is today's, still forming

    df = yahoo.fetch_daily("EUR_USD", "2024-01-01", session=session, now=now)

    assert list(df.index) == [pd.Timestamp("2024-07-02"), pd.Timestamp("2024-12-02"), pd.Timestamp("2024-12-03")]
    assert "volume" not in df.columns  # FX volume is all zero
    assert df["close"].tolist() == [1.07, 1.05, 1.06]
    assert session.calls[0]["url"].endswith("/EURUSD=X")
    assert session.calls[0]["params"]["interval"] == "1d"


def test_fetch_daily_keeps_real_volume_and_end_is_exclusive():
    times = ["2024-03-04 05:00", "2024-03-05 05:00", "2024-03-06 05:00"]
    session = _Session(_Resp(_payload(times, [2100.0, 2110.0, 2120.0], tz="America/New_York", volume=[10, 20, 30])))
    df = yahoo.fetch_daily("XAU_USD", "2024-01-01", "2024-03-06", session=session, now=pd.Timestamp("2025-01-01", tz="UTC"))
    assert list(df.index) == [pd.Timestamp("2024-03-04"), pd.Timestamp("2024-03-05")]
    assert df["volume"].tolist() == [10.0, 20.0]
    assert session.calls[0]["url"].endswith("/GC=F")


def test_fetch_daily_error_is_readable():
    payload = {"chart": {"result": None, "error": {"code": "Not Found", "description": "No data found, symbol may be delisted"}}}
    with pytest.raises(RuntimeError, match="404.*delisted"):
        yahoo.fetch_daily("ABC_XYZ", session=_Session(_Resp(payload, status=404)))


def test_check_ohlc_flags_bad_ticks_and_gap():
    df = synthetic_ohlc(n_bars=500, seed=2)
    clean = check_ohlc(df)
    assert clean["bad_ticks"] == 0 and clean["bad_ohlc"] == 0 and clean["flat_pct"] == 0.0

    bad = df.copy()
    d1, d2 = bad.index[150], bad.index[250]
    # Misdated bar: the whole bar sits 20% away and the next bar is back to normal.
    bad.loc[d1, ["open", "high", "low", "close"]] = bad.loc[d1, ["open", "high", "low", "close"]] * 1.2
    # Bad close stuck on the low, open normal, next bar back to normal.
    bad.loc[d2, ["low", "close"]] = bad.loc[bad.index[249], "close"] * 0.9
    bad = bad.drop(bad.index[300:310])  # two-week hole
    q = check_ohlc(bad)
    assert q["bad_tick_dates"] == [d1.date().isoformat(), d2.date().isoformat()]
    assert q["gaps"] == 1 and q["max_gap_days"] > 7
    assert q["bars"] == 490

    cleaned, dropped = drop_bad_ticks(bad)
    assert list(dropped) == [d1, d2] and len(cleaned) == 488


def test_real_whipsaw_is_kept():
    """A crash day that partly rebounds next day (open normal, close not on
    the extreme) is a real move, as in AUD/USD on 2008-11-20."""
    df = synthetic_ohlc(n_bars=300, seed=4)
    d, nxt = df.index[200], df.index[201]
    prev = df.loc[df.index[199], "close"]
    df.loc[d, ["open", "high", "low", "close"]] = [prev, prev * 1.002, prev * 0.94, prev * 0.95]
    df.loc[nxt, ["open", "high", "low", "close"]] = [prev * 0.95, prev * 0.995, prev * 0.948, prev * 0.99]
    assert len(find_bad_ticks(df)) == 0
