"""Daily on-chain series from the public Bitview API (https://bitview.space).

Data licence: CC BY 4.0. Any page that shows it must credit "Bitview (bitview.space)",
name the licence, link both, and say that values are derived from it.
Terms: no uptime promise, series and values can change without notice.
"""
from __future__ import annotations

import json
import urllib.request

import pandas as pd

from . import data
from .valuation import cvdd, mvrv_z

BASE = "https://bitview.space"
EPOCH = pd.Timestamp("2009-01-01")  # position 0 of the day1 index
SERIES = ("price_close", "market_cap", "realized_cap", "realized_price", "mvrv",
          "mvrv_z", "cvdd", "coindays_destroyed_cumulative")
CACHE = "bitview_btc.csv"
SOURCE = "Bitview (bitview.space), CC BY 4.0"


def _http_get(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "btc-risk-lab"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.load(resp)


def parse_series(payload: dict) -> pd.Series:
    if payload.get("index") != "day1":
        raise ValueError(f"expected a day1 series, got {payload.get('index')!r}")
    values = payload["data"]
    first = EPOCH + pd.Timedelta(days=payload["start"])
    idx = pd.date_range(first, periods=len(values), freq="D", name="date")
    return pd.Series(pd.to_numeric(pd.Series(values), errors="coerce").to_numpy(), index=idx)


def validate(df: pd.DataFrame, since: str = "2015-09-17") -> None:
    """Reject a download whose own series disagree with a local recompute."""
    d = df.loc[since:]
    if d[list(SERIES)].isna().any().any():
        raise RuntimeError("missing values after " + since)
    z = mvrv_z(df["market_cap"], df["realized_cap"]).loc[since:]
    if (z - d["mvrv_z"]).abs().max() > 0.01:
        raise RuntimeError("mvrv_z differs from the local recompute by more than 0.01")
    daily = df["coindays_destroyed_cumulative"].diff()
    daily.iloc[0] = df["coindays_destroyed_cumulative"].iloc[0]
    local = cvdd(daily, df["price_close"]).loc[since:]
    # daily close instead of per-block price: largest gap seen on 2026-11-30 was 1.05%
    if (local / d["cvdd"] - 1).abs().max() > 0.02:
        raise RuntimeError("cvdd differs from the local recompute by more than 2%")


def load_bitview(refresh: bool = False, get=_http_get) -> pd.DataFrame:
    """Cached daily frame, one column per series. The unfinished UTC day is dropped."""
    data.DATA_DIR.mkdir(exist_ok=True)
    path = data.DATA_DIR / CACHE
    if path.exists() and not refresh:
        return pd.read_csv(path, index_col=0, parse_dates=True)
    cols = {name: parse_series(get(f"{BASE}/api/series/{name}/day1")) for name in SERIES}
    df = data.drop_incomplete_day(pd.DataFrame(cols))
    data.check_fresh(df, max_lag_days=2)
    validate(df)
    df.to_csv(path)
    return df
