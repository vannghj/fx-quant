"""Instrument metadata: pip size and typical retail costs."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Instrument:
    symbol: str  # e.g. "EUR_USD"
    pip_size: float  # 0.0001 for most pairs, 0.01 for JPY pairs
    spread_pips: float  # typical retail spread, used as default cost


def pip_size_for(symbol: str) -> float:
    sym = symbol.upper()
    # JPY pairs and gold quote a pip as 0.01 (e.g. XAU_USD 25 pips = $0.25).
    return 0.01 if sym.endswith("JPY") or sym.startswith("XAU") else 0.0001


# Rough typical spreads for a retail ECN-like account. Adjust to your broker.
_DEFAULT_SPREADS = {
    "EUR_USD": 0.8,
    "GBP_USD": 1.2,
    "USD_JPY": 1.0,
    "AUD_USD": 1.0,
    "USD_CAD": 1.5,
    "USD_CHF": 1.5,
    "NZD_USD": 1.5,
    "EUR_JPY": 1.5,
    "GBP_JPY": 2.5,
    "XAU_USD": 25.0,
}


def get_instrument(symbol: str, spread_pips: float | None = None) -> Instrument:
    sym = symbol.upper().replace("/", "_")
    spread = spread_pips if spread_pips is not None else _DEFAULT_SPREADS.get(sym, 2.0)
    return Instrument(symbol=sym, pip_size=pip_size_for(sym), spread_pips=spread)
