"""Download candles from the OANDA v20 REST API.

Needs OANDA_API_KEY in the environment (or .env, loaded by the script) and
OANDA_ENV = "practice" (default, demo account) or "live".
Docs: https://developer.oanda.com/rest-live-v20/instrument-ep/
"""

from __future__ import annotations

import os

import pandas as pd
import requests

from fxquant.data.loader import normalize_ohlc

_HOSTS = {
    "practice": "https://api-fxpractice.oanda.com",
    "live": "https://api-fxtrade.oanda.com",
}
_PRICE_KEYS = {"M": "mid", "B": "bid", "A": "ask"}
MAX_COUNT = 5000  # API limit per request


def _to_utc(ts: str | pd.Timestamp) -> pd.Timestamp:
    t = pd.Timestamp(ts)
    return t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")


def fetch_candles(
    instrument: str,
    granularity: str = "D",
    start: str | pd.Timestamp = "2010-01-01",
    end: str | pd.Timestamp | None = None,
    price: str = "M",
    api_key: str | None = None,
    env: str | None = None,
    session: requests.Session | None = None,
) -> pd.DataFrame:
    """Download complete candles for `instrument` from `start` up to `end` (exclusive).

    Pages through the API MAX_COUNT candles at a time using `from` + `count`
    (the API rejects `count` together with both `from` and `to`). Incomplete
    (still forming) candles are dropped. Returns a normalized OHLC frame
    with a "volume" column (tick volume).
    """
    api_key = api_key or os.getenv("OANDA_API_KEY")
    if not api_key:
        raise RuntimeError("OANDA_API_KEY is not set. Copy .env.example to .env and add your API key.")
    env = (env or os.getenv("OANDA_ENV") or "practice").lower()
    if env not in _HOSTS:
        raise ValueError(f"OANDA_ENV must be one of {sorted(_HOSTS)}, got {env!r}")
    if price not in _PRICE_KEYS:
        raise ValueError(f"price must be one of {sorted(_PRICE_KEYS)}, got {price!r}")

    url = f"{_HOSTS[env]}/v3/instruments/{instrument}/candles"
    http = session or requests.Session()
    headers = {"Authorization": f"Bearer {api_key}", "Accept-Datetime-Format": "RFC3339"}
    end_ts = _to_utc(end) if end is not None else None
    key = _PRICE_KEYS[price]

    cursor = _to_utc(start).strftime("%Y-%m-%dT%H:%M:%SZ")
    include_first = True
    rows = []
    while True:
        params = {
            "price": price,
            "granularity": granularity,
            "from": cursor,
            "count": MAX_COUNT,
            "includeFirst": "true" if include_first else "false",
        }
        resp = http.get(url, headers=headers, params=params, timeout=30)
        if resp.status_code != 200:
            try:
                detail = resp.json().get("errorMessage", resp.text)
            except ValueError:
                detail = resp.text
            raise RuntimeError(f"OANDA API error {resp.status_code} for {instrument} {granularity}: {detail}")

        candles = resp.json().get("candles", [])
        if not candles:
            break
        for c in candles:
            if not c.get("complete", False):
                continue
            p = c[key]
            rows.append(
                {
                    "time": c["time"],
                    "open": float(p["o"]),
                    "high": float(p["h"]),
                    "low": float(p["l"]),
                    "close": float(p["c"]),
                    "volume": float(c.get("volume", 0)),
                }
            )

        # Advance from the last candle returned, complete or not, so a
        # still-forming final candle can never make the loop repeat itself.
        last_time = candles[-1]["time"]
        if len(candles) < MAX_COUNT:
            break
        if end_ts is not None and _to_utc(last_time) >= end_ts:
            break
        cursor = last_time
        include_first = False

    if not rows:
        raise RuntimeError(f"no complete candles returned for {instrument} {granularity} from {start}")

    df = normalize_ohlc(pd.DataFrame(rows), drop_flat=False)
    if end_ts is not None:
        df = df[df.index < end_ts.tz_localize(None)]
    return df
