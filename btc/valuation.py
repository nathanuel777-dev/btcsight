"""Cycle valuation readings: realized price, MVRV, MVRV Z-score and CVDD.

Every value on day t uses data up to day t only. `readings` returns each value on its own
date; shift by one day before testing it against returns (see participants.known).
"""
from __future__ import annotations

import pandas as pd

from .participants import percentile_ranks

CVDD_GENESIS = pd.Timestamp("2009-01-03")
CVDD_CALIBRATION = 6_000_000  # Willy Woo's own chart calibration, chosen in 2019
RANKED = ("mvrv", "mvrv_z", "price_cvdd")


def mvrv_z(market_cap: pd.Series, realized_cap: pd.Series) -> pd.Series:
    """(market cap - realized cap) / population std of all priced market caps so far."""
    mc = market_cap.where(market_cap > 0)
    std = mc.expanding(min_periods=2).std(ddof=0)
    return (mc - realized_cap) / std.where(std > 0)


def cvdd(cdd: pd.Series, price: pd.Series) -> pd.Series:
    """sum(daily coin days destroyed x price) / (market age in days x 6,000,000)."""
    value = (cdd * price).fillna(0.0).cumsum()
    age = (cdd.index - CVDD_GENESIS).days + 1
    return (value / (age * CVDD_CALIBRATION)).where(age > 0)


def readings(raw: pd.DataFrame) -> pd.DataFrame:
    """Valuation readings plus expanding percentiles (past data only, minimum 365 days)."""
    out = pd.DataFrame(index=raw.index)
    out["price"] = raw["price_close"].where(raw["price_close"] > 0)
    out["realized_price"] = raw["realized_price"]
    out["mvrv"] = raw["mvrv"]
    out["mvrv_z"] = raw["mvrv_z"]
    out["cvdd"] = raw["cvdd"].where(raw["cvdd"] > 0)
    out["price_cvdd"] = out["price"] / out["cvdd"]
    ranks = percentile_ranks(out[list(RANKED)])
    for name in RANKED:
        out[f"{name}_pct"] = ranks[name]
    return out


def latest(frame: pd.DataFrame) -> dict:
    """Newest complete reading, with the change from seven days earlier."""
    f = frame.dropna(subset=list(RANKED))
    last, prev = f.iloc[-1], f.iloc[-8]
    cards = {n: {"value": float(last[n]), "chg7d": float(last[n] - prev[n]),
                 "pct": float(last[f"{n}_pct"])} for n in RANKED}
    return {"asof": f.index[-1], "price": float(last["price"]), "cvdd": float(last["cvdd"]),
            "realized_price": float(last["realized_price"]), "cards": cards}
