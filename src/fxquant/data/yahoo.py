"""Download daily candles from Yahoo Finance's public chart endpoint.

No account or API key needed. Good enough for daily research, with caveats:
- FX close is a daily snapshot, not a true end-of-day close: since about 2015
  it sits within ~1% of the bar's range from the open (taken near 00:00
  London), and high/low cover a different window. Build FX signals from close
  only; mixing close with high/low (ATR, stops, breakouts) on this data can
  leak intraday information.
- FX volume is always 0, so the column is dropped for FX pairs.
- Some bars are wrong: e.g. early August 2008 EUR/USD and USD/JPY bars appear
  on the 8th of other months (day/month swap), leaving a gap in August 2008.
  fxquant.data.quality.find_bad_ticks flags these; scripts/fetch_yahoo.py
  drops them by default.
- Yahoo has no spot gold: XAU_USD maps to the COMEX gold future GC=F
  (continuous front month, so contract rolls add small jumps).
- Bars are labelled with the calendar date in the exchange's time zone
  (London for FX, New York for GC=F).
- The endpoint is unofficial and can change or rate-limit without notice.
"""

from __future__ import annotations

import pandas as pd
import requests

from fxquant.data.loader import normalize_ohlc

CHART_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
_HEADERS = {"User-Agent": "Mozilla/5.0"}

# Instruments with a Yahoo ticker that does not follow the "<BASE><QUOTE>=X" rule.
_SPECIAL = {"XAU_USD": "GC=F"}

DEFAULT_INSTRUMENTS = [
    "EUR_USD",
    "GBP_USD",
    "USD_JPY",
    "AUD_USD",
    "USD_CAD",
    "USD_CHF",
    "NZD_USD",
    "EUR_JPY",
    "GBP_JPY",
    "XAU_USD",
]


def yahoo_symbol(instrument: str) -> str:
    """EUR_USD -> EURUSD=X, XAU_USD -> GC=F."""
    sym = instrument.upper().replace("/", "_")
    if sym in _SPECIAL:
        return _SPECIAL[sym]
    base, quote = sym.split("_")
    return f"{base}{quote}=X"


def _unix(ts: str | pd.Timestamp) -> int:
    t = pd.Timestamp(ts)
    t = t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")
    return int(t.timestamp())


def fetch_daily(
    instrument: str,
    start: str | pd.Timestamp = "1990-01-01",
    end: str | pd.Timestamp | None = None,
    session: requests.Session | None = None,
    now: pd.Timestamp | None = None,
) -> pd.DataFrame:
    """Download daily OHLC for `instrument` (e.g. "EUR_USD") from Yahoo.

    Returns a normalized OHLC frame indexed by bar date. Today's bar, which
    is still forming, is dropped. `end` is exclusive.
    """
    symbol = yahoo_symbol(instrument)
    http = session or requests.Session()
    end_ts = pd.Timestamp(end) if end is not None else pd.Timestamp.now(tz="UTC") + pd.Timedelta(days=1)
    params = {"period1": _unix(start), "period2": _unix(end_ts), "interval": "1d"}
    resp = http.get(CHART_URL.format(symbol=symbol), params=params, headers=_HEADERS, timeout=30)

    try:
        payload = resp.json()
    except ValueError:
        payload = {}
    chart = payload.get("chart", {}) if isinstance(payload, dict) else {}
    if resp.status_code != 200 or chart.get("error") or not chart.get("result"):
        detail = (chart.get("error") or {}).get("description") or resp.text[:200]
        raise RuntimeError(f"Yahoo error {resp.status_code} for {instrument} ({symbol}): {detail}")

    result = chart["result"][0]
    timestamps = result.get("timestamp") or []
    if not timestamps:
        raise RuntimeError(f"Yahoo returned no bars for {instrument} ({symbol})")
    tz = result.get("meta", {}).get("exchangeTimezoneName") or "UTC"
    quote = result["indicators"]["quote"][0]

    local = pd.to_datetime(timestamps, unit="s", utc=True).tz_convert(tz)
    df = pd.DataFrame(
        {k: quote.get(k) for k in ("open", "high", "low", "close", "volume")},
        index=local.normalize().tz_localize(None),
    )
    df = df.apply(pd.to_numeric, errors="coerce")
    if df["volume"].fillna(0).eq(0).all():
        df = df.drop(columns="volume")

    today = (now or pd.Timestamp.now(tz=tz)).tz_convert(tz).normalize().tz_localize(None)
    df = df[df.index < today]
    if end is not None:
        end_day = pd.Timestamp(end)
        if end_day.tzinfo is not None:
            end_day = end_day.tz_convert(tz).tz_localize(None)
        df = df[df.index < end_day]
    return normalize_ohlc(df, drop_flat=False)
