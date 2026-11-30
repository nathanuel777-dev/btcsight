"""Daily on-chain series from the public Bitview API (https://bitview.space).

Data licence: CC BY 4.0. Any page that shows it must credit "Bitview (bitview.space)",
name the licence, link both, and say that values are derived from it.
Terms: no uptime promise, series and values can change without notice.
"""
from __future__ import annotations

import hashlib
import json
import urllib.request
from pathlib import Path

import pandas as pd

from . import data
from .valuation import cvdd, mvrv_z

BASE = "https://bitview.space"
EPOCH = pd.Timestamp("2009-01-01")  # position 0 of the day1 index
SERIES = ("price_close", "market_cap", "realized_cap", "realized_price", "mvrv",
          "mvrv_z", "cvdd", "coindays_destroyed_cumulative")
CACHE = "bitview_btc.csv"
VERSIONS = "bitview_versions.json"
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
    payloads = {name: get(f"{BASE}/api/series/{name}/day1") for name in SERIES}
    cols = {name: parse_series(p) for name, p in payloads.items()}
    df = data.drop_incomplete_day(pd.DataFrame(cols))
    data.check_fresh(df, max_lag_days=2)
    validate(df)
    df.to_csv(path)
    versions = {name: p.get("version") for name, p in payloads.items()}
    (data.DATA_DIR / VERSIONS).write_text(json.dumps(versions), encoding="utf-8")
    return df


def load_with_fallback(refresh: bool = False, get=_http_get) -> tuple[pd.DataFrame, bool]:
    """(frame, stale). At most one download per new daily close; on failure keep the cache."""
    path = data.DATA_DIR / CACHE
    cached = pd.read_csv(path, index_col=0, parse_dates=True) if path.exists() else None
    yesterday = pd.Timestamp.now(tz="UTC").tz_localize(None).normalize() - pd.Timedelta(days=1)
    if cached is not None and not cached.empty and cached.index[-1] >= yesterday:
        return cached, False
    try:
        return load_bitview(refresh=True, get=get), False
    except Exception:
        if cached is None or cached.empty:
            raise
        return cached, True


def write_manifest(out: Path) -> None:
    """Provenance of the cached Bitview file: source, series versions, dates, rows, SHA256."""
    path = data.DATA_DIR / CACHE
    df = pd.read_csv(path, index_col=0, parse_dates=True)
    vpath = data.DATA_DIR / VERSIONS
    versions = json.loads(vpath.read_text(encoding="utf-8")) if vpath.exists() else {}
    lines = [
        "# Bitview data manifest",
        "",
        f"- Source: {SOURCE} ({BASE}/api/series/<name>/day1)",
        f"- File: data/{CACHE}",
        "- Series and versions: " + ", ".join(f"{n}: {versions.get(n, 'n/a')}" for n in SERIES),
        f"- First date: {df.index[0].date()}, last date: {df.index[-1].date()}, rows: {len(df)}",
        f"- SHA256: `{hashlib.sha256(path.read_bytes()).hexdigest()}`",
        f"- Generated: {pd.Timestamp.now(tz='UTC'):%Y-%m-%d %H:%M} UTC",
        "- Caveat: Bitview series are not point-in-time. Values and methods can change without notice.",
    ]
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
